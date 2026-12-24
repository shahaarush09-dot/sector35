"""Large public files, streamed to disk. Either the whole file arrives or none of it does."""

import struct
import time
import zlib
from collections.abc import Callable, Mapping
from collections.abc import Set as AbstractSet
from copy import copy
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO, Self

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


class BulkZip:
    """Reads a few files out of an archive holding a million.

    Python's own reader builds an object for every entry, about 800 MB for the SEC's files. This
    keeps only the entries asked for, and can be handed to other processes.
    """

    def __init__(self, path: Path, wanted: AbstractSet[str] | Callable[[str], bool]) -> None:
        self.path = path
        self._keep = wanted if callable(wanted) else wanted.__contains__
        self._entries = dict(self._index())
        del self._keep
        self._file: BinaryIO | None = None

    def _index(self) -> list[tuple[str, tuple[int, int, int, int]]]:
        with self.path.open("rb") as file:
            size = file.seek(0, 2)
            file.seek(max(0, size - 66_000))
            tail = file.read()
            at = tail.rfind(b"PK\x05\x06")
            if at < 0:
                raise ValueError(f"{self.path.name} is not a complete zip file")
            length, start = struct.unpack_from("<II", tail, at + 12)
            big = tail.rfind(b"PK\x06\x06", 0, at)  # The larger format, past 65,535 files
            if big >= 0:
                length, start = struct.unpack_from("<QQ", tail, big + 40)
            file.seek(start)
            index = file.read(length)
        out = []
        at = 0
        while at < len(index):
            mark, method, crc, packed, name_size, extra, note, offset = struct.unpack_from(
                "<4s6xH4xII4xHHH8xI", index, at
            )
            if mark != b"PK\x01\x02" or offset == 0xFFFFFFFF:
                raise ValueError(f"{self.path.name} has an index this can't read")
            name = index[at + 46 : at + 46 + name_size].decode()
            if self._keep(name):
                out.append((name, (offset, packed, method, crc)))
            at += 46 + name_size + extra + note
        return out

    def only(self, names: AbstractSet[str]) -> Self:
        """A smaller copy, quick to hand to another process."""
        out = copy(self)
        out._entries = {name: self._entries[name] for name in names & self._entries.keys()}
        return out

    def __enter__(self) -> Self:
        self._file = self.path.open("rb")
        return self

    def __exit__(self, *_: object) -> None:
        if self._file:
            self._file.close()
        self._file = None

    def __contains__(self, name: str) -> bool:
        return name in self._entries

    def read(self, name: str) -> bytes:
        offset, packed, method, crc = self._entries[name]
        if self._file is None:
            raise ValueError("open the archive with `with` first")
        self._file.seek(offset)
        name_size, extra = struct.unpack("<26xHH", self._file.read(30))
        self._file.seek(name_size + extra, 1)
        data = self._file.read(packed)
        try:
            body = zlib.decompress(data, -15) if method == 8 else data
        except zlib.error:
            body = b""
        if zlib.crc32(body) != crc:
            raise ValueError(f"{name} in {self.path.name} is damaged")
        return body
