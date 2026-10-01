# Cats Downloader

> **AI-generated code notice**
> This project was created with the assistance of large language models
> (LLMs) and AI agents ("vibe coding"). It has not undergone a thorough
> human review and may contain bugs, security issues or bad practices.
> Review it before using it in production.

## Description

Async batch downloader for [The Cat API](https://thecatapi.com/). It fetches
cat images concurrently using a producer/consumer pattern with SQLite-backed
history tracking, resumable downloads, and a rich terminal progress UI.

This project was originally created in base to `dowwn.py` (a Rule34 async
downloader), adapted for The Cat API with a simplified feature set.

## Requirements

- Python >= 3.11
- Dependencies: `aiohttp`, `aiofiles`, `rich` (see `catsdl.py` uv script header)

## Usage

```bash
# With uv (recommended)
uv run catsdl.py                      # infinite download
uv run catsdl.py -n 200               # download 200 cats
uv run catsdl.py -b beng              # specific breed (breed_id)
uv run catsdl.py -w 40 -n 500         # 40 workers, 500 images

# Or with pip
pip install aiohttp aiofiles rich
python catsdl.py -n 100
```

## Configuration

Copy `.env.example` to `.env` and fill in your API key:

```bash
cp .env.example .env
# Edit .env and add your The Cat API key
```

Get a free API key at <https://thecatapi.com/>. Never commit `.env`.

## Layout

```
catsdl.py          # entry point
src/
  config.py        # CONFIG, theme, console
  db.py            # SQLite history handler
  utils.py         # logging, credentials, file validation
  downloader.py    # async producer/consumer engine
  cli.py           # argument parsing and main()
Downloads/         # downloaded images (gitignored)
.cache/            # temp files during download (gitignored)
```

## Limitations and responsible use

This tool downloads publicly available cat images from The Cat API. It is
intended for personal/educational use only. Respect the API's rate limits
and terms of service. Do not use it to scrape or redistribute content you
do not have rights to. The tool includes retry logic with exponential
backoff to be a well-behaved API consumer.

## Status

Personal / experimental project. No warranties. No support.
