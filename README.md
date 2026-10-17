English | [Español](README-es.md)

## AI Notice
This project was "vibe coded" with the help of generative AI tools (large language models / AI coding agents). The code may contain bugs, inefficiencies, or security issues. It has not been professionally audited. Review the code before running it and use it at your own risk.

## Disclaimer
This tool is provided for personal, educational, and research purposes only. The author does not condone or encourage copyright infringement, violating the Terms of Service of any website or platform, unauthorized access to systems or data, or any illegal activity. You are solely responsible for how you use this software and for complying with all applicable laws and the terms of any service you interact with. Only use it on content, accounts, and systems you own or have explicit permission to use. The software is provided "as is", without warranty of any kind, and the author accepts no liability for misuse or damages.

Respect robots.txt, rate limits, and the target site's terms; do not collect personal data without a legal basis.

# Cats Downloader

Async batch downloader for [The Cat API](https://thecatapi.com/). It fetches
cat images concurrently using a producer/consumer pattern with SQLite-backed
history tracking, resumable downloads, and a rich terminal progress UI.

Use it to keep a local reference collection of cat pictures, to back up images
you have already downloaded, or for study and testing of async HTTP clients.

This project was originally created in base to `dowwn.py` (a Rule34 async
downloader), adapted for The Cat API with a simplified feature set.

## Requirements

- Python >= 3.11
- Dependencies: `aiohttp`, `aiofiles`, `rich` (see the uv script header in
  `catsdl.py`)

## Installation

```bash
# Recommended — uv reads the inline script metadata in catsdl.py
uv run catsdl.py --help

# Or a plain virtual environment
python -m venv .venv
source .venv/bin/activate
pip install aiohttp aiofiles rich
python catsdl.py --help
```

## Usage

```bash
uv run catsdl.py                      # infinite download
uv run catsdl.py -n 200               # download 200 cats
uv run catsdl.py -b beng              # specific breed (breed_id)
uv run catsdl.py -w 40 -n 500         # 40 workers, 500 images

# Or with pip
pip install aiohttp aiofiles rich
python catsdl.py -n 100
```

| Option | Meaning |
| --- | --- |
| `-n N` | stop after N successful downloads (default: unlimited) |
| `-b, --breed ID` | filter by breed id, e.g. `beng`, `pers`, `siba` |
| `-w, --workers N` | concurrent download workers (default 40) |
| `-h, --help` | show the help message |

`Ctrl+C` (`SIGINT`) / `SIGTERM` stop the run cleanly: transfers already in flight
are cancelled, finished files stay in `Downloads/`, and the history is flushed
to `Downloads/history.db`.

## Configuration

Copy `.env.example` to `.env` and fill in your API key:

```bash
cp .env.example .env
# Edit .env and add your The Cat API key
```

| Variable | Purpose |
| --- | --- |
| `x-api-key` | Your The Cat API key. Optional — without it the tool runs anonymously, with the lower anonymous rate limit. |

Get a free API key at <https://thecatapi.com/>. Never commit `.env`.

Other knobs live in `src/config.py` (`CONFIG`): worker count, retry count,
timeouts, chunk size, queue size, and the `Downloads/` / `.cache/` paths.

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

Files are saved as `cat_<id>.<ext>` with `.jpg`, `.jpeg`, `.png` and `.gif` as
the accepted extensions; anything else is stored as `.jpg`. A download that
does not look like an image (HTML error page, empty file) is discarded instead
of being kept.

## Status

Personal / experimental project. No warranties. No support.