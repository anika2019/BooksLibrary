"""
Create SQLite database(s) from booksinfo.csv using three approaches:

1. pandas read_csv + DataFrame.to_sql
2. sqlite3 + csv (stdlib only)
3. SQLite CLI: sqlite3 ... .import (falls back to Python if sqlite3 not on PATH)

Output: books.db in this folder with tables booksinfo_pandas, booksinfo_csv, booksinfo_cli
      (and books_cli.db if CLI runs as a separate file — see main)

Requires: pip install pandas (for step 1 only)
"""

from __future__ import annotations

import csv
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
CSV_PATH = ROOT / "booksinfo.csv"
DB_PATH = ROOT / "books.db"


def step1_pandas() -> None:
    """Load CSV with pandas, write table booksinfo_pandas."""
    df = pd.read_csv(CSV_PATH)
    conn = sqlite3.connect(DB_PATH)
    try:
        df.to_sql("booksinfo_pandas", conn, if_exists="replace", index=False)
    finally:
        conn.close()
    print(f"[1] pandas: wrote {len(df)} rows -> {DB_PATH} (booksinfo_pandas)")


def step2_sqlite_csv() -> None:
    """Load CSV with csv module, insert into booksinfo_csv."""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute("DROP TABLE IF EXISTS booksinfo_csv")
        cur.execute(
            """
            CREATE TABLE booksinfo_csv (
                title TEXT NOT NULL,
                price TEXT NOT NULL,
                stock TEXT NOT NULL
            )
            """
        )
        with CSV_PATH.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = [(r["title"], r["price"], r["stock"]) for r in reader]
        cur.executemany(
            "INSERT INTO booksinfo_csv (title, price, stock) VALUES (?, ?, ?)",
            rows,
        )
        conn.commit()
        print(f"[2] sqlite3+csv: wrote {len(rows)} rows -> {DB_PATH} (booksinfo_csv)")
    finally:
        conn.close()


def step3_sqlite_cli() -> None:
    """
    Use the sqlite3 executable .import (skip header).
    Creates books_cli.db so the CLI demo is self-contained if desired.
    """
    cli_db = ROOT / "books_cli.db"
    sqlite3_exe = shutil.which("sqlite3")
    if not sqlite3_exe:
        print(
            "[3] sqlite3 CLI not found on PATH; using Python to fill booksinfo_cli in books.db"
        )
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        try:
            cur.execute("DROP TABLE IF EXISTS booksinfo_cli")
            cur.execute(
                """
                CREATE TABLE booksinfo_cli (
                    title TEXT NOT NULL,
                    price TEXT NOT NULL,
                    stock TEXT NOT NULL
                )
                """
            )
            with CSV_PATH.open(newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows = [(r["title"], r["price"], r["stock"]) for r in reader]
            cur.executemany(
                "INSERT INTO booksinfo_cli (title, price, stock) VALUES (?, ?, ?)",
                rows,
            )
            conn.commit()
            print(
                f"[3] fallback: wrote {len(rows)} rows -> {DB_PATH} (booksinfo_cli)"
            )
        finally:
            conn.close()
        return

    # Fresh CLI database file (step 3 as documented: sqlite3 books.db ...)
    if cli_db.exists():
        cli_db.unlink()
    # Create empty DB and table so .import has a target schema
    create_sql = """
    CREATE TABLE booksinfo_cli (
        title TEXT NOT NULL,
        price TEXT NOT NULL,
        stock TEXT NOT NULL
    );
    """
    subprocess.run(
        [sqlite3_exe, str(cli_db), create_sql],
        check=True,
        cwd=str(ROOT),
    )
    imp = str(CSV_PATH.resolve())
    # .import --skip 1 skips header row
    cmd = f'.mode csv\n.import --skip 1 "{imp}" booksinfo_cli\n'
    subprocess.run(
        [sqlite3_exe, str(cli_db)],
        input=cmd,
        text=True,
        check=True,
        cwd=str(ROOT),
    )
    print(f"[3] CLI: wrote -> {cli_db} (booksinfo_cli)")


def main() -> None:
    if not CSV_PATH.is_file():
        print(f"Missing {CSV_PATH}", file=sys.stderr)
        sys.exit(1)
    step1_pandas()
    step2_sqlite_csv()
    step3_sqlite_cli()
    print("Done.")


if __name__ == "__main__":
    main()
