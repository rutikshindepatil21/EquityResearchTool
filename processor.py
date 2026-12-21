"""Backward-compatible imports for the previous processor module."""

from equity_tool.processor import (
    FastEmbedEmbeddings,
    load_documents_concurrently,
    load_url,
    process_urls,
    read_latest_urls,
)

__all__ = [
    "FastEmbedEmbeddings",
    "load_documents_concurrently",
    "load_url",
    "process_urls",
    "read_latest_urls",
]
