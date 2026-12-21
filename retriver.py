"""Retrieve matching document chunks from the cached FAISS vector store."""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path
from typing import Any

from langchain_core.documents import Document

from equity_tool.config import CACHE_FILE


def load_vectorstore(cache_path: str | Path = CACHE_FILE) -> Any:
    """Load and return the pickled FAISS vector store from disk."""
    path = Path(cache_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Vector store not found at '{path}'. Process URLs first."
        )
    with path.open("rb") as cache_file:
        return pickle.load(cache_file)


def get_retriever(
    cache_path: str | Path = CACHE_FILE,
    k: int = 4,
    search_type: str = "similarity",
) -> Any:
    """Return a LangChain retriever backed by the cached vector store."""
    if k < 1:
        raise ValueError("k must be at least 1.")
    vectorstore = load_vectorstore(cache_path)
    return vectorstore.as_retriever(
        search_type=search_type,
        search_kwargs={"k": k},
    )


def _format_result(document: Document, score: float | None = None) -> dict[str, Any]:
    metadata = dict(document.metadata or {})
    result: dict[str, Any] = {
        "content": document.page_content,
        "source": str(metadata.get("source", "")),
        "metadata": metadata,
    }
    if score is not None:
        result["score"] = float(score)
    return result


def retrieve_documents(
    query: str,
    cache_path: str | Path = CACHE_FILE,
    k: int = 4,
    with_scores: bool = False,
) -> list[dict[str, Any]]:
    """Retrieve the top-k matching documents for a query from the vector store."""
    cleaned_query = query.strip()
    if not cleaned_query:
        raise ValueError("Query cannot be empty.")
    if k < 1:
        raise ValueError("k must be at least 1.")

    vectorstore = load_vectorstore(cache_path)
    if with_scores:
        matches = vectorstore.similarity_search_with_score(cleaned_query, k=k)
        return [_format_result(doc, score=score) for doc, score in matches]

    documents = vectorstore.similarity_search(cleaned_query, k=k)
    return [_format_result(doc) for doc in documents]


def format_results(results: list[dict[str, Any]]) -> str:
    """Format retrieved document records into readable text."""
    if not results:
        return "No matching documents found."

    sections: list[str] = []
    for index, item in enumerate(results, start=1):
        header = f"[{index}] Source: {item['source'] or 'unknown'}"
        if "score" in item:
            header += f" (score: {item['score']:.4f})"
        sections.append(f"{header}\n{item['content']}")
    return "\n\n---\n\n".join(sections)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments for querying the vector store."""
    parser = argparse.ArgumentParser(
        description="Retrieve relevant documents from the cached FAISS vector store."
    )
    parser.add_argument("query", help="Search query to run against the vector store.")
    parser.add_argument(
        "-k",
        "--top-k",
        type=int,
        default=4,
        dest="k",
        help="Number of top matching chunks to retrieve (default: 4).",
    )
    parser.add_argument(
        "--cache-path",
        type=Path,
        default=CACHE_FILE,
        help=f"Path to the pickled vector store (default: {CACHE_FILE}).",
    )
    parser.add_argument(
        "--scores",
        action="store_true",
        help="Include similarity scores in the results.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for retrieving documents from the vector store."""
    args = parse_args(argv)
    try:
        results = retrieve_documents(
            query=args.query,
            cache_path=args.cache_path,
            k=args.k,
            with_scores=args.scores,
        )
    except (FileNotFoundError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        print(format_results(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
