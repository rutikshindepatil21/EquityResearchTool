from typing import List, Optional

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    question: str = Field(min_length=1)


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1)
    k: int = Field(default=4, ge=1, le=20)


class ProcessResponse(BaseModel):
    status: str
    url_count: int
    failed_url_count: int
    failures: List[dict]


class QueryResponse(BaseModel):
    allowed: bool
    answer: str
    sources: List[str]


class RetrievedChunk(BaseModel):
    content: str
    source: str
    metadata: dict
    score: Optional[float] = None


class RetrieveResponse(BaseModel):
    query: str
    count: int
    results: List[RetrievedChunk]


class RunMetricsSummary(BaseModel):
    timestamp: Optional[str] = None
    status: Optional[str] = None
    url_count: Optional[int] = None
    document_count: Optional[int] = None
    failed_url_count: Optional[int] = None
    chunk_count: Optional[int] = None
    scraping_seconds: Optional[float] = None
    document_load_seconds: Optional[float] = None
    document_split_seconds: Optional[float] = None
    embedding_seconds: Optional[float] = None
    vectorstore_save_seconds: Optional[float] = None
    total_seconds: Optional[float] = None
    error_type: Optional[str] = None
    error_message: Optional[str] = None


class StatusResponse(BaseModel):
    vector_store_ready: bool
    cache_size_bytes: int
    cache_updated_at: Optional[str] = None
    available_url_count: int
    recent_urls: List[str]
    last_run: Optional[RunMetricsSummary] = None
    last_successful_run: Optional[RunMetricsSummary] = None
