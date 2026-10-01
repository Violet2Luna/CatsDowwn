"""Async downloader engine: producer/consumer with concurrency and retries."""

import asyncio
import json
import logging
import random
import signal
import time
from pathlib import Path
from typing import Dict, List, Optional, Set

import aiohttp
import aiofiles

from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from .config import CONSOLE, CONFIG
from .db import DBHandler
from .utils import is_valid_file, load_api_key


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
                    CONSOLE.print("[error]No images found.[/error]")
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
            f"[info]Breed:[/] [tag]{self.breed_id or 'all'}[/]  "
            f"[info]Workers:[/] [tag]{CONFIG['DOWNLOAD_WORKERS']}[/]  "
            f"[info]Limit:[/] [tag]{self.count_limit or 'unlimited'}[/]"
        )
        CONSOLE.print(f"[info]Cached URLs:[/] [tag]{len(self.downloaded_urls)}[/]")
        CONSOLE.print(f"[info]API Key:[/] [tag]{'yes' if self.api_key else 'no (anonymous)'}[/]")

        loop = asyncio.get_running_loop()

        def _signal_handler():
            if not self.interrupted:
                self.interrupted = True
                self.stop_event.set()
                CONSOLE.print("\n[bold red]Stopping![/]")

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
                task_id = progress.add_task("Downloading cats...", total=self.count_limit or 1000)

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
            CONSOLE.print("[success]Download complete.[/success]")
        CONSOLE.print(
            f"[info]Stats: "
            f"[success]{self.stats['success']} OK[/]  "
            f"[error]{self.stats['failed']} failed[/]  "
            f"[dim]{self.stats['skipped']} skipped[/]  "
            f"[tag]{total_mb:.1f} MB[/][/info]"
        )
