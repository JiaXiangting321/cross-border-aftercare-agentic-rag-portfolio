"""Shared bounded acquisition and evidence helpers."""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen


def sha256(path):
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    path = Path(path)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch(url, path, limit, accepts):
    """Drain at most limit bytes, then atomically publish complete downloads."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    request = Request(url, headers={"User-Agent": "PortfolioRealDataLab/1.0 (non-commercial evaluation)"})
    tmp = None
    try:
        with urlopen(request, timeout=30) as response:
            mime = response.headers.get_content_type()
            if mime not in accepts:
                raise ValueError(f"unexpected media type {mime} for {url}")
            size = response.headers.get("Content-Length")
            if size and int(size) > limit:
                raise ValueError(f"download exceeds declared limit: {url}")
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
                tmp = Path(output.name)
                bytes_written = 0
                while block := response.read(256 * 1024):
                    bytes_written += len(block)
                    if bytes_written > limit:
                        raise ValueError(f"download exceeds stream limit: {url}")
                    output.write(block)
                if size and bytes_written != int(size):
                    raise ValueError(f"incomplete transfer: {url}")
            etag = response.headers.get("ETag")
        os.replace(tmp, path)
        return {"url": url, "acquired_at": timestamp(), "sha256": sha256(path),
                "bytes": bytes_written, "etag": etag, "media_type": mime}
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
