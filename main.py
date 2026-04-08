import os

# ChromaDB / OpenTelemetry use protobuf; keep <5 in requirements.txt and force pure-Python impl
# so Streamlit Cloud and mixed dependency trees avoid "Descriptors cannot be created directly".
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"

from pathlib import Path

import streamlit as st

from faq import FAQ_CSV, faq_chain, ingest_faq_data_in_chromadb
from lesson import books_chain
from router import router

st.set_page_config(page_title="Educational Library Assistant", page_icon="📚")


@st.cache_resource
def _ensure_faq_chroma() -> None:
    """Load faq_book.csv into Chroma once per app process (restart Streamlit after CSV edits)."""
    ingest_faq_data_in_chromadb(path_to_csv=FAQ_CSV, recreate=False)


def assistant_response(query: str) -> str:
    try:
        _ensure_faq_chroma()
        route = router(text=query).name
        if route == "faq":
            return faq_chain(query)
        if route == "books":
            return books_chain(query)
        return f"I'm sorry, this route ({route}) is not implemented yet."
    except Exception as e:
        return (
            "Something went wrong while processing your request. "
            "If you see API or rate-limit errors, set a smaller model in `.env`, e.g. "
            "`GROQ_MODEL=llama-3.1-8b-instant`. "
            f"Details: {e!s}"
        )


st.title("Educational Library Assistant")
st.caption("Ask about **library policies** (FAQ) or **book catalog** (titles, prices, stock). Queries are routed automatically.")

query = st.chat_input("Ask a question…")
if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if query:
    with st.chat_message("user"):
        st.markdown(query)
    st.session_state.messages.append({"role": "user", "content": query})
    response = assistant_response(query)
    with st.chat_message("assistant"):
        st.markdown(response)
    st.session_state.messages.append({"role": "assistant", "content": response})
