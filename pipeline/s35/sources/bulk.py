"""Large public files, streamed to disk. Either the whole file arrives or none of it does."""

import time
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path

import httpx

from s35.http import USER_AGENT, BlockedBySource, SourceFailed


def download(
    source: str,
    url: str,
    target: Path,
    *,
    headers: Mapping[str, str] | None = None,
    keep_for: timedelta = timedelta(0),
    transport: httpx.BaseTransport | None = None,
) -> Path:
    """`keep_for` reuses a recent copy, so reruns don't ask the source for it again."""
    if target.exists() and time.time() - target.stat().st_mtime < keep_for.total_seconds():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    heads = {"User-Agent": USER_AGENT, "Accept-Encoding": "identity", **(headers or {})}
    try:
        with (
            httpx.Client(
                headers=heads, timeout=60, follow_redirects=True, transport=transport
            ) as web,
            web.stream("GET", url) as answer,
        ):
            if answer.status_code in (401, 403):
                raise BlockedBySource(f"{source} refused with {answer.status_code}: {url}")
            if not answer.is_success:
                raise SourceFailed(f"{source} answered {answer.status_code}: {url}")
            with part.open("wb") as file:
                for block in answer.iter_bytes(1 << 20):
                    file.write(block)
            want = answer.headers.get("content-length")
    except httpx.HTTPError as err:
        raise SourceFailed(f"{source} failed ({type(err).__name__}): {url}") from None
    if want and part.stat().st_size != int(want):
        raise SourceFailed(f"{source} sent {part.stat().st_size} of {want} bytes: {url}")
    part.replace(target)
    return target
