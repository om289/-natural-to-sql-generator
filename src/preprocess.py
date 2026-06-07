"""
preprocess.py
-------------
Loads raw datasets (Spider / WikiSQL), formats them into the
[SCHEMA] ... [QUESTION] ... [SQL] prompt template, and writes
train/val JSONL files to data/processed/.
"""

import json
import os
import random
import re
from pathlib import Path
from typing import Optional

import jsonlines
from datasets import load_dataset
from tqdm import tqdm

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
SCHEMAS_DIR = ROOT / "data" / "sample_schemas"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)
SCHEMAS_DIR.mkdir(parents=True, exist_ok=True)

# ── Prompt template ────────────────────────────────────────────────────────
SYSTEM_PROMPT = (
    "You are an expert SQL query generator. "
    "Given a database schema and a natural language question, "
    "generate the correct SQL query with a clear explanation."
)


def format_schema(tables: list[dict]) -> str:
    """Convert a list of table dicts into a human-readable schema string."""
    lines = []
    for table in tables:
        cols = ", ".join(
            f"{c['name']} {c['type']}" for c in table.get("columns", [])
        )
        lines.append(f"CREATE TABLE {table['name']} ({cols});")
    return "\n".join(lines)


def build_prompt(schema: str, question: str) -> str:
    return f"[SCHEMA]\n{schema}\n\n[QUESTION]\n{question}\n\n[SQL]"


def build_completion(sql: str, explanation: str = "") -> str:
    result = sql.strip()
    if explanation:
        result += f"\n\n[EXPLANATION]\n{explanation}"
    return result


# ── Spider ─────────────────────────────────────────────────────────────────

def load_spider(split: str = "train") -> list[dict]:
    """Load Spider dataset from HuggingFace hub."""
    print(f"Loading Spider ({split})…")
    ds = load_dataset("spider", split=split, trust_remote_code=True)

    records = []
    for row in tqdm(ds):
        schema_str = row.get("db_id", "unknown_db")
        # Spider provides db_table_names and db_column_names
        tables_raw = row.get("db_table_names", [])
        cols_raw = row.get("db_column_names", {})

        # Build a simple schema representation and SQL DDL
        schema_lines = []
        schema_ddl_lines = []
        for i, tname in enumerate(tables_raw):
            cols = [
                c[1] for c in zip(cols_raw.get("table_id", []),
                                   cols_raw.get("column_name", []))
                if c[0] == i
            ]
            if cols:
                schema_lines.append(f"TABLE {tname} ({', '.join(cols)})")
                schema_ddl_lines.append(f"CREATE TABLE {tname} ({', '.join(cols)});")
                
        schema = "\n".join(schema_lines) if schema_lines else schema_str
        schema_ddl = "\n".join(schema_ddl_lines) if schema_ddl_lines else f"CREATE TABLE {schema_str} (id INT);"

        records.append({
            "prompt": build_prompt(schema, row["question"]),
            "completion": build_completion(row["query"]),
            "schema_ddl": schema_ddl,
            "source": "spider",
        })

    return records


# ── WikiSQL ────────────────────────────────────────────────────────────────

def load_wikisql(split: str = "train") -> list[dict]:
    """Load WikiSQL dataset from HuggingFace hub."""
    print(f"Loading WikiSQL ({split})…")
    ds = load_dataset("wikisql", split=split, trust_remote_code=True)

    records = []
    for row in tqdm(ds):
        table = row.get("table", {})
        header = table.get("header", [])
        # Sanitize column headers (strip spaces and special chars for valid SQLite cols)
        sanitized_headers = [re.sub(r"[^\w]", "_", h).strip("_") for h in header]
        # Make sure no empty names
        sanitized_headers = [h if h else f"col_{idx}" for idx, h in enumerate(sanitized_headers)]
        
        schema = f"TABLE data ({', '.join(sanitized_headers)})"
        schema_ddl = f"CREATE TABLE data ({', '.join(sanitized_headers)});"

        records.append({
            "prompt": build_prompt(schema, row["question"]),
            "completion": build_completion(row["sql"]["human_readable"]),
            "schema_ddl": schema_ddl,
            "source": "wikisql",
        })

    return records


# ── Write JSONL ────────────────────────────────────────────────────────────

def write_jsonl(records: list[dict], path: Path) -> None:
    with jsonlines.open(path, mode="w") as writer:
        writer.write_all(records)
    print(f"  ✓ Wrote {len(records):,} records → {path}")


# ── Main ───────────────────────────────────────────────────────────────────

def main(
    use_spider: bool = True,
    use_wikisql: bool = True,
    val_ratio: float = 0.05,
    seed: int = 42,
) -> None:
    random.seed(seed)
    all_records: list[dict] = []

    if use_spider:
        try:
            all_records += load_spider("train")
        except Exception as e:
            print(f"  ⚠ Spider load failed: {e}")

    if use_wikisql:
        try:
            all_records += load_wikisql("train")
        except Exception as e:
            print(f"  ⚠ WikiSQL load failed: {e}")

    if not all_records:
        print("No data loaded — check your internet connection or dataset availability.")
        return

    random.shuffle(all_records)
    val_size = int(len(all_records) * val_ratio)
    val_records = all_records[:val_size]
    train_records = all_records[val_size:]

    print(f"\nDataset split: {len(train_records):,} train / {len(val_records):,} val")

    write_jsonl(train_records, PROCESSED_DIR / "train.jsonl")
    write_jsonl(val_records, PROCESSED_DIR / "val.jsonl")

    # Save a few examples for quick inspection
    sample_path = PROCESSED_DIR / "sample_10.json"
    with open(sample_path, "w") as f:
        json.dump(train_records[:10], f, indent=2)
    print(f"  ✓ Sample examples → {sample_path}")


if __name__ == "__main__":
    main()
