# Educational Library Assistant (Streamlit)

This is a Streamlit chatbot that routes user queries to:

- **FAQ RAG flow** (library policies and general Q&A) using ChromaDB
- **Books flow** (catalog/price/stock questions) using SQLite + Groq

## Run locally

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Create a `.env` file in the project root:

```env
GROQ_API_KEY=your_key_here
GROQ_MODEL=llama-3.1-8b-instant
```

4. Start the app:

```bash
streamlit run main.py
```

## Deploy on Streamlit Cloud

1. Push this repo to GitHub (done).
2. In Streamlit Cloud, create a new app:
   - **Repository:** `anika2019/BooksLibrary`
   - **Branch:** `main`
   - **Main file path:** `main.py`
3. Open **App settings -> Secrets** and add:

```toml
GROQ_API_KEY="your_key_here"
GROQ_MODEL="llama-3.1-8b-instant"
```

4. Deploy the app.

## Notes

- Do not commit `.env`.
- First app start may take longer because embeddings/vector store initialization runs once.

## Troubleshooting (Streamlit Cloud)

If you see `TypeError: Descriptors cannot be created directly` from protobuf:

- `requirements.txt` pins `protobuf>=3.20,<5` so pip does not install protobuf 5.x, which commonly triggers this with ChromaDB / gRPC.
- The app sets `PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION=python` at startup before importing Chroma.
- After changing dependencies, use **Reboot app** on Streamlit Cloud so the new environment is used.
