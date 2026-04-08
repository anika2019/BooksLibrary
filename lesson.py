"""
Ask questions in plain English; Groq turns them into SQL against books.db, then answers in natural language.

Requires: pip install groq pandas python-dotenv
Env: GROQ_API_KEY in .env (project folder)

Run sql_data.py first so books.db and booksinfo_pandas exist.
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from groq import Groq

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "books.db"

load_dotenv(ROOT / ".env")

SQL_SYSTEM_PROMPT = """
You are an expert at converting English questions into a single SQLite SELECT query.
The database file is SQLite. Use only this table:

Table: booksinfo
Columns:
  - id: INTEGER (row id)
  - title: TEXT (book title)
  - price: TEXT storing a numeric string like "44.07" (pounds were removed; compare with CAST(price AS REAL))
  - stock: TEXT (e.g. "In stock")

Rules:
- Output exactly one SQL statement, no explanation.
- Use SQLite syntax. Prefer table name booksinfo.
- For numeric price filters use CAST(price AS REAL), e.g. WHERE CAST(price AS REAL) < 50
- If the question is vague, SELECT * FROM booksinfo LIMIT 20
- Do not use semicolons inside string literals incorrectly; end with one optional semicolon only.
""".strip()


def ensure_booksinfo_view(conn: sqlite3.Connection) -> None:
    """Expose booksinfo_pandas as booksinfo for stable LLM-friendly name."""
    conn.execute(
        """
        CREATE VIEW IF NOT EXISTS booksinfo AS
        SELECT rowid AS id, title, price, stock FROM booksinfo_pandas
        """
    )
    conn.commit()


def extract_sql(llm_text: str) -> str:
    """Pull SQL from model output (handles ```sql ... ``` fences)."""
    text = llm_text.strip()
    m = re.search(r"```(?:sql)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if m:
        text = m.group(1).strip()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith(("SELECT", "WITH")):
            return stripped.rstrip(";").strip()
    return text.rstrip(";").strip()


def is_read_only_sql(sql: str) -> bool:
    """Basic guard: single statement, must start with SELECT or WITH, no obvious mutations."""
    s = sql.strip()
    if not s:
        return False
    if ";" in s.rstrip().rstrip(";"):
        return False
    upper = s.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        return False
    banned = (
        r"\bINSERT\b",
        r"\bUPDATE\b",
        r"\bDELETE\b",
        r"\bDROP\b",
        r"\bALTER\b",
        r"\bREPLACE\b",
        r"\bTRUNCATE\b",
        r"\bATTACH\b",
        r"\bDETACH\b",
        r"\bPRAGMA\b",
    )
    return not any(re.search(p, s, re.IGNORECASE) for p in banned)


def generate_sql_query(client: Groq, user_query: str) -> str:
    completion = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": SQL_SYSTEM_PROMPT},
            {"role": "user", "content": user_query},
        ],
        temperature=0,
    )
    return completion.choices[0].message.content or ""


def run_sql(query: str) -> pd.DataFrame | str:
    if not DB_PATH.is_file():
        return f"Database not found at {DB_PATH}. Run sql_data.py first."
    conn = sqlite3.connect(DB_PATH)
    try:
        ensure_booksinfo_view(conn)
        return pd.read_sql_query(query, conn)
    except Exception as exc:
        return f"SQL error: {exc}"
    finally:
        conn.close()


def generate_natural_response(client: Groq, user_query: str, data: pd.DataFrame | str) -> str:
    if isinstance(data, str):
        payload = data
    elif data.empty:
        payload = "(no rows returned)"
    else:
        payload = data.to_string(index=False)

    comprehension_prompt = f"""The user asked: {user_query}
The query result from the database is:
{payload}

Reply in clear, friendly English. If there are no rows or an error, say so briefly."""
    completion = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[{"role": "user", "content": comprehension_prompt}],
        temperature=0.3,
    )
    return completion.choices[0].message.content or ""


def answer_question(client: Groq, user_query: str) -> str:
    raw = generate_sql_query(client, user_query)
    sql = extract_sql(raw)
    if not is_read_only_sql(sql):
        return (
            "Refusing to run generated SQL (safety check). Raw model output:\n"
            f"{raw}"
        )
    results = run_sql(sql)
    if os.environ.get("LESSON_DEBUG"):
        print("[SQL]", sql, file=sys.stderr)
    return generate_natural_response(client, user_query, results)


def books_chain(query: str) -> str:
    """Entry point for Streamlit / apps: NL → SQL → answer using books.db."""
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        return "Missing GROQ_API_KEY in environment (.env)."
    client = Groq(api_key=api_key)
    return answer_question(client, query)


def main() -> None:
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not api_key:
        print("Set GROQ_API_KEY in .env in the EducationalChatBot folder.", file=sys.stderr)
        sys.exit(1)

    client = Groq(api_key=api_key)
    user_input = input("Ask about the books (or press Enter for demo): ").strip()
    if not user_input:
        user_input = "List all titles and prices."

    print(answer_question(client, user_input))


if __name__ == "__main__":
    main()
