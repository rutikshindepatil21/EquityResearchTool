import json
import os
import sys
from datetime import datetime, timezone
from functools import lru_cache
from typing import List, Optional

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from starlette.concurrency import run_in_threadpool

from equity_tool.api.schemas import (
    ProcessResponse,
    QueryResponse,
    RetrieveResponse,
    RetrievedChunk,
    RunMetricsSummary,
    StatusResponse,
)
from equity_tool.config import CACHE_FILE, METRICS_FILE, PROJECT_ROOT, URLS_FILE
from equity_tool.metrics import ProcessingMetrics
from equity_tool.processor import process_urls, read_latest_urls
from equity_tool.prompts import OUT_OF_SCOPE_MESSAGE, TOPIC_CLASSIFIER_PROMPT
from equity_tool.scheduler import job

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from retriver import retrieve_documents


def get_groq_api_key() -> str:
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is not configured. Set it in the environment or "
            "in the project .env file."
        )
    return api_key


@lru_cache(maxsize=1)
def get_answer_llm() -> ChatGroq:
    os.environ["GROQ_API_KEY"] = get_groq_api_key()
    return ChatGroq(temperature=0, model_name="qwen/qwen3.8-27b")


@lru_cache(maxsize=1)
def get_topic_classifier_llm() -> ChatGroq:
    os.environ["GROQ_API_KEY"] = get_groq_api_key()
    return ChatGroq(temperature=0, model_name="qwen/qwen3.8-27b")


def parse_sources(raw_sources) -> List[str]:
    if not raw_sources:
        return []
    return [
        source.strip()
        for source in str(raw_sources).split("\n")
        if source.strip()
    ]


def answer_question(question: str) -> dict:
    matches = retrieve_documents(
        question,
        cache_path=CACHE_FILE,
        k=4,
        with_scores=True,
    )
    context = "\n\n".join(
        f"Source: {match['source']}\n{match['content']}"
        for match in matches
    )
    sources = list(dict.fromkeys(
        match["source"] for match in matches if match["source"]
    ))
    response = get_answer_llm().invoke([
        SystemMessage(content=(
            "Answer the user's question using only the provided context. "
            "If the context does not contain the answer, say so. "
            "At the end, list the source URLs under 'Sources:'; if none, write 'Sources: none'."
        )),
        HumanMessage(content=f"Context:\n{context}\n\nQuestion:\n{question}"),
    ])
    return {"answer": str(response.content), "sources": "\n".join(sources)}


async def process_documents() -> ProcessResponse:
    metrics = ProcessingMetrics()
    try:
        await job()
        urls = await run_in_threadpool(read_latest_urls, URLS_FILE)
        if not urls:
            raise ValueError("No valid URLs found in data/daily_news_links.txt")

        failures = await run_in_threadpool(
            process_urls,
            urls=urls,
            cache_path=CACHE_FILE,
            processing_metrics=metrics,
        )
        metrics.finish(status="success")
        return ProcessResponse(
            status="success",
            url_count=len(urls),
            failed_url_count=len(failures),
            failures=failures,
        )
    except Exception as error:
        metrics.finish(
            status="failed",
            error_type=type(error).__name__,
            error_message=str(error),
        )
        raise


async def query(question: str) -> QueryResponse:
    question = question.strip()
    if not question:
        raise ValueError("Question cannot be empty.")

    classifier_result = await run_in_threadpool(
        get_topic_classifier_llm().invoke,
        [
            SystemMessage(content=TOPIC_CLASSIFIER_PROMPT),
            HumanMessage(content=question),
        ],
    )
    classification = str(classifier_result.content).strip().upper()
    if classification != "ALLOW":
        return QueryResponse(
            allowed=False,
            answer=OUT_OF_SCOPE_MESSAGE,
            sources=[],
        )

    if not CACHE_FILE.exists():
        raise FileNotFoundError(
            "Vector store is not available. Process URLs first."
        )

    result = await run_in_threadpool(answer_question, question)
    return QueryResponse(
        allowed=True,
        answer=str(result.get("answer", "")),
        sources=parse_sources(result.get("sources")),
    )


async def retrieve_chunks(query_text: str, k: int = 4) -> RetrieveResponse:
    cleaned = query_text.strip()
    if not cleaned:
        raise ValueError("Query cannot be empty.")

    raw_results = await run_in_threadpool(
        retrieve_documents,
        query=cleaned,
        cache_path=CACHE_FILE,
        k=k,
        with_scores=True,
    )
    chunks = [RetrievedChunk(**item) for item in raw_results]
    return RetrieveResponse(
        query=cleaned,
        count=len(chunks),
        results=chunks,
    )


def _to_run_summary(record: Optional[dict]) -> Optional[RunMetricsSummary]:
    if not record:
        return None
    return RunMetricsSummary(**{
        field: record.get(field)
        for field in RunMetricsSummary.model_fields
    })


def _read_run_metrics() -> tuple[Optional[RunMetricsSummary], Optional[RunMetricsSummary]]:
    if not METRICS_FILE.exists():
        return None, None
    last_record = None
    last_success_record = None
    with METRICS_FILE.open("r", encoding="utf-8") as metrics_file:
        for line in metrics_file:
            text = line.strip()
            if not text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            last_record = parsed
            if parsed.get("status") == "success":
                last_success_record = parsed
    return _to_run_summary(last_record), _to_run_summary(last_success_record)


def _collect_status() -> StatusResponse:
    cache_ready = CACHE_FILE.exists()
    cache_size_bytes = 0
    cache_updated_at = None
    if cache_ready:
        stat = CACHE_FILE.stat()
        cache_size_bytes = stat.st_size
        cache_updated_at = datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat()

    urls = read_latest_urls(URLS_FILE) if URLS_FILE.exists() else []
    last_run, last_successful_run = _read_run_metrics()
    return StatusResponse(
        vector_store_ready=cache_ready,
        cache_size_bytes=cache_size_bytes,
        cache_updated_at=cache_updated_at,
        available_url_count=len(urls),
        recent_urls=urls,
        last_run=last_run,
        last_successful_run=last_successful_run,
    )


async def get_workspace_status() -> StatusResponse:
    return await run_in_threadpool(_collect_status)


async def clear_cache() -> None:
    await run_in_threadpool(CACHE_FILE.unlink, missing_ok=True)
