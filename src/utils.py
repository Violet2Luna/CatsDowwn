"""Utility functions: logging setup, credential loading, file validation."""

import logging
from pathlib import Path
from typing import Optional

from rich.logging import RichHandler

from .config import CONSOLE, CONFIG


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=CONSOLE, rich_tracebacks=True,
                              markup=True, show_path=False)],
    )


def load_api_key() -> Optional[str]:
    creds_file = CONFIG["FILES"]["creds"]
    if not creds_file.exists():
        creds_file.write_text("x-api-key=\n")
        CONSOLE.print(f"[warning]Created {creds_file}. Put your API key there.[/warning]")
        return None
    for line in creds_file.read_text().splitlines():
        if line.startswith("x-api-key="):
            key = line.split("=", 1)[1].strip()
            return key or None
    return None


def is_valid_file(filepath: Path) -> bool:
    try:
        if not filepath.exists() or filepath.stat().st_size == 0:
            return False
        with open(filepath, "rb") as f:
            header = f.read(20)
        if header.strip().startswith(b"<"):
            return False
        return True
    except Exception:
        return False
