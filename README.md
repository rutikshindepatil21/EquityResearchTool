# 📈 Equity Research Tool

An interactive FastAPI-based application that allows users to perform real-time analysis on financial news articles. It uses LangChain, Groq's qwen3.8-27b model, FastEmbed embeddings, and FAISS to answer user questions based on the content of URLs provided.

---

## 🚀 Features

- 🔗 Processes up to 50 latest financial news URLs
- 🧠 Uses qwen3.8-27b via Groq for intelligent question answering
- 🧾 Splits and embeds content using FastEmbed
- 🧱 Stores embeddings with FAISS vector store
- 🔍 Enables question-answering with document references
- 📄 Displays source links used to generate the response
- 💾 Caches embeddings locally for quick reuse

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | [LangChain](https://github.com/langchain-ai/langchain) |
| LLM | [Groqqwen/qwen3.8-27b](https://groq.com/) |
| Embeddings | [FastEmbed](https://qdrant.github.io/fastembed/) |
| Vector Store | [FAISS](https://github.com/facebookresearch/faiss) |
| UI/API | [FastAPI](https://fastapi.tiangolo.com/) |
| Loader | `partition_html` from Unstructured |

---

## 🧑‍💻 Setup Instructions

### Project Structure

```text
equity_tool/       Application package
  api/             FastAPI routes, UI, schemas, and processing
data/              Runtime URLs, FAISS cache, and metrics
scripts/           Standalone utility launchers
api.py             Uvicorn entry point
pyproject.toml     uv project and dependency configuration
uv.lock            Reproducible resolved dependency lock
```

### 1. Clone the Repository
```bash
git clone https://github.com/rutikshindepatil21/EquityResearchTool.git
cd EquityResearchTool
uv sync
```

### 2. Configure the Groq API Key

Set `GROQ_API_KEY` in your environment:

```powershell
$env:GROQ_API_KEY = "your-groq-api-key"
```

Do not commit the secrets file.

### 3. Run the App

Run the FastAPI browser UI:

```bash
uv run uvicorn api:app --host 127.0.0.1 --port 8000
```

The installed console entry point can also start the server:

```bash
uv run equity-research-tool
```

The FastAPI UI is available at `http://127.0.0.1:8000`. JSON endpoints:

- `POST /api/process` - scrape and build the vector store
- `POST /api/query` - ask a question
- `DELETE /api/cache` - clear the cached vector store
- `GET /api/health` - health check

### 4. Monitor Processing Metrics

Each URL-processing run appends one JSON record to `data\metrics.jsonl`.
The record includes:

- `document_load_seconds`: time to load source documents
- `document_split_seconds`: time to split documents into chunks
- `embedding_seconds`: time to initialize embeddings and build the FAISS index
- `vectorstore_save_seconds`: time to save the FAISS index
- `total_seconds`: total processing time
- `url_count`, `document_count`, and `chunk_count`
- `status` and error details when processing fails

Monitor new entries in PowerShell:

```powershell
Get-Content .\data\metrics.jsonl -Wait
```

### URL Processing Pipeline

The `equity_tool\processor.py` module:

- Reads the latest 50 unique URLs from `data\daily_news_links.txt`
- Loads up to 8 URLs concurrently with a 15-second request timeout
- Records and skips URLs that fail or return no content
- Splits documents, builds the FAISS index, and saves `data\faisss_store.pkl`

The pipeline can be started from the FastAPI UI or with `POST /api/process`.

### Monitor Processing and Resource Usage

Run the standalone monitor to show the latest processing metrics and live
Uvicorn CPU/memory usage:

```powershell
python scripts/monitor.py
```

Print one snapshot and exit:

```powershell
python scripts/monitor.py --once
```

Monitor a specific process:

```powershell
python scripts/monitor.py --pid 17896 --once
```

### Container deployment

Build and run the container with Docker Desktop or Docker Engine running:

```bash
docker build -t equity-research-tool .
docker run --rm -p 8000:8000 --env GROQ_API_KEY="$GROQ_API_KEY" equity-research-tool
```

The container listens on `0.0.0.0:8000`. Mount writable runtime data if processed
cache and metrics must persist:

```bash
docker run --rm -p 8000:8000 \
  --env GROQ_API_KEY="$GROQ_API_KEY" \
  -v "$PWD/data:/app/data" \
  equity-research-tool
```
