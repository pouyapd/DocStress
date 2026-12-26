"""LangChain's documented question answering over PDFs, behind the DocStress protocol.

    pip install -r examples/systems/requirements-langchain.txt
    ollama pull llama3.1
    python examples/systems/langchain_app.py --port 8001

Put together from two pages of the LangChain documentation (read on 2026-12-26):

* loading, splitting, indexing and search: "Build a semantic search engine with LangChain",
  https://docs.langchain.com/oss/python/langchain/knowledge-base
  (one document per page, 1,000 characters per chunk with 200 overlap, all-mpnet-base-v2
  embeddings, the in-memory vector store, the default of four results);
* the prompt that answers from the results: "Evaluate a RAG application",
  https://docs.langchain.com/langsmith/evaluate-rag-tutorial

The model is the local one of the LlamaIndex example. Its temperature is 0, so that two runs on
the same documents can be compared, and an answer ends after 1,000 tokens, so that a model that
repeats itself cannot block a run. Nothing here was tuned on DocStress's suites.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import pypdf
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_ollama import ChatOllama
from langchain_text_splitters import RecursiveCharacterTextSplitter
from protocol import serve

INSTRUCTIONS = """You are a helpful assistant who is good at analyzing source information and answering questions.
       Use the following source documents to answer the user's questions.
       If you don't know the answer, just say that you don't know.
       Use three sentences maximum and keep the answer concise.

<context>
{docs_string}
</context>"""  # noqa: E501 - copied from the documentation


def load_pdf_pages(path: Path) -> list[Document]:
    reader = pypdf.PdfReader(path)
    return [
        Document(page_content=page.extract_text() or "", metadata={"source": str(path), "page": i})
        for i, page in enumerate(reader.pages)
    ]


class LangChainApp:
    def __init__(self, model: str) -> None:
        self.llm = ChatOllama(model=model, temperature=0, seed=0, num_predict=1000)
        self.embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-mpnet-base-v2",
            encode_kwargs={"normalize_embeddings": True},
        )

    def load(self, folder: Path) -> None:
        self.docs = [page for path in sorted(folder.glob("*.pdf")) for page in load_pdf_pages(path)]
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000, chunk_overlap=200, add_start_index=True
        )
        self.vector_store = InMemoryVectorStore(self.embeddings)
        self.vector_store.add_documents(documents=splitter.split_documents(self.docs))

    def ask(self, question: str) -> dict[str, Any]:
        docs = self.vector_store.similarity_search(question)
        instructions = INSTRUCTIONS.format(docs_string="".join(doc.page_content for doc in docs))
        message = self.llm.invoke(
            [
                {"role": "system", "content": instructions},
                {"role": "user", "content": question},
            ]
        )
        return {
            "answer": message.content,
            "passages": [
                {
                    "filename": Path(doc.metadata["source"]).name,
                    "pages": [doc.metadata["page"] + 1],
                    "text": doc.page_content,
                }
                for doc in docs
            ],
        }

    def extracted(self) -> dict[str, list[str]]:
        pages: dict[str, list[str]] = {}
        for doc in self.docs:
            pages.setdefault(Path(doc.metadata["source"]).name, []).append(doc.page_content)
        return pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--model", default="llama3.1", help="a model of the local Ollama")
    args = parser.parse_args()
    serve(LangChainApp(args.model), args.port)
