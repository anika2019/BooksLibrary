"""
Route user queries to FAQ (policies, borrowing, librarian) vs books (catalog, prices, inventory).

Uses Groq for classification; falls back to keyword rules if the API is unavailable.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from types import SimpleNamespace

from dotenv import load_dotenv
from groq import Groq

load_dotenv(Path(__file__).resolve().parent / ".env")

_DEFAULT_MODEL = os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant")

ROUTER_PROMPT = """You are a strict classifier for a library chatbot.

Reply with exactly one token, lowercase, no punctuation:
- faq — questions about policies, borrowing rules, returns, renewals, rentals, contacting staff, refunds, library hours, membership, or anything NOT asking for specific book titles/prices/stock from the catalog.
- books — questions about book listings, titles, authors in catalog, prices, stock availability, cheapest/most expensive, comparisons, counts of books, or "what books do you have" data queries.

Examples:
- "What is the return policy?" -> faq
- "Can I extend my loan?" -> faq
- "List books under 50" -> books
- "Which titles are in stock?" -> books

User message:
"""


def _route_keywords(text: str) -> str:
    t = text.lower()
    # Strong book-catalog signals
    book_hits = sum(
        1
        for w in (
            "price",
            "prices",
            "cost",
            "£",
            "$",
            "catalog",
            "inventory",
            "in stock",
            "out of stock",
            "title",
            "titles",
            "cheapest",
            "expensive",
            "under $",
            "under £",
            "list all book",
            "how many book",
            "book under",
            "book over",
            "humor section",
        )
        if w in t
    )
    faq_hits = sum(
        1
        for w in (
            "return policy",
            "borrow",
            "borrowing",
            "librarian",
            "rental book",
            "extend my",
            "renew",
            "refund",
            "7 days",
            "contact",
            "purchase the rental",
            "new version",
        )
        if w in t
    )
    if book_hits > faq_hits:
        return "books"
    if faq_hits > book_hits:
        return "faq"
    return "faq"


def _route_llm(text: str) -> str | None:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        return None
    client = Groq(api_key=key)
    completion = client.chat.completions.create(
        model=_DEFAULT_MODEL,
        messages=[
            {"role": "system", "content": ROUTER_PROMPT},
            {"role": "user", "content": text.strip()[:2000]},
        ],
        temperature=0,
        max_tokens=8,
    )
    raw = (completion.choices[0].message.content or "").strip().lower()
    m = re.search(r"\b(faq|books)\b", raw)
    if m:
        return m.group(1)
    return None


def route_query(text: str) -> str:
    """Return 'faq' or 'books'."""
    if not text or not text.strip():
        return "faq"
    llm = _route_llm(text)
    if llm in ("faq", "books"):
        return llm
    return _route_keywords(text)


def router(text: str) -> SimpleNamespace:
    """Compatibility: Streamlit code uses `router(text=query).name`."""
    return SimpleNamespace(name=route_query(text))
