import os
from langchain_community.document_loaders import PyPDFLoader, DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from typing import List
from langchain_core.documents import Document
from langchain_core.chat_history import InMemoryChatMessageHistory

def load_pdf_files(data):
    loader = DirectoryLoader(
        data,
        glob="*.pdf",
        loader_cls=PyPDFLoader
    )
    documents = loader.load()
    return documents

# extracted_data = load_pdf_files("data/")

def filter_to_minimal_docs(docs: List[Document]) -> List[Document]:
    """
    Given a list of Document objects, return a new list of Document objects
    containing only 'source' in metadata and the original page_content.
    """
    minimal_docs: List[Document] = []
    for doc in docs:
        src = doc.metadata.get("source")
        minimal_docs.append(
            Document(
                page_content=doc.page_content,
                metadata={"source": src}
            )
        )
    return minimal_docs

# minimal_docs = filter_to_minimal_docs(extracted_data)
# minimal_docs

def text_split(minimal_docs):
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=20,
    )
    texts_chunk = text_splitter.split_documents(minimal_docs)
    return texts_chunk

# texts_chunk = text_split(minimal_docs)
# texts_chunk

_embedding = None

# FastEmbed model ~90MB, same 384 dims as MiniLM
FASTEMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

def download_embeddings():
    """Return FastEmbed embedding model (~90MB, ONNX)."""
    global _embedding
    if _embedding is not None:
        return _embedding
    model = os.getenv("FASTEMBED_MODEL", FASTEMBED_MODEL)
    print(f"Using FastEmbed (~90MB): {model}")
    from langchain_community.embeddings import FastEmbedEmbeddings
    _embedding = FastEmbedEmbeddings(model_name=model)
    return _embedding

# =========================
# Get by session id
# =========================

session_store = {}


def get_by_session_id(session_id: str):
    if session_id not in session_store:
        session_store[session_id] = InMemoryChatMessageHistory()
    
    return session_store[session_id]


def clear_session(session_id: str) -> bool:
    """Clear chat history for one session. Returns True if the session existed."""
    if session_id not in session_store:
        return False
    session_store[session_id] = InMemoryChatMessageHistory()
    return True


def clear_all_sessions() -> int:
    """Clear chat history for all sessions. Returns number of sessions cleared."""
    count = len(session_store)
    session_store.clear()
    return count


def print_chat_history(session_id: str):
    history = get_by_session_id(session_id)

    print("\n" + "="*50)
    print(f"CHAT HISTORY | Session: {session_id}")
    print("="*50)

    for i, msg in enumerate(history.messages, 1):

        if msg.type == "human":
            role = "USER"
        elif msg.type == "ai":
            role = "ASSISTANT"
        else:
            role = msg.type.upper()

        content = msg.content.replace("\n", " ").strip()

        # truncate long messages
        if len(content) > 120:
            content = content[:120] + "..."

        print(f"{i:02d}. {role}: {content}")

    print("="*50 + "\n")