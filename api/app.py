"""
api/app.py
----------
FastAPI backend for the SQL Query Generator.
Provides:
  - POST /generate : Translate natural language to SQL using local model or remote APIs.
  - POST /execute  : Run SQL query in a sandboxed SQLite DB seeded with mock data.
  - GET /sample-schemas : Fetch starter schemas.
"""

import os
import re
import json
import sqlite3
import tempfile
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv

# Load env variables
load_dotenv()

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api.app")

# ── Config ─────────────────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "model" / "config.json"

if CONFIG_PATH.exists():
    with open(CONFIG_PATH) as f:
        cfg = json.load(f)
else:
    cfg = {
        "model": {
            "base_model_id": "mistralai/Mistral-7B-Instruct-v0.3",
            "task_type": "CAUSAL_LM",
            "max_seq_length": 1024
        },
        "prompt_template": {
            "system": "You are an expert SQL query generator. Given a database schema and a natural language question, generate the correct SQL query with a clear explanation.",
        }
    }

INFERENCE_MODE = os.getenv("INFERENCE_MODE", "remote").lower()
REMOTE_PROVIDER = os.getenv("REMOTE_PROVIDER", "gemini").lower()
LOCAL_MODEL_PATH = os.getenv("LOCAL_MODEL_PATH", str(ROOT / "model" / "checkpoints" / "final"))

# ── App Init ───────────────────────────────────────────────────────────────
app = FastAPI(
    title="SQL Query Generator API",
    description="Backend service for translating natural language queries to SQL and running sandbox verification.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Lazy Loaded Local Pipeline ─────────────────────────────────────────────
_local_pipe = None

def get_local_pipeline():
    global _local_pipe
    if _local_pipe is None:
        from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
        import torch
        
        logger.info(f"Loading local model and adapters from {LOCAL_MODEL_PATH}...")
        if not Path(LOCAL_MODEL_PATH).exists():
            raise FileNotFoundError(f"Local model path not found: {LOCAL_MODEL_PATH}")
            
        tokenizer = AutoTokenizer.from_pretrained(LOCAL_MODEL_PATH)
        # Load in 4bit if CUDA is available, else standard load
        if torch.cuda.is_available():
            model = AutoModelForCausalLM.from_pretrained(
                LOCAL_MODEL_PATH, 
                device_map="auto", 
                load_in_4bit=True
            )
        else:
            logger.warning("CUDA is not available. Loading model on CPU (this might be extremely slow)...")
            model = AutoModelForCausalLM.from_pretrained(
                LOCAL_MODEL_PATH, 
                device_map={"": "cpu"}
            )
            
        _local_pipe = pipeline(
            "text-generation",
            model=model,
            tokenizer=tokenizer,
            max_new_tokens=350,
            temperature=0.1,
            do_sample=True,
        )
    return _local_pipe

# ── Remote Client Providers ────────────────────────────────────────────────
def call_remote_llm(system_prompt: str, user_prompt: str) -> Dict[str, Any]:
    """Route inference call to appropriate remote provider (Gemini, Claude, or OpenAI)."""
    if REMOTE_PROVIDER == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY environment variable is not set.")
        
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(
            model_name="gemini-1.5-flash",
            system_instruction=system_prompt
        )
        response = model.generate_content(
            user_prompt,
            generation_config={"temperature": 0.1}
        )
        return parse_remote_response(response.text)

    elif REMOTE_PROVIDER == "anthropic":
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable is not set.")
            
        from anthropic import Anthropic
        client = Anthropic(api_key=api_key)
        message = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=1000,
            temperature=0.1,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}]
        )
        raw_text = "".join(block.text for block in message.content if block.type == "text")
        return parse_remote_response(raw_text)

    elif REMOTE_PROVIDER == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is not set.")
            
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.1,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
        return parse_remote_response(response.choices[0].message.content)
        
    else:
        raise ValueError(f"Unknown remote provider: {REMOTE_PROVIDER}")

