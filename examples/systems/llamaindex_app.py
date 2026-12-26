"""LlamaIndex's documented question answering with local models, behind the DocStress protocol.

    pip install -r examples/systems/requirements-llamaindex.txt
    ollama pull llama3.1
    python examples/systems/llamaindex_app.py --port 8002

The query engine of "Starter Tutorial (Using Local LLMs)" (read on 2026-12-26):
https://developers.llamaindex.ai/python/framework/getting_started/starter_example_local/
Reader, chunking, number of passages (two) and prompt are the defaults of the library; the
embedding model and the language model are the ones the tutorial names. Added are temperature 0,
so that two runs on the same documents can be compared, and a limit of 1,000 tokens per answer,
so that a model that repeats itself cannot block a run. Nothing here was tuned on DocStress's
suites.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from llama_index.core import Settings, SimpleDirectoryReader, VectorStoreIndex
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.ollama import Ollama
from protocol import serve


class LlamaIndexApp:
    def __init__(self, model: str) -> None:
        Settings.embed_model = HuggingFaceEmbedding(model_name="BAAI/bge-base-en-v1.5")
        Settings.llm = Ollama(
            model=model,
            request_timeout=360.0,
            context_window=8000,
            temperature=0,
            additional_kwargs={"seed": 0, "num_predict": 1000},
        )

    def load(self, folder: Path) -> None:
        self.documents = SimpleDirectoryReader(str(folder)).load_data()  # one document per page
        self.query_engine = VectorStoreIndex.from_documents(self.documents).as_query_engine()

    def ask(self, question: str) -> dict[str, Any]:
        response = self.query_engine.query(question)
        return {
            "answer": str(response),
            "passages": [
                {
                    "filename": node.metadata["file_name"],
                    "pages": [int(node.metadata["page_label"])],
                    "text": node.node.get_content(),
                }
                for node in response.source_nodes
            ],
        }

    def extracted(self) -> dict[str, list[str]]:
        pages: dict[str, list[str]] = {}
        for document in self.documents:
            pages.setdefault(document.metadata["file_name"], []).append(document.text)
        return pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--model", default="llama3.1", help="a model of the local Ollama")
    args = parser.parse_args()
    serve(LlamaIndexApp(args.model), args.port)
