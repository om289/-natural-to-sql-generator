"""
fine_tune.py
------------
QLoRA fine-tuning pipeline for the SQL Query Generator.
Uses PEFT + TRL's SFTTrainer on the processed JSONL dataset.
"""

import json
import os
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    TrainingArguments,
)
from trl import SFTTrainer

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
CONFIG_PATH = ROOT / "model" / "config.json"
PROCESSED_DIR = ROOT / "data" / "processed"

# ── Load config ────────────────────────────────────────────────────────────
with open(CONFIG_PATH) as f:
    cfg = json.load(f)

MODEL_ID = cfg["model"]["base_model_id"]
MAX_SEQ = cfg["model"]["max_seq_length"]
LORA_CFG = cfg["lora"]
QUANT_CFG = cfg["quantization"]
TRAIN_CFG = cfg["training"]


# ── Quantisation config ────────────────────────────────────────────────────
def get_bnb_config() -> BitsAndBytesConfig:
    return BitsAndBytesConfig(
        load_in_4bit=QUANT_CFG["load_in_4bit"],
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=QUANT_CFG["bnb_4bit_use_double_quant"],
        bnb_4bit_quant_type=QUANT_CFG["bnb_4bit_quant_type"],
    )


# ── Load model & tokeniser ────────────────────────────────────────────────
def load_model_and_tokenizer():
    print(f"Loading base model: {MODEL_ID}")
    bnb_config = get_bnb_config()

    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, use_fast=True)
    tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID,
        quantization_config=bnb_config,
        device_map="auto",
        trust_remote_code=True,
    )
    model = prepare_model_for_kbit_training(model)

    lora_config = LoraConfig(
        r=LORA_CFG["r"],
        lora_alpha=LORA_CFG["lora_alpha"],
        target_modules=LORA_CFG["target_modules"],
        lora_dropout=LORA_CFG["lora_dropout"],
        bias=LORA_CFG["bias"],
        task_type=TaskType.CAUSAL_LM,
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    return model, tokenizer


# ── Dataset ────────────────────────────────────────────────────────────────
def load_datasets():
    train_path = str(PROCESSED_DIR / "train.jsonl")
    val_path = str(PROCESSED_DIR / "val.jsonl")

    if not Path(train_path).exists():
        raise FileNotFoundError(
            f"Training data not found at {train_path}. "
            "Run `python src/preprocess.py` first."
        )

    train_ds = load_dataset("json", data_files={"train": train_path}, split="train")
    val_ds = load_dataset("json", data_files={"val": val_path}, split="val")
    return train_ds, val_ds


def formatting_func(example: dict) -> str:
    """Format a record into the full prompt+completion string for SFT."""
    system = cfg["prompt_template"]["system"]
    return f"<s>[INST] <<SYS>>\n{system}\n<</SYS>>\n\n{example['prompt']} [/INST] {example['completion']} </s>"


# ── Training ───────────────────────────────────────────────────────────────
def train():
    model, tokenizer = load_model_and_tokenizer()
    train_ds, val_ds = load_datasets()

    output_dir = TRAIN_CFG["output_dir"]
    os.makedirs(output_dir, exist_ok=True)

    training_args = TrainingArguments(
        output_dir=output_dir,
        num_train_epochs=TRAIN_CFG["num_train_epochs"],
        per_device_train_batch_size=TRAIN_CFG["per_device_train_batch_size"],
        gradient_accumulation_steps=TRAIN_CFG["gradient_accumulation_steps"],
        learning_rate=TRAIN_CFG["learning_rate"],
        warmup_ratio=TRAIN_CFG["warmup_ratio"],
        lr_scheduler_type=TRAIN_CFG["lr_scheduler_type"],
        logging_steps=TRAIN_CFG["logging_steps"],
        save_steps=TRAIN_CFG["save_steps"],
        eval_steps=TRAIN_CFG["eval_steps"],
        evaluation_strategy="steps",
        save_total_limit=3,
        load_best_model_at_end=True,
        fp16=True,
        report_to="wandb",
        run_name="sql-query-generator-qlora",
    )

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        formatting_func=formatting_func,
        max_seq_length=MAX_SEQ,
        args=training_args,
    )

    print("Starting fine-tuning…")
    trainer.train()

    final_path = Path(output_dir) / "final"
    trainer.save_model(str(final_path))
    tokenizer.save_pretrained(str(final_path))
    print(f"✓ Model saved to {final_path}")


if __name__ == "__main__":
    train()