def parse_remote_response(text: str) -> Dict[str, Any]:
    """Parse JSON or structured text response from LLM."""
    clean_text = text.strip()
    
    # Try parsing direct JSON
    try:
        # Extract markdown JSON blocks if present
        if "```json" in clean_text:
            match = re.search(r"```json\s*(.*?)\s*```", clean_text, re.DOTALL)
            if match:
                clean_text = match.group(1).strip()
        elif "```" in clean_text:
            match = re.search(r"```\s*(.*?)\s*```", clean_text, re.DOTALL)
            if match:
                clean_text = match.group(1).strip()
        
        return json.loads(clean_text)
    except Exception as e:
        logger.warning(f"Failed to parse remote response as JSON directly: {e}. Falling back to text parsing.")
        
    # Fallback text parsing if not valid JSON
    sql_match = re.search(r"(SELECT|INSERT|UPDATE|DELETE)\s+.*", text, re.IGNORECASE | re.DOTALL)
    sql = sql_match.group(0).strip() if sql_match else ""
    # Strip markdown block references
    sql = re.sub(r"```sql|```", "", sql).strip()
    
    explanation_match = re.search(r"\[EXPLANATION\]\s*(.*)", text, re.IGNORECASE | re.DOTALL)
    explanation = explanation_match.group(1).strip() if explanation_match else "No explanation provided."
    
    return {
        "sql": sql,
        "explanation": explanation,
        "query_type": "SELECT",
        "tables_used": [],
        "complexity": "Moderate"
    }

# ── SQL Execution Sandbox & Seeder ─────────────────────────────────────────

def clean_ddl_statements(schema_ddl: str) -> List[str]:
    """Convert custom TABLE syntax or standard DDL to SQL statements."""
    statements = []
    # If the user input is in 'TABLE name (cols)' format, rewrite it to CREATE TABLE
    lines = schema_ddl.strip().split("\n")
    for line in lines:
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("table "):
            # Rewrite TABLE name (cols) -> CREATE TABLE name (cols)
            line = "CREATE TABLE " + line[6:]
        # Ensure semicolons
        if not line.endswith(";"):
            line += ";"
        statements.append(line)
    return statements

def parse_tables_and_columns(schema_ddl: str) -> Dict[str, List[Dict[str, str]]]:
    """Parse table names, columns, and types from DDL to generate realistic mocks."""
    tables = {}
    # Find all table definitions: CREATE TABLE / TABLE name (cols)
    statements = clean_ddl_statements(schema_ddl)
    
    for stmt in statements:
        match = re.search(r"CREATE\s+TABLE\s+(\w+)\s*\((.*?)\)", stmt, re.IGNORECASE | re.DOTALL)
        if not match:
            continue
        
        table_name = match.group(1).strip()
        col_definitions = match.group(2).strip()
        
        # Split columns, handling nested commas inside parentheses (e.g. VARCHAR(100))
        # Simple split on commas that aren't inside parentheses
        cols = []
        paren_count = 0
        current_col = []
        for char in col_definitions:
            if char == '(':
                paren_count += 1
            elif char == ')':
                paren_count -= 1
            
            if char == ',' and paren_count == 0:
                cols.append("".join(current_col).strip())
                current_col = []
            else:
                current_col.append(char)
        if current_col:
            cols.append("".join(current_col).strip())
            
        columns = []
        for col_def in cols:
            # Skip keys and constraints
            col_def_lower = col_def.lower()
            if col_def_lower.startswith(("primary key", "foreign key", "constraint", "unique", "check")):
                continue
                
            parts = col_def.split()
            if not parts:
                continue
            col_name = parts[0].replace("`", "").replace("[", "").replace("]", "").strip()
            col_type = parts[1].upper() if len(parts) > 1 else "VARCHAR"
            
            columns.append({"name": col_name, "type": col_type})
            
        tables[table_name] = columns
        
    return tables

