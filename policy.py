import logging
import os

import docx
import fitz  # PyMuPDF
from langchain.agents import tool
from langchain.chains import create_retrieval_chain
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate

from agent_utils import build_agent_executor
from llm import get_chat_model, get_embeddings
from prompt import policy_prompt

llm = get_chat_model()

POLICY_DIR = os.getenv("POLICY_DIR", "policies")
ATTACHMENTS_DIR = os.getenv("ATTACHMENTS_DIR", "attachments")

RAG_PROMPT = ChatPromptTemplate.from_template(
    """Answer the question using only the policy context below. If the answer isn't
in the context, say so instead of guessing.

Context:
{context}

Question: {input}"""
)


def extract_text(file_path):
    """Read plain text out of a .pdf, .docx or .txt file. Returns None for anything else."""
    if file_path.endswith(".pdf"):
        with fitz.open(file_path) as doc:
            return "".join(page.get_text() for page in doc)
    if file_path.endswith(".docx"):
        return "\n".join(p.text for p in docx.Document(file_path).paragraphs)
    if file_path.endswith(".txt"):
        with open(file_path, encoding="utf-8") as f:
            return f.read()
    return None


def chunk_text(text, source, chunk_size=1000, overlap=200):
    return [
        Document(page_content=text[start:start + chunk_size], metadata={"source": source})
        for start in range(0, len(text), chunk_size - overlap)
    ]


def load_documents(directory):
    documents = []
    if not os.path.isdir(directory):
        return documents

    for filename in sorted(os.listdir(directory)):
        text = extract_text(os.path.join(directory, filename))
        if text is None:
            logging.info(f"Skipping unsupported file: {filename}")
            continue
        documents.extend(chunk_text(text, filename))
    return documents


_retriever = None


def get_retriever():
    """Build the FAISS index over the policy documents once and reuse it."""
    global _retriever
    if _retriever is None:
        documents = load_documents(POLICY_DIR)
        if not documents:
            raise FileNotFoundError(f"No policy documents found in '{POLICY_DIR}'.")
        _retriever = FAISS.from_documents(documents, get_embeddings()).as_retriever()
    return _retriever


@tool
def policy_inquiry(email_text: str) -> str:
    """Answers questions about company/insurance policies using the policy documents
    and any attachments that came with the email."""
    try:
        attachment_text = "\n".join(doc.page_content for doc in load_documents(ATTACHMENTS_DIR))

        query_prompt = (
            "Based on the email below"
            + (" and its attachment" if attachment_text else "")
            + ", write a specific search query to find the company policy that best "
            "answers the sender's question. Reply with the query only.\n\n"
            f"Email:\n{email_text}\n"
        )
        if attachment_text:
            query_prompt += f"\nAttachment content:\n{attachment_text[:8000]}\n"

        query = llm.invoke(query_prompt).content.strip()

        retriever = get_retriever()
        chain = create_retrieval_chain(retriever, create_stuff_documents_chain(llm, RAG_PROMPT))
        result = chain.invoke({"input": query})

        sources = sorted({doc.metadata.get("source", "unknown") for doc in result.get("context", [])})
        return f"{result['answer']}\n\nSources: {', '.join(sources) or 'none'}"
    except Exception as e:
        return f"Error processing the policy inquiry: {e}"


agent_policy_executor = build_agent_executor(llm, policy_prompt, [policy_inquiry])
