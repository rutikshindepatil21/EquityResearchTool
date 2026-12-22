"""Retrieve matching document chunks from the cached FAISS vector store."""

from __future__ import annotations

import argparse
import json
import faiss
import numpy as np
import pickle
import sys
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding

from equity_tool.config import CACHE_FILE

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


def load_vectorstore(cache_path: str | Path = CACHE_FILE) -> Any:
    """Load a raw FAISS cache or a legacy serialized vector store."""
    path = Path(cache_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Vector store not found at '{path}'. Process URLs first."
        )
    with path.open("rb") as cache_file:
        cache = pickle.load(cache_file)
    if isinstance(cache, dict):
        if "index" not in cache or "chunks" not in cache:
            raise ValueError("Cached vector store has an unsupported format.")
        return cache

    if not all(hasattr(cache, attribute) for attribute in (
        "index",
        "docstore",
        "index_to_docstore_id",
    )):
        raise ValueError(
            "Cached vector store has an unsupported format. Process URLs again "
            "to rebuild the raw FAISS cache."
        )
    return cache


def get_retriever(
    cache_path: str | Path = CACHE_FILE,
    k: int = 4,
    search_type: str = "similarity",
) -> Any:
    """Return a raw-FAISS-backed retrieval callable."""
    del search_type
    if k < 1:
        raise ValueError("k must be at least 1.")
    return lambda query: retrieve_documents(query, cache_path, k=k)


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

    cache = load_vectorstore(cache_path)

    if not isinstance(cache, dict):
        index = cache.index
        docstore = cache.docstore
        index_to_docstore_id = cache.index_to_docstore_id
        documents_by_id = getattr(docstore, "_dict", {})
        model = getattr(cache, "embedding_function", None)
        if model is None:
            model = TextEmbedding(model_name=EMBEDDING_MODEL, lazy_load=True)
            vector = np.asarray(
                list(model.query_embed(cleaned_query)),
                dtype="float32",
            ).reshape(1, -1)
        else:
            vector = np.asarray(model.embed_query(cleaned_query), dtype="float32").reshape(1, -1)

        result_count = min(k, index.ntotal)
        scores, indices = index.search(vector, result_count)
        results = []
        for score, index_position in zip(scores[0], indices[0]):
            if index_position < 0:
                continue
            document = documents_by_id.get(
                index_to_docstore_id.get(int(index_position))
            )
            if document is None:
                continue
            metadata = dict(getattr(document, "metadata", {}) or {})
            result = {
                "content": str(getattr(document, "page_content", "")),
                "source": str(metadata.get("source", "")),
                "metadata": metadata,
            }
            if with_scores:
                result["score"] = float(score)
            results.append(result)
        return results

    index = cache["index"]
    chunks = cache["chunks"]
    if not isinstance(index, faiss.Index) or len(chunks) != index.ntotal:
        raise ValueError("FAISS index and chunk metadata are inconsistent.")

    model = TextEmbedding(model_name=EMBEDDING_MODEL, lazy_load=True)
    vector = np.asarray(
        list(model.query_embed(cleaned_query)),
        dtype="float32",
    ).reshape(1, -1)
    faiss.normalize_L2(vector)

    result_count = min(k, index.ntotal)
    scores, indices = index.search(vector, result_count)
    results = []
    for score, chunk_index in zip(scores[0], indices[0]):
        if chunk_index < 0:
            continue
        chunk = chunks[chunk_index]
        metadata = dict(chunk.get("metadata", {}))
        result = {
            "content": str(chunk.get("content", "")),
            "source": str(metadata.get("source", "")),
            "metadata": metadata,
        }
        if with_scores:
            result["score"] = float(score)
        results.append(result)
    return results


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
