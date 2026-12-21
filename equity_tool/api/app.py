from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from equity_tool.api.background import (
    clear_cache,
    get_workspace_status,
    process_documents,
    query,
    retrieve_chunks,
)
from equity_tool.api.schemas import (
    ProcessResponse,
    QueryRequest,
    QueryResponse,
    RetrieveRequest,
    RetrieveResponse,
    StatusResponse,
)


app = FastAPI(
    title="Equity Research Tool API",
    description="FastAPI interface for financial news processing and RAG queries.",
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UI_FILE = BASE_DIR / "ui.html"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
async def ui():
    return FileResponse(
        UI_FILE,
        media_type="text/html",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/status", response_model=StatusResponse)
async def status_endpoint():
    try:
        return await get_workspace_status()
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.post("/api/process", response_model=ProcessResponse)
async def process_urls_endpoint():
    try:
        return await process_documents()
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.post("/api/query", response_model=QueryResponse)
async def query_endpoint(request: QueryRequest):
    try:
        return await query(request.question)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.post("/api/retrieve", response_model=RetrieveResponse)
async def retrieve_endpoint(request: RetrieveRequest):
    try:
        return await retrieve_chunks(request.query, request.k)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@app.delete("/api/cache")
async def clear_cache_endpoint():
    await clear_cache()
    return {"status": "cleared"}