def generate_mock_inserts(schema_ddl: str) -> List[str]:
    """Generate mock inserts for tables parsed from the schema."""
    tables = parse_tables_and_columns(schema_ddl)
    inserts = []
    
    # Pre-defined mock data pools
    names = ["Alice Green", "Bob Smith", "Charlie Brown", "Diana Prince", "Evan Wright"]
    emails = ["alice@example.com", "bob@example.com", "charlie@example.com", "diana@example.com", "evan@example.com"]
    countries = ["USA", "Canada", "UK", "Germany", "Japan"]
    categories = ["Electronics", "Clothing", "Home", "Sports", "Books"]
    product_names = ["Wireless Mouse", "Denim Jacket", "Coffee Mug", "Running Shoes", "Sci-Fi Novel"]
    departments = ["Engineering", "Sales", "HR", "Marketing", "Finance"]
    roles = ["Developer", "Manager", "Analyst", "Lead Designer", "Recruiter"]
    statuses = ["completed", "pending", "shipped", "cancelled", "active"]
    tags = ["python", "sql", "web", "ml", "devops"]
    post_titles = ["Intro to SQL", "Modern Web Design", "Python Tips", "ML in Production", "Git Guide"]
    
    for table_idx, (table_name, columns) in enumerate(tables.items()):
        # Generate 5 rows of data for each table
        for row_id in range(1, 6):
            col_names = []
            col_vals = []
            
            for col in columns:
                cname = col["name"].lower()
                ctype = col["type"].lower()
                
                col_names.append(col["name"])
                
                # Determine value based on column name & index
                val = None
                
                # Primary key / ID columns
                if cname == "id" or cname.endswith("_id"):
                    if cname == "id":
                        val = row_id
                    elif "customer" in cname:
                        val = (row_id % 5) + 1  # reference customer id
                    elif "product" in cname:
                        val = (row_id % 5) + 1  # reference product id
                    elif "order" in cname:
                        val = (row_id % 5) + 1  # reference order id
                    elif "department" in cname:
                        val = (row_id % 3) + 1  # reference department id (1-3)
                    elif "employee" in cname:
                        val = (row_id % 5) + 1  # reference employee id
                    elif "author" in cname:
                        val = (row_id % 3) + 1  # reference author id
                    elif "post" in cname:
                        val = (row_id % 5) + 1  # reference post id
                    else:
                        val = row_id
                
                # String columns
                elif "char" in ctype or "text" in ctype or ctype == "string":
                    if "email" in cname:
                        val = emails[row_id - 1]
                    elif "name" in cname and "product" in cname:
                        val = product_names[row_id - 1]
                    elif "name" in cname:
                        val = names[row_id - 1]
                    elif "country" in cname:
                        val = countries[row_id - 1]
                    elif "category" in cname:
                        val = categories[row_id - 1]
                    elif "department" in cname:
                        val = departments[(row_id - 1) % len(departments)]
                    elif "role" in cname:
                        val = roles[(row_id - 1) % len(roles)]
                    elif "status" in cname:
                        val = statuses[(row_id - 1) % len(statuses)]
                    elif "tag" in cname:
                        val = tags[row_id - 1]
                    elif "title" in cname:
                        val = post_titles[row_id - 1]
                    elif "bio" in cname or "content" in cname or "body" in cname:
                        val = f"This is some mock contents for row {row_id}."
                    else:
                        val = f"Mock {col['name']} {row_id}"
                
                # Numeric columns
                elif "int" in ctype:
                    if "stock" in cname:
                        val = 50 + (row_id * 10)
                    elif "qty" in cname or "quantity" in cname:
                        val = (row_id % 3) + 1
                    elif "views" in cname:
                        val = row_id * 123
                    else:
                        val = row_id * 10
                elif "float" in ctype or "double" in ctype or "real" in ctype or "numeric" in ctype or "decimal" in ctype:
                    if "price" in cname:
                        val = 9.99 + (row_id * 15.00)
                    elif "total" in cname:
                        val = 19.98 + (row_id * 35.00)
                    elif "salary" in cname:
                        val = 50000.00 + (row_id * 8500.00)
                    elif "budget" in cname:
                        val = 150000.00 + (row_id * 50000.00)
                    elif "score" in cname:
                        val = 3.5 + (row_id * 0.3)
                    else:
                        val = row_id * 1.5
                
                # Date / Time columns
                elif "date" in ctype or "time" in ctype:
                    if "hire" in cname:
                        val = f"2021-0{row_id}-15"
                    elif "published" in cname or "review" in cname:
                        val = f"2026-03-0{row_id} 12:00:00"
                    else:
                        val = f"2026-06-0{row_id} 08:30:00"
                
                # Fallback
                else:
                    val = f"MockValue{row_id}"
                
                # SQL Escape strings
                if isinstance(val, str):
                    escaped_val = val.replace("'", "''")
                    col_vals.append(f"'{escaped_val}'")
                else:
                    col_vals.append(str(val))
                    
            cols_str = ", ".join(col_names)
            vals_str = ", ".join(col_vals)
            inserts.append(f"INSERT INTO {table_name} ({cols_str}) VALUES ({vals_str});")
            
    return inserts

