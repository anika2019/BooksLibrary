"""
FAQ RAG for EducationalChatBot: embed `faq_book.csv` (question / answer) in ChromaDB, retrieve by similarity, answer with Groq.

Requires:
  pip install chromadb pandas groq python-dotenv sentence-transformers

Env (`.env` in project folder):
  GROQ_API_KEY   — required
  GROQ_MODEL     — optional (default: llama-3.1-8b-instant)
  FAQ_CHROMA_PATH — optional override for Chroma persist directory
  FAQ_COLLECTION  — optional collection name (default: faq_books)
  FAQ_DISTANCE_MAX — optional max distance to accept a match (default: 0.6)
"""

from __future__ import annotations

import os

# Must run before `import chromadb` (protobuf compatibility).
os.environ.setdefault("PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION", "python")

from pathlib import Path

import chromadb
import pandas as pd
from chromadb.utils import embedding_functions
from dotenv import load_dotenv
from groq import APIStatusError, Groq

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

FAQ_CSV = ROOT / "faq_book.csv"
CHROMA_DIR = Path(os.environ.get("FAQ_CHROMA_PATH", str(ROOT / "chroma_faq")))
COLLECTION_NAME = os.environ.get("FAQ_COLLECTION", "faq_books")
_DEFAULT_GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.1-8b-instant")

# Sentence embeddings for FAQ questions (same pattern as typical Chroma + ST setups).
ef = embedding_functions.SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")

chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY", ""))


def _collection_names() -> list[str]:
    return [c.name for c in chroma_client.list_collections()]


def ingest_faq_data_in_chromadb(
    path_to_csv: Path | str | None = None,
    *,
    recreate: bool = False,
) -> None:
    """
    Load FAQ rows from CSV (columns: question, answer) and upsert into ChromaDB.

    Set recreate=True to drop and rebuild the collection (e.g. after editing the CSV).
    """
    csv_path = Path(path_to_csv or FAQ_CSV)
    if not csv_path.is_file():
        raise FileNotFoundError(f"FAQ CSV not found: {csv_path}")

    df = pd.read_csv(csv_path, encoding="utf-8")
    df.columns = [c.strip() for c in df.columns]
    for col in ("question", "answer"):
        if col not in df.columns:
            raise ValueError(f"CSV must contain columns 'question' and 'answer'; got {list(df.columns)}")

    df = df.dropna(subset=["question", "answer"])
    df["question"] = df["question"].astype(str).str.strip()
    df["answer"] = df["answer"].astype(str).str.strip()
    df = df[df["question"].str.len() > 0]

    if df.empty:
        raise ValueError("No FAQ rows to ingest after cleaning.")

    if recreate and COLLECTION_NAME in _collection_names():
        chroma_client.delete_collection(name=COLLECTION_NAME)

    if COLLECTION_NAME not in _collection_names():
        collection = chroma_client.create_collection(
            name=COLLECTION_NAME,
            embedding_function=ef,
        )
    else:
        collection = chroma_client.get_collection(name=COLLECTION_NAME, embedding_function=ef)
        try:
            existing = collection.get()
            if existing and existing.get("ids"):
                collection.delete(ids=existing["ids"])
        except Exception:
            pass

    documents = df["question"].tolist()
    metadatas = [{"answer": a[:8000]} for a in df["answer"].tolist()]
    ids = [f"faq_{i}" for i in range(len(documents))]

    collection.add(
        documents=documents,
        metadatas=metadatas,
        ids=ids,
    )
    print(f"Ingested {len(documents)} FAQ rows into Chroma collection '{COLLECTION_NAME}' at {CHROMA_DIR}")


def get_relevant_faq_from_chromadb(query: str, n_results: int = 2):
    collection = chroma_client.get_collection(name=COLLECTION_NAME, embedding_function=ef)
    results = collection.query(
        query_texts=[query],
        n_results=n_results,
    )
    max_dist = float(os.environ.get("FAQ_DISTANCE_MAX", "0.6"))
    dists = results.get("distances") or []
    if not dists or not dists[0]:
        return None
    if dists[0][0] > max_dist:
        return None
    return results


def _truncate_context(text: str, max_chars: int = 6000) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n…"


def _groq_model() -> str:
    return os.getenv("GROQ_MODEL") or _DEFAULT_GROQ_MODEL


def get_answer_from_groq(query: str, context: str) -> str:
    context = _truncate_context(context)
    prompt = f"""You are a helpful library / bookstore assistant. Answer using only the CONTEXT below. If the answer is not contained there, say you do not have that information.

CONTEXT:
{context}

QUESTION: {query}"""
    completion = groq_client.chat.completions.create(
        model=_groq_model(),
        messages=[{"role": "user", "content": prompt}],
        max_tokens=512,
        temperature=0.2,
    )
    return completion.choices[0].message.content or ""


def _faq_answer_without_llm(results) -> str:
    parts = [r.get("answer", "").strip() for r in results["metadatas"][0] if r.get("answer")]
    if not parts:
        return "I'm sorry, I couldn't find a clear answer for that."
    if len(parts) == 1:
        return parts[0]
    return "Here is what I found:\n\n" + "\n\n".join(f"• {p}" for p in parts)


def faq_chain(query: str) -> str:
    if not os.getenv("GROQ_API_KEY"):
        return "Missing GROQ_API_KEY in environment (.env)."

    results = get_relevant_faq_from_chromadb(query=query)
    if results is None:
        return "I'm sorry, I don't have any information on that topic in my records."

    context = "\n\n".join(
        r.get("answer", "") for r in results["metadatas"][0] if r.get("answer")
    )
    if os.environ.get("FAQ_DEBUG"):
        print("Context retrieved from ChromaDB:\n", context)

    try:
        return get_answer_from_groq(query, context)
    except APIStatusError as e:
        if getattr(e, "status_code", None) in (413, 429):
            return _faq_answer_without_llm(results)
        raise


if __name__ == "__main__":
    recreate = os.environ.get("FAQ_RECREATE", "").lower() in ("1", "true", "yes")
    ingest_faq_data_in_chromadb(path_to_csv=FAQ_CSV, recreate=recreate)

    demo = "What is the return policy for borrowed books?"
    user_q = os.environ.get("FAQ_QUERY", demo).strip() or demo
    print("Query:", user_q)
    print(faq_chain(query=user_q))
