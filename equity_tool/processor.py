import os
import faiss
import numpy as np
import pickle
import tempfile
from concurrent.futures import ThreadPoolExecutor
from typing import List
import requests
from fastembed import TextEmbedding
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from unstructured.partition.html import partition_html
from equity_tool.scraper import clean_article_url, is_moneycontrol_article_url

LATEST_URL_LIMIT = 50
MAX_WORKERS = 12
REQUEST_TIMEOUT_SECONDS = 15
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


class FastEmbedEmbeddings(Embeddings):
    """Compatibility for caches serialized with the previous embeddings class."""

    def __init__(self, model_name: str = EMBEDDING_MODEL):
        self.model_name = model_name
        self.model = TextEmbedding(model_name=model_name, lazy_load=True)

    def __getstate__(self):
        return {"model_name": self.model_name}

    def __setstate__(self, state):
        self.model_name = state["model_name"]
        self.model = TextEmbedding(model_name=self.model_name, lazy_load=True)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [
            embedding.tolist()
            for embedding in self.model.embed(texts, batch_size=256, parallel=None)
        ]

    def embed_query(self, text: str) -> List[float]:
        return next(self.model.query_embed(text)).tolist()


def read_latest_urls(file_path, limit=LATEST_URL_LIMIT):
    with open(file_path, "r", encoding="utf-8") as file:
        lines = file.readlines()

    urls = []
    seen = set()
    for line in reversed(lines):
        url = clean_article_url(line.strip())
        if url and is_moneycontrol_article_url(url) and url not in seen:
            seen.add(url)
            urls.append(url)
            if len(urls) == limit:
                break

    return urls


def load_url(url, timeout_seconds=REQUEST_TIMEOUT_SECONDS):
    try:
        response = requests.get(
            url,
            timeout=timeout_seconds,
            headers={"User-Agent": "EquityResearchTool/1.0"},
        )
        response.raise_for_status()
    except requests.RequestException as error:
        return None, {
            "url": url,
            "error_type": type(error).__name__,
            "error_message": str(error),
        }

    try:
        elements = partition_html(text=response.text)
    except Exception as error:
        return None, {
            "url": url,
            "error_type": type(error).__name__,
            "error_message": str(error),
        }

    content = "\n\n".join(str(element) for element in elements)
    if not content.strip():
        return None, {
            "url": url,
            "error_type": "EmptyDocument",
            "error_message": "The URL produced no extractable content.",
        }

    return Document(page_content=content, metadata={"source": url}), None


def load_documents_concurrently(
    urls,
    max_workers=MAX_WORKERS,
    timeout_seconds=REQUEST_TIMEOUT_SECONDS,
):
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        results = executor.map(
            lambda url: load_url(url, timeout_seconds),
            urls,
        )

    documents = []
    failures = []
    for document, failure in results:
        if document is not None:
            documents.append(document)
        else:
            failures.append(failure)

    return documents, failures


def process_urls(
    urls,
    cache_path,
    processing_metrics,
    status_callback=None,
    max_workers=MAX_WORKERS,
    timeout_seconds=REQUEST_TIMEOUT_SECONDS,
):
    processing_metrics.add("url_count", len(urls))

    canonical_urls = []
    seen_urls = set()
    for url in urls:
        canonical_url = clean_article_url(url)
        if canonical_url and canonical_url not in seen_urls:
            seen_urls.add(canonical_url)
            canonical_urls.append(canonical_url)

    existing_index = None
    existing_chunks = []
    embedded_sources = set()
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "rb") as cache_file:
                cache = pickle.load(cache_file)
            if (
                isinstance(cache, dict)
                and "index" in cache
                and "chunks" in cache
                and isinstance(cache["index"], faiss.Index)
                and len(cache["chunks"]) == cache["index"].ntotal
            ):
                existing_index = cache["index"]
                existing_chunks = cache["chunks"]
                for source in cache.get("embedded_sources", []):
                    canonical_source = clean_article_url(str(source))
                    if canonical_source:
                        embedded_sources.add(canonical_source)
                for chunk in existing_chunks:
                    source = clean_article_url(
                        str((chunk.get("metadata") or {}).get("source", ""))
                    )
                    if source:
                        embedded_sources.add(source)
        except (OSError, EOFError, pickle.UnpicklingError, AttributeError, TypeError):
            existing_index = None
            existing_chunks = []
            embedded_sources = set()

    new_urls = [
        url for url in canonical_urls
        if url not in embedded_sources
    ]
    processing_metrics.add("already_embedded_url_count", len(canonical_urls) - len(new_urls))
    processing_metrics.add("new_url_count", len(new_urls))

    if not new_urls:
        processing_metrics.add("document_count", len(existing_chunks))
        processing_metrics.add("chunk_count", len(existing_chunks))
        processing_metrics.add("failed_url_count", 0)
        processing_metrics.add("failed_urls", [])
        return []

    if status_callback:
        status_callback("Data Loading...Started...✅✅✅")
    with processing_metrics.measure("document_load_seconds"):
        documents, failures = load_documents_concurrently(
            new_urls,
            max_workers=max_workers,
            timeout_seconds=timeout_seconds,
        )

    processing_metrics.add("document_count", len(documents))
    processing_metrics.add("failed_url_count", len(failures))
    processing_metrics.add("failed_urls", failures)
    if not documents:
        raise ValueError("No documents could be loaded from the selected URLs.")

    text_splitter = RecursiveCharacterTextSplitter(
        separators=["\n# ", "\n## ", "\n### ", "\n\n", "\n", " ", ""],
        chunk_size=512,
        chunk_overlap=64,
    )
    if status_callback:
        status_callback("Text Splitter...Started...✅✅✅")
    with processing_metrics.measure("document_split_seconds"):
        chunks = text_splitter.split_documents(documents)
    processing_metrics.add("chunk_count", len(chunks))

    if status_callback:
        status_callback("Embedding Vector Started Building...✅✅✅")
    with processing_metrics.measure("embedding_seconds"):
        embedding_model = TextEmbedding(model_name=EMBEDDING_MODEL, lazy_load=True)
        chunk_texts = [chunk.page_content for chunk in chunks]
        vectors = np.asarray(
            list(embedding_model.embed(chunk_texts, batch_size=256, parallel=None)),
            dtype="float32",
        )
        if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
            raise ValueError("Embedding model returned an unexpected vector shape.")

        faiss.normalize_L2(vectors)
        if existing_index is not None and existing_index.d == vectors.shape[1]:
            index = existing_index
            index.add(vectors)
        else:
            index = faiss.IndexFlatIP(vectors.shape[1])
            index.add(vectors)
            existing_chunks = []

        new_chunk_records = [
            {
                "content": chunk.page_content,
                "metadata": dict(chunk.metadata),
            }
            for chunk in chunks
        ]
        cache = {
            "index": index,
            "chunks": existing_chunks + new_chunk_records,
            "embedded_sources": sorted(
                embedded_sources | {
                    source
                    for document in documents
                    if (source := clean_article_url(
                        str(document.metadata.get("source", ""))
                    ))
                }
            ),
        }

    with processing_metrics.measure("vectorstore_save_seconds"):
        directory = os.path.dirname(cache_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        temporary_file = tempfile.NamedTemporaryFile(
            mode="wb",
            dir=directory or ".",
            delete=False,
        )
        try:
            with temporary_file:
                pickle.dump(cache, temporary_file)
            os.replace(temporary_file.name, cache_path)
        except Exception:
            if os.path.exists(temporary_file.name):
                os.remove(temporary_file.name)
            raise

    return failures
