from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"

CACHE_FILE = DATA_DIR / "faisss_store.pkl"
URLS_FILE = DATA_DIR / "daily_news_links.txt"
METRICS_FILE = DATA_DIR / "metrics.jsonl"
