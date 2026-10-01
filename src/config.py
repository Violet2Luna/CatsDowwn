"""Configuration and shared constants for the Cat API downloader."""

from pathlib import Path

from rich.console import Console
from rich.theme import Theme

# ─── Theme ───────────────────────────────────────────────────────────

THEME = Theme({
    "info": "#57d1ea",
    "warning": "#fa8419",
    "error": "bold #f3005f",
    "success": "bold #97e023",
    "filename": "#9c64fe",
    "tag": "bold #f3005f",
    "dim": "#615e4b",
})

CONSOLE = Console(theme=THEME)

# ─── Config ──────────────────────────────────────────────────────────

CONFIG = {
    "MAX_PER_PAGE": 100,
    "MAX_RETRIES": 5,
    "DOWNLOAD_WORKERS": 40,
    "TIMEOUT": 60,
    "CHUNK_SIZE": 65536,
    "DB_BATCH_SIZE": 50,
    "DB_FLUSH_INTERVAL": 5.0,
    "CONNECTOR_LIMIT": 100,
    "CONNECTOR_PER_HOST": 50,
    "DNS_TTL": 300,
    "QUEUE_SIZE": 500,
    "PROGRESS_HZ": 10,
    "DIRS": {
        "downloads": Path("Downloads"),
        "cache": Path(".cache"),
    },
    "FILES": {
        "db": Path("Downloads/history.db"),
        "creds": Path(".env"),
    },
    "API_URL": "https://api.thecatapi.com/v1/images/search",
    "EXTS": {".jpg", ".jpeg", ".png", ".gif"},
}
