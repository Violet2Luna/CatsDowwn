"""Command-line interface for the Cat API downloader."""

import argparse
import asyncio

from .config import CONFIG
from .downloader import AsyncDownloader
from .utils import setup_logging


def main():
    setup_logging()

    parser = argparse.ArgumentParser(description="The Cat API Async Downloader")
    parser.add_argument("-n", type=int, help="Limit number of downloads")
    parser.add_argument("-b", "--breed", type=str, help="Breed ID (e.g. beng, pers, siba)")
    parser.add_argument(
        "-w", "--workers", type=int,
        default=CONFIG["DOWNLOAD_WORKERS"],
        help=f"Concurrent workers (default {CONFIG['DOWNLOAD_WORKERS']})",
    )

    args = parser.parse_args()
    CONFIG["DOWNLOAD_WORKERS"] = args.workers

    downloader = AsyncDownloader(args.breed, args.n)
    asyncio.run(downloader.run())
