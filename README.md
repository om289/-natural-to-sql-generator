# 🗄️ SQL Query Generator Studio (NL-to-SQL Studio)

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-v0.111+-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SQLite](https://img.shields.io/badge/SQLite-Sandbox-003B57.svg?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![HuggingFace](https://img.shields.io/badge/HuggingFace-Datasets-orange.svg)](https://huggingface.co/)

Convert natural language descriptions into accurate SQL queries, visualize schemas, and test execution outcomes inside a secure sandboxed SQLite database. Designed as a complete showcase portfolio project.

---

## 📌 Overview

This studio translates plain-English business requests (e.g. *"Show me the top 5 customers by total spend"*) into syntactically valid SQL queries. It is powered by a **hybrid inference backend** supporting either a locally fine-tuned Mistral-7B model or cloud LLM APIs, integrated with an **in-memory SQL execution sandbox** that dynamically generates and seeds mock database tables to inspect query outputs instantly.

```mermaid
graph TD
    User([User]) -->|Inputs Schema & Prompt| FE[Frontend UI]
    FE -->|POST /generate| BE[FastAPI Backend Server]
    BE -->|Query| LLM{Hybrid LLM Engine}
    LLM -->|Local Mode| Mistral[Mistral-7B PEFT Adapter]
    LLM -->|Remote Mode| CloudAPI[Gemini / Claude / GPT]
    CloudAPI & Mistral -->|Generated SQL & Explanation| BE
    BE -->|SQL & Text| FE
    FE -->|Run Query| BESandbox[FastAPI Backend /execute]
    BESandbox -->|Parse Schema| SeedGen[Rule-Based Mock Seeder]
    SeedGen -->|CREATE TABLE & INSERT Mocks| SQLite[In-Memory SQLite DB]
    BESandbox -->|Execute Generated SQL| SQLite
    SQLite -->|Data Grid Result / Errors| FE
```

---

## ✨ Key Features

- **🚀 Live SQLite Execution Sandbox**: Run the generated SQL query immediately. The backend reads your schema, creates an in-memory SQLite database, seeds it with realistic mock data, runs the query, and displays the grid result or compiler errors.
- **🌱 Rule-Based Mock Seeder**: Dynamically inspects column names and types (e.g., `email`, `salary`, `date`) and inserts matching mock rows so execution results are meaningful.
- **📁 Interactive Schema Explorer**: A tree-visualizer in the sidebar that parses your DDL statements on-the-fly to show tables, columns, and foreign key relations.
- **🧠 Hybrid Inference Backend**:
  - **Local Mode**: Runs fine-tuned QLoRA PEFT adapters on top of `Mistral-7B-Instruct`.
  - **Remote Mode**: Connects to production LLM APIs (Google Gemini, Anthropic Claude, or OpenAI) for fast server startups without a GPU.
- **🕒 Local Query History**: Caches previous generation results in `localStorage` so you can swap schemas and queries instantly.
- **🎨 Premium Dark Theme**: Beautiful glassmorphic UI styled with custom typography, clean syntax coloring, and responsive columns.

---

## 🗂️ Project Structure

```
sql-query-generator/
├── README.md
├── requirements.txt         # Complete dependency list (ML + Backend + APIs)
├── .env.example             # Configuration templates
├── .env                     # Local settings (API keys & paths)
├── setup.bat                # Automated Windows installer script
├── run_server.bat           # Automated Windows server starter
├── LICENSE                  # MIT License
├── data/
│   ├── raw/                 # Training dataset downloads (Spider / WikiSQL)
│   ├── processed/           # Processed JSONL formatted files
│   └── sample_schemas/      # Static .sql schemas & seeds for manual testing
├── src/
│   ├── __init__.py
│   ├── preprocess.py        # Dataset cleaning, formatting & DDL generation
│   ├── fine_tune.py         # SFTTrainer training script using PEFT / QLoRA
│   └── evaluate.py          # Execution accuracy & exact match evaluation
├── model/
│   └── config.json          # Hyperparameters & prompt templates
├── api/
│   ├── __init__.py
│   └── app.py               # FastAPI backend with SQLite sandbox
└── frontend/
    └── index.html           # Redesigned premium web client
```

---

## ⚙️ Quick Start

### Windows Setup (Automated)

1. Double-click `setup.bat`. This automatically sets up a Python virtual environment (`.venv`), installs requirements, and creates your `.env` configuration file.
2. Open the `.env` file and insert your API keys (e.g., `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY`).
3. Double-click `run_server.bat` to launch the FastAPI backend on `http://127.0.0.1:8000`.
4. Double-click `frontend/index.html` to open the studio interface in your web browser.

### macOS / Linux Setup (Manual)

1. **Create and Activate Virtual Environment**:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. **Install Dependencies**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
3. **Configure Environment**:
   ```bash
   cp .env.example .env
   # Open .env and add your GEMINI_API_KEY or other keys.
   ```
4. **Start Server**:
   ```bash
   uvicorn api.app:app --host 127.0.0.1 --port 8000 --reload
   ```
5. **Open Frontend**: Open `frontend/index.html` in your browser.

---

## 🧠 Model Fine-Tuning & Evaluation

The training scripts are designed to build local custom adapters for Mistral-7B.

### 1. Data Processing
Preprocesses the Yale Spider and Salesforce WikiSQL datasets into standard instruction format. It resolves database structure information and writes DDL schemas to standard JSONL format:
```bash
python src/preprocess.py
```

### 2. Fine-Tuning Pipeline
Uses Hugging Face SFTTrainer to run 4-bit quantized (QLoRA) training on training splits:
```bash
python src/fine_tune.py
```
*Note: Requires an NVIDIA GPU with 12GB+ VRAM.*

### 3. Verification & Evaluation
Runs generated queries and target reference queries side-by-side on SQLite databases to calculate Exact Match (EM) and Execution Accuracy (EX) rates:
```bash
python src/evaluate.py
```

---

## 🛡️ License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
