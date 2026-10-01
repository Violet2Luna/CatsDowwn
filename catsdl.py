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
The Cat API Async Downloader — entry point.

Usage:
    uv run catsdl.py                      # infinite download
    uv run catsdl.py -n 200               # 200 cats
    uv run catsdl.py -b beng              # specific breed (breed_id)
    uv run catsdl.py -w 40 -n 500         # 40 workers, 500 images

.env:
    x-api-key=your_api_key_here
"""

from src.cli import main

if __name__ == "__main__":
    main()
