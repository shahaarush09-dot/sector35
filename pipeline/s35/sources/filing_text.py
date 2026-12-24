"""Reads single SEC filings as plain text, once each."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from s35.http import SourceClient, SourceFailed
from s35.sources.business import to_text


def reader(client: SourceClient, store: Path) -> Callable[[str], str | None]:
    """Returns a function from a filing's address to its text. None means it couldn't be read."""
    store.mkdir(parents=True, exist_ok=True)

    def read(url: str) -> str | None:
        target = store / f"{hashlib.sha256(url.encode()).hexdigest()[:24]}.json"
        if target.exists():
            return str(json.loads(target.read_text("utf-8"))["text"])
        try:
            text = to_text(client.get(url, expect="html").text())
        except SourceFailed as err:
            print(f"Couldn't read a filing: {err}")
            return None
        part = target.with_suffix(".part")
        part.write_text(json.dumps({"url": url, "text": text}), "utf-8")
        part.replace(target)
        return text

    return read
