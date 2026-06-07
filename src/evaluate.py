"""
evaluate.py
-----------
Evaluates the fine-tuned SQL generator on the validation set using:
  - Exact Match (EM): normalised string comparison
  - Execution Accuracy (EX): run both gold & predicted SQL on SQLite
"""

import json
import re
import sqlite3
import tempfile
from pathlib import Path
from typing import Optional

import jsonlines
import sqlglot
from tqdm import tqdm
from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
CONFIG_PATH = ROOT / "model" / "config.json"
VAL_PATH = ROOT / "data" / "processed" / "val.jsonl"
CHECKPOINT = ROOT / "model" / "checkpoints" / "final"

with open(CONFIG_PATH) as f:
    cfg = json.load(f)


# ── Normalisation ──────────────────────────────────────────────────────────

def normalize_sql(sql: str) -> str:
    """Lowercase, collapse whitespace, strip trailing semicolons."""
    sql = sql.strip().rstrip(";").lower()
    sql = re.sub(r"\s+", " ", sql)
    try:
        sql = sqlglot.transpile(sql, pretty=False)[0]
    except Exception:
        pass
    return sql


def exact_match(pred: str, gold: str) -> bool:
    return normalize_sql(pred) == normalize_sql(gold)


# ── Execution accuracy ─────────────────────────────────────────────────────

def execution_match(pred_sql: str, gold_sql: str, schema_ddl: str) -> bool:
    """
    Run both queries on an in-memory SQLite DB seeded with schema_ddl.
    Returns True if result sets are identical.
    """
    try:
        with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
            conn = sqlite3.connect(tmp.name)
            cursor = conn.cursor()
            for stmt in schema_ddl.split(";"):
                stmt = stmt.strip()
                if stmt:
                    cursor.execute(stmt)
            conn.commit()

            try:
                cursor.execute(gold_sql)
                gold_results = set(cursor.fetchall())
            except Exception:
                return False

            try:
                cursor.execute(pred_sql)
                pred_results = set(cursor.fetchall())
            except Exception:
                return False

            conn.close()
            return gold_results == pred_results
    except Exception:
        return False


# ── Extract SQL from model output ─────────────────────────────────────────

def extract_sql(output: str) -> str:
    """Pull the SQL portion from the model's [INST] ... [/INST] response."""
    # Strip everything after [EXPLANATION]
    output = output.split("[EXPLANATION]")[0].strip()
    # Remove any markdown code fences
    output = re.sub(r"```sql|```", "", output).strip()
    return output


# ── Inference ─────────────────────────────────────────────────────────────

def load_inference_pipeline():
    print(f"Loading model from {CHECKPOINT}…")
    tokenizer = AutoTokenizer.from_pretrained(str(CHECKPOINT))
    model = AutoModelForCausalLM.from_pretrained(
        str(CHECKPOINT), device_map="auto", load_in_4bit=True
    )
    return pipeline(
        "text-generation",
        model=model,
        tokenizer=tokenizer,
        max_new_tokens=256,
        temperature=0.1,
        do_sample=True,
    )


def run_evaluation(max_samples: Optional[int] = None):
    pipe = load_inference_pipeline()

    records = []
    with jsonlines.open(VAL_PATH) as reader:
        for row in reader:
            records.append(row)
            if max_samples and len(records) >= max_samples:
                break

    em_hits = 0
    ex_hits = 0

    for row in tqdm(records, desc="Evaluating"):
        system = cfg["prompt_template"]["system"]
        full_prompt = (
            f"<s>[INST] <<SYS>>\n{system}\n<</SYS>>\n\n{row['prompt']} [/INST]"
        )

        output = pipe(full_prompt)[0]["generated_text"]
        # Keep only the generated part (after [/INST])
        generated = output.split("[/INST]")[-1]
        pred_sql = extract_sql(generated)
        gold_sql = row["completion"].split("[EXPLANATION]")[0].strip()

        if exact_match(pred_sql, gold_sql):
            em_hits += 1

        # Execution accuracy requires schema DDL stored in the record
        schema_ddl = row.get("schema_ddl", "")
        if schema_ddl:
            if execution_match(pred_sql, gold_sql, schema_ddl):
                ex_hits += 1

    n = len(records)
    print("\n── Evaluation Results ──────────────────────────")
    print(f"  Samples evaluated : {n}")
    print(f"  Exact Match (EM)  : {em_hits / n:.2%}")
    if any(r.get("schema_ddl") for r in records):
        print(f"  Execution Acc (EX): {ex_hits / n:.2%}")
    print("────────────────────────────────────────────────")

    return {"exact_match": em_hits / n, "execution_accuracy": ex_hits / n}


if __name__ == "__main__":
    run_evaluation(max_samples=500)