# ── Endpoints ──────────────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    schema_ddl: str = Field(..., alias="schema", description="Database schema (DDL or custom TABLE definitions)")
    question: str = Field(..., description="Natural language question")
    include_explanation: bool = Field(True, description="Whether to include explanation")

class GenerateResponse(BaseModel):
    sql: str
    explanation: Optional[str] = None
    query_type: str = "SELECT"
    tables_used: List[str] = []
    complexity: str = "Simple"
    raw_output: Optional[str] = None

@app.get("/health")
def health():
    return {
        "status": "ok",
        "inference_mode": INFERENCE_MODE,
        "remote_provider": REMOTE_PROVIDER if INFERENCE_MODE == "remote" else None
    }

@app.post("/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    # Standard prompt template
    system_prompt = (
        "You are an expert SQL query generator.\n"
        "Given a database schema and a natural language question, generate the correct SQL query with a clear explanation.\n"
        "Respond ONLY with valid JSON in this exact format (no markdown code blocks, no preamble, no tailing text):\n"
        "{\n"
        "  \"sql\": \"SELECT ...\",\n"
        "  \"explanation\": \"Step-by-step explanation of what the query does\",\n"
        "  \"query_type\": \"SELECT | INSERT | UPDATE | DELETE\",\n"
        "  \"tables_used\": [\"table1\", \"table2\"],\n"
        "  \"complexity\": \"Simple | Moderate | Complex\"\n"
        "}"
    )
    
    user_prompt = f"[SCHEMA]\n{req.schema_ddl}\n\n[QUESTION]\n{req.question}\n\n[SQL]"
    
    if INFERENCE_MODE == "local":
        try:
            pipe = get_local_pipeline()
            full_prompt = f"<s>[INST] <<SYS>>\n{system_prompt}\n<</SYS>>\n\n{user_prompt} [/INST]"
            output = pipe(full_prompt)[0]["generated_text"]
            generated = output.split("[/INST]")[-1].strip()
            
            # Local parser
            result = parse_remote_response(generated)
            return GenerateResponse(
                sql=result.get("sql", ""),
                explanation=result.get("explanation", "") if req.include_explanation else None,
                query_type=result.get("query_type", "SELECT"),
                tables_used=result.get("tables_used", []),
                complexity=result.get("complexity", "Simple"),
                raw_output=generated
            )
        except Exception as e:
            logger.error(f"Local model error: {e}")
            raise HTTPException(status_code=500, detail=f"Local execution error: {e}")
            
    else:  # Remote Mode
        try:
            result = call_remote_llm(system_prompt, user_prompt)
            return GenerateResponse(
                sql=result.get("sql", ""),
                explanation=result.get("explanation", "") if req.include_explanation else None,
                query_type=result.get("query_type", "SELECT"),
                tables_used=result.get("tables_used", []),
                complexity=result.get("complexity", "Simple"),
                raw_output=json.dumps(result)
            )
        except Exception as e:
            logger.error(f"Remote LLM error: {e}")
            raise HTTPException(status_code=500, detail=f"LLM API Error: {e}")

class ExecuteRequest(BaseModel):
    schema_ddl: str = Field(..., alias="schema", description="Database schema DDL statements")
    sql: str = Field(..., description="SQL Query to execute")

class ExecuteResponse(BaseModel):
    success: bool
    columns: List[str] = []
    rows: List[List[Any]] = []
    error: Optional[str] = None
    seeded_data: Dict[str, List[Dict[str, Any]]] = {}

@app.post("/execute", response_model=ExecuteResponse)
def execute_sql(req: ExecuteRequest):
    """
    Setup in-memory SQLite, create schema, generate and seed mock data,
    run the generated query, and return the output.
    """
    try:
        # Convert TABLE syntax to CREATE TABLE
        schema_statements = clean_ddl_statements(req.schema_ddl)
        mock_inserts = generate_mock_inserts(req.schema_ddl)
        
        # Connect to a fresh in-memory SQLite DB
        conn = sqlite3.connect(":memory:")
        cursor = conn.cursor()
        
        # Enable foreign keys
        cursor.execute("PRAGMA foreign_keys = ON;")
        
        # 1. Execute DDL to create tables
        for stmt in schema_statements:
            if stmt.strip():
                try:
                    cursor.execute(stmt)
                except sqlite3.Error as e:
                    return ExecuteResponse(
                        success=False,
                        error=f"DDL Execution Error on statement '{stmt}': {e}"
                    )
        
        # 2. Insert generated mock data
        for insert in mock_inserts:
            try:
                cursor.execute(insert)
            except sqlite3.Error as e:
                # Log insert failure but continue if possible (sometimes relationships conflict)
                logger.warning(f"Mock Data Insert Ignored: {e} for query '{insert}'")
                
        conn.commit()
        
        # Gather information about seeded data to show in frontend
        seeded_data = {}
        tables = parse_tables_and_columns(req.schema_ddl)
        for tbl in tables.keys():
            try:
                cursor.execute(f"SELECT * FROM {tbl} LIMIT 5")
                rows = cursor.fetchall()
                cols = [desc[0] for desc in cursor.description]
                seeded_data[tbl] = [dict(zip(cols, row)) for row in rows]
            except Exception:
                pass
        
        # 3. Execute the generated SQL query
        try:
            cursor.execute(req.sql)
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            conn.close()
            
            # Format row values to strings for easy serialization if necessary
            formatted_rows = []
            for row in rows:
                formatted_rows.append(list(row))
                
            return ExecuteResponse(
                success=True,
                columns=columns,
                rows=formatted_rows,
                seeded_data=seeded_data
            )
        except sqlite3.Error as e:
            conn.close()
            return ExecuteResponse(
                success=False,
                error=f"SQL Query Execution Error: {e}",
                seeded_data=seeded_data
            )
            
    except Exception as e:
        logger.error(f"Sandbox execution crashed: {e}")
        return ExecuteResponse(
            success=False,
            error=f"Internal sandbox failure: {e}"
        )

@app.get("/sample-schemas")
def sample_schemas():
    """Return structured schemas to try in the UI."""
    return {
        "ecommerce": (
            "CREATE TABLE customers (id INT PRIMARY KEY, name VARCHAR(100), email VARCHAR(100), country VARCHAR(50), created_at DATETIME);\n"
            "CREATE TABLE orders (id INT PRIMARY KEY, customer_id INT, total FLOAT, status VARCHAR(20), created_at DATETIME);\n"
            "CREATE TABLE products (id INT PRIMARY KEY, name VARCHAR(100), price FLOAT, category VARCHAR(50), stock INT);\n"
            "CREATE TABLE order_items (id INT PRIMARY KEY, order_id INT, product_id INT, qty INT, unit_price FLOAT);"
        ),
        "hr": (
            "CREATE TABLE employees (id INT PRIMARY KEY, name VARCHAR(100), department_id INT, salary FLOAT, hire_date DATE, role VARCHAR(50));\n"
            "CREATE TABLE departments (id INT PRIMARY KEY, name VARCHAR(100), manager_id INT, budget FLOAT, location VARCHAR(50));\n"
            "CREATE TABLE performance_reviews (id INT PRIMARY KEY, employee_id INT, score FLOAT, review_date DATE, reviewer_id INT);"
        ),
        "blog": (
            "CREATE TABLE posts (id INT PRIMARY KEY, title VARCHAR(200), content TEXT, author_id INT, published_at DATETIME, views INT, status VARCHAR(20));\n"
            "CREATE TABLE authors (id INT PRIMARY KEY, name VARCHAR(100), email VARCHAR(100), bio TEXT);\n"
            "CREATE TABLE comments (id INT PRIMARY KEY, post_id INT, author_name VARCHAR(100), body TEXT, created_at DATETIME);\n"
            "CREATE TABLE tags (id INT PRIMARY KEY, post_id INT, tag VARCHAR(50));"
        )
    }

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    host = os.getenv("HOST", "127.0.0.1")
    uvicorn.run(app, host=host, port=port)
