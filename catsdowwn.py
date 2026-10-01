#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "aiohttp",
#     "aiofiles",
#     "rich",
# ]
# ///

"""
The Cat API Async Downloader — simplificado.

Uso:
    uv run catsdl.py                      # descarga infinita
    uv run catsdl.py -n 200               # 200 gatitos
    uv run catsdl.py -b beng              # raza específica (breed_id)
    uv run catsdl.py -w 40 -n 500         # 40 workers, 500 imágenes

credentials.txt:
    x-api-key=tu_api_key_aqui
"""

import argparse
import asyncio
import json
import logging
import random
import signal
import sqlite3
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

import aiohttp
import aiofiles

from rich.console import Console
from rich.logging import RichHandler
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)
from rich.theme import Theme
from rich.traceback import install

install(show_locals=True)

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
        "creds": Path("credentials.txt"),
    },
    "API_URL": "https://api.thecatapi.com/v1/images/search",
    "EXTS": {".jpg", ".jpeg", ".png", ".gif"},
}


# ─── Database Handler ────────────────────────────────────────────────

class DBHandler:
    def __init__(self):
        self.db_path = CONFIG["FILES"]["db"]
        self.db_path.parent.mkdir(exist_ok=True, parents=True)
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._pending: List[tuple] = []
        self.setup_tables()
        self.optimize()

    def setup_tables(self):
        c = self.conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS images (
                id TEXT PRIMARY KEY,
                url TEXT,
                filename TEXT,
                json_data TEXT,
                downloaded BOOLEAN DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("CREATE INDEX IF NOT EXISTS idx_url ON images(url)")
        self.conn.commit()

    def optimize(self):
        c = self.conn.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA cache_size=-64000")
        c.execute("PRAGMA temp_store=MEMORY")

    def load_downloaded_urls(self) -> Set[str]:
        c = self.conn.cursor()
        c.execute("SELECT url FROM images WHERE downloaded = 1")
        return {row[0] for row in c.fetchall()}

    def add_pending(self, image_data: Dict, filename: str):
        self._pending.append((
            image_data.get("id"),
            image_data.get("url"),
            filename,
            json.dumps(image_data),
        ))
        if len(self._pending) >= CONFIG["DB_BATCH_SIZE"]:
            self.flush()

    def flush(self):
        if not self._pending:
            return
        try:
            c = self.conn.cursor()
            c.executemany(
                "INSERT OR REPLACE INTO images (id, url, filename, json_data, downloaded)"
                " VALUES (?, ?, ?, ?, 1)",
                self._pending,
            )
            self.conn.commit()
            self._pending.clear()
        except sqlite3.Error as e:
            logging.error(f"DB flush error: {e}")

    def close(self):
        self.flush()
        self.conn.close()


# ─── Utilities ───────────────────────────────────────────────────────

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
        CONSOLE.print(f"[warning]Creado {creds_file}. Pon tu API key ahí.[/warning]")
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


# ─── Async Downloader ────────────────────────────────────────────────

class AsyncDownloader:
    def __init__(self, breed_id: Optional[str], count_limit: Optional[int]):
        for d in CONFIG["DIRS"].values():
            d.mkdir(exist_ok=True, parents=True)

        self.breed_id = breed_id
        self.count_limit = count_limit
        self.api_key = load_api_key()

        self.db = DBHandler()
        self.downloaded_urls: Set[str] = self.db.load_downloaded_urls()

        self.stats = {"success": 0, "failed": 0, "skipped": 0, "bytes": 0}
        self.stop_event = asyncio.Event()
        self.interrupted = False
        self._last_progress = 0.0

    # ── Helpers ─────────────────────────────────────────────────────

    def check_limits(self) -> bool:
        if self.stop_event.is_set():
            return True
        if self.count_limit and self.stats["success"] >= self.count_limit:
            self.stop_event.set()
            return True
        return False

    def _headers(self) -> Dict[str, str]:
        h = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/115.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
        }
        if self.api_key:
            h["x-api-key"] = self.api_key
        return h

    # ── Page fetcher ────────────────────────────────────────────────

    async def fetch_page(
        self,
        session: aiohttp.ClientSession,
        page: int,
    ) -> List[Dict]:
        url = (
            f"{CONFIG['API_URL']}"
            f"?limit={CONFIG['MAX_PER_PAGE']}"
            f"&page={page}"
        )
        if self.breed_id:
            url += f"&breed_ids={self.breed_id}"

        for attempt in range(CONFIG["MAX_RETRIES"]):
            if self.stop_event.is_set():
                return []
            try:
                async with session.get(
                    url, headers=self._headers(),
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as r:
                    if r.status == 429:
                        wait = min(2 ** attempt + random.random() * 3, 30)
                        logging.warning(f"429 on page {page}, backoff {wait:.1f}s")
                        await asyncio.sleep(wait)
                        continue
                    if r.status != 200:
                        logging.warning(f"API {r.status} on page {page}")
                        await asyncio.sleep(min(2 ** attempt, 15))
                        continue

                    try:
                        data = await r.json(content_type=None)
                    except (json.JSONDecodeError, Exception):
                        logging.error(f"JSON decode failed page {page}")
                        await asyncio.sleep(min(2 ** attempt, 15))
                        continue

                    if isinstance(data, list):
                        return [p for p in data if p.get("url")]
                    return []

            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                logging.error(f"Fetch page {page}: {e}")
                await asyncio.sleep(min(2 ** attempt + random.random(), 15))
        return []

    # ── File downloader ─────────────────────────────────────────────

    async def download_file(
        self,
        session: aiohttp.ClientSession,
        post: Dict,
    ) -> str:
        url = post.get("url")
        if not url:
            return "failed"
        if url in self.downloaded_urls:
            return "skipped"

        image_id = post.get("id")
        extension = Path(url).suffix.split("?")[0].lower()
        if extension not in CONFIG["EXTS"]:
            extension = ".jpg"

        filename = f"cat_{image_id}{extension}"
        final_path = CONFIG["DIRS"]["downloads"] / filename
        temp_path = CONFIG["DIRS"]["cache"] / filename

        if final_path.exists():
            self.downloaded_urls.add(url)
            self.db.add_pending(post, filename)
            return "skipped"

        if self.stop_event.is_set():
            return "skipped"

        for attempt in range(CONFIG["MAX_RETRIES"]):
            try:
                timeout = aiohttp.ClientTimeout(total=120, connect=30, sock_read=60)
                headers = self._headers()
                headers["Accept"] = "image/*,*/*;q=0.8"

                async with session.get(url, headers=headers, timeout=timeout) as r:
                    if r.status == 429:
                        await asyncio.sleep(min(2 ** attempt + random.random() * 3, 30))
                        continue
                    if r.status not in (200, 206):
                        return "failed"
                    async with aiofiles.open(temp_path, "wb") as f:
                        async for chunk in r.content.iter_chunked(CONFIG["CHUNK_SIZE"]):
                            if self.stop_event.is_set():
                                return "failed"
                            await f.write(chunk)

                if await asyncio.to_thread(is_valid_file, temp_path):
                    await asyncio.to_thread(temp_path.rename, final_path)
                    self.downloaded_urls.add(url)
                    self.db.add_pending(post, filename)
                    self.stats["bytes"] += final_path.stat().st_size
                    return "success"
                else:
                    if temp_path.exists(): temp_path.unlink()
                    return "failed"

            except (aiohttp.ClientError, asyncio.TimeoutError):
                await asyncio.sleep(min(2 ** attempt + random.random(), 10))
            except asyncio.CancelledError:
                if temp_path.exists():
                    try: temp_path.unlink()
                    except OSError: pass
                raise
            except Exception as e:
                logging.error(f"Download error {filename}: {e}")
                await asyncio.sleep(min(2 ** attempt + random.random(), 10))

        if temp_path.exists():
            try: temp_path.unlink()
            except OSError: pass
        return "failed"

    # ── Producer ────────────────────────────────────────────────────

    async def producer(self, session, queue):
        page = 0
        next_page_task: Optional[asyncio.Task] = None

        while not self.check_limits():
            if next_page_task is not None:
                try: posts = await next_page_task
                except Exception: posts = []
                next_page_task = None
            else:
                posts = await self.fetch_page(session, page)

            if not posts:
                if page == 0:
                    CONSOLE.print("[error]No se encontraron imágenes.[/error]")
                break

            next_page_task = asyncio.create_task(self.fetch_page(session, page + 1))

            for post in posts:
                url = post.get("url")
                if url and url not in self.downloaded_urls:
                    if self.check_limits(): break
                    while queue.full():
                        if self.check_limits(): break
                        await asyncio.sleep(0.1)
                    if self.check_limits(): break
                    await queue.put(post)

            page += 1

        if next_page_task and not next_page_task.done():
            next_page_task.cancel()

        for _ in range(CONFIG["DOWNLOAD_WORKERS"]):
            await queue.put(None)

    # ── Consumer ────────────────────────────────────────────────────

    async def consumer(self, session, queue, progress, task_id):
        progress_interval = 1.0 / CONFIG["PROGRESS_HZ"]
        try:
            while True:
                if self.check_limits(): break
                try:
                    post = await asyncio.wait_for(queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                if post is None: break

                result = await self.download_file(session, post)
                self.stats[result] += 1

                if result == "success":
                    progress.advance(task_id, 1)

                now = time.monotonic()
                if now - self._last_progress >= progress_interval:
                    self._last_progress = now
                    current_mb = self.stats["bytes"] / (1024 ** 2)
                    desc = (
                        f"[success]OK:{self.stats['success']}[/] "
                        f"[dim]Fail:{self.stats['failed']}[/] "
                        f"[info]{current_mb:.1f} MB[/]"
                    )
                    progress.update(task_id, description=desc)
        except asyncio.CancelledError:
            pass

    # ── DB flusher ──────────────────────────────────────────────────

    async def db_flusher(self):
        while not self.stop_event.is_set():
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=CONFIG["DB_FLUSH_INTERVAL"])
            except asyncio.TimeoutError:
                pass
            await asyncio.to_thread(self.db.flush)

    # ── Run ─────────────────────────────────────────────────────────

    async def run(self):
        CONSOLE.print(
            f"[info]Breed:[/] [tag]{self.breed_id or 'todas'}[/]  "
            f"[info]Workers:[/] [tag]{CONFIG['DOWNLOAD_WORKERS']}[/]  "
            f"[info]Limit:[/] [tag]{self.count_limit or 'infinito'}[/]"
        )
        CONSOLE.print(f"[info]Cached URLs:[/] [tag]{len(self.downloaded_urls)}[/]")
        CONSOLE.print(f"[info]API Key:[/] [tag]{'sí' if self.api_key else 'no (anónimo)'}[/]")

        loop = asyncio.get_running_loop()

        def _signal_handler():
            if not self.interrupted:
                self.interrupted = True
                self.stop_event.set()
                CONSOLE.print("\n[bold red]¡Deteniendo![/]")

        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _signal_handler)

        connector = aiohttp.TCPConnector(
            limit=CONFIG["CONNECTOR_LIMIT"],
            limit_per_host=CONFIG["CONNECTOR_PER_HOST"],
            ttl_dns_cache=CONFIG["DNS_TTL"],
            enable_cleanup_closed=True,
            force_close=False,
        )

        timeout = aiohttp.ClientTimeout(total=120, connect=30, sock_read=60)

        progress_columns = [
            SpinnerColumn(style="tag"),
            TextColumn("[bold #9c64fe]{task.description}"),
            BarColumn(bar_width=None, complete_style="#f3005f", finished_style="#97e023"),
            TaskProgressColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
        ]

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            with Progress(*progress_columns, console=CONSOLE) as progress:
                task_id = progress.add_task("Descargando gatitos...", total=self.count_limit or 1000)

                queue: asyncio.Queue = asyncio.Queue(maxsize=CONFIG["QUEUE_SIZE"])

                flusher = asyncio.create_task(self.db_flusher())
                producer_task = asyncio.create_task(self.producer(session, queue))
                consumer_tasks = [
                    asyncio.create_task(self.consumer(session, queue, progress, task_id))
                    for _ in range(CONFIG["DOWNLOAD_WORKERS"])
                ]

                while not self.check_limits():
                    if producer_task.done():
                        break
                    await asyncio.sleep(0.5)

                if self.check_limits():
                    self.stop_event.set()
                    producer_task.cancel()
                    for c_task in consumer_tasks:
                        c_task.cancel()
                    await asyncio.gather(producer_task, *consumer_tasks, return_exceptions=True)
                else:
                    await asyncio.gather(*consumer_tasks)

                flusher.cancel()
                try: await flusher
                except asyncio.CancelledError: pass

        self.db.close()

        total_mb = self.stats["bytes"] / (1024 ** 2)
        if not self.interrupted:
            CONSOLE.print("[success]Descarga completada.[/success]")
        CONSOLE.print(
            f"[info]Stats: "
            f"[success]{self.stats['success']} OK[/]  "
            f"[error]{self.stats['failed']} failed[/]  "
            f"[dim]{self.stats['skipped']} skipped[/]  "
            f"[tag]{total_mb:.1f} MB[/][/info]"
        )


# ─── CLI ─────────────────────────────────────────────────────────────

def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="The Cat API Async Downloader")
    parser.add_argument("-n", type=int, help="Límite de cantidad")
    parser.add_argument("-b", "--breed", type=str, help="Breed ID (ej: beng, pers, siba)")
    parser.add_argument(
        "-w", "--workers", type=int,
        default=CONFIG["DOWNLOAD_WORKERS"],
        help=f"Workers concurrentes (default {CONFIG['DOWNLOAD_WORKERS']})",
    )

    args = parser.parse_args()
    CONFIG["DOWNLOAD_WORKERS"] = args.workers

    downloader = AsyncDownloader(args.breed, args.n)
    asyncio.run(downloader.run())


if __name__ == "__main__":
    main()
