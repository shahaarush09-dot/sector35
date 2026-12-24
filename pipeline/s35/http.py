"""One polite way to fetch from any source: throttled, retried, checked and key-safe."""

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from threading import Lock
from typing import Any, Literal

import httpx

USER_AGENT = "sector35-terminal/0.1 (research)"
CREDENTIAL_PARAMS = {"api_key", "apikey", "registrationkey", "token", "key"}
MAX_WAIT_S = 60

Expect = Literal["json", "csv", "zip", "text", "xml", "html"]


class SourceFailed(Exception):
    """The source could not be used this time. Safe to log: never holds a key."""


class NotThere(SourceFailed):
    """The source has no file at that address."""


class BlockedBySource(SourceFailed):
    """The source refused us. Never retried and never worked around."""


class BadPayload(SourceFailed):
    """The source answered 200 with something that is not the data."""


@dataclass(frozen=True)
class Fetched:
    body: bytes
    status: int
    fetched_at: datetime
    source_url: str

    def json(self) -> Any:
        return json.loads(self.body)

    def text(self) -> str:
        return self.body.decode("utf-8-sig", errors="replace")


def public_url(url: str, params: Mapping[str, Any] | None) -> str:
    """The address with every credential removed, so it can be stored, logged and shown."""
    full = httpx.URL(url)
    if params:
        full = full.copy_merge_params(dict(params))
    for name in list(full.params.keys()):
        if name.lower() in CREDENTIAL_PARAMS:
            full = full.copy_remove_param(name)
    return str(full)


def _check(body: bytes, expect: Expect, where: str) -> None:
    head = body[:200].lstrip(b"\xef\xbb\xbf \r\n\t").lower()
    if not head:
        raise BadPayload(f"empty answer from {where}")
    is_page = head.startswith((b"<!doctype html", b"<html"))
    if expect == "html":
        # SEC filings put an XML line and comments before the page itself.
        if not is_page and not (head.startswith(b"<") and b"<html" in body[:5000].lower()):
            raise BadPayload(f"not a web page from {where}")
        return
    if is_page:
        raise BadPayload(f"got a web page instead of {expect} from {where}")
    if expect == "zip" and not body.startswith(b"PK"):
        raise BadPayload(f"not a zip file from {where}")
    if expect == "xml" and not head.startswith(b"<"):
        raise BadPayload(f"not XML from {where}")
    if expect == "json":
        try:
            json.loads(body)
        except ValueError:
            raise BadPayload(f"not JSON from {where}") from None


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after", "").strip()
    if raw.isdigit():
        return float(raw)
    try:
        return max(0.0, (parsedate_to_datetime(raw) - datetime.now(UTC)).total_seconds())
    except ValueError, TypeError:
        return None


class SourceClient:
    def __init__(
        self,
        source: str,
        min_interval_s: float,
        timeout_s: float = 30,
        max_attempts: int = 4,
        *,
        headers: Mapping[str, str] | None = None,
        transport: httpx.BaseTransport | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.source = source
        self._min_interval_s = min_interval_s
        self._max_attempts = max_attempts
        self._monotonic = monotonic
        self._sleep = sleep
        self._last_sent: float | None = None
        self._lock = Lock()
        self._http = httpx.Client(
            timeout=timeout_s,
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": USER_AGENT, **(headers or {})},
        )

    def close(self) -> None:
        self._http.close()

    def _wait_turn(self) -> None:
        with self._lock:
            if self._last_sent is not None:
                wait = self._last_sent + self._min_interval_s - self._monotonic()
                if wait > 0:
                    self._sleep(wait)
            self._last_sent = self._monotonic()

    def get(
        self,
        url: str,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        *,
        expect: Expect,
    ) -> Fetched:
        where = public_url(url, params)
        if expect == "json":
            headers = {"Accept": "application/json", **(headers or {})}
        reason = ""
        for attempt in range(1, self._max_attempts + 1):
            self._wait_turn()
            wait = float(2 ** (attempt - 1))
            try:
                response = self._http.get(url, params=params, headers=headers)
            except httpx.HTTPError as err:
                # The original text can contain the full URL, key included. Keep the type only.
                reason = type(err).__name__
            else:
                status = response.status_code
                if status in (401, 403):
                    raise BlockedBySource(f"{self.source} refused with {status}: {where}")
                if response.is_success:
                    _check(response.content, expect, where)
                    return Fetched(response.content, status, datetime.now(UTC), where)
                if status == 404:
                    raise NotThere(f"{self.source} answered {status}: {where}")
                if status != 429 and status < 500:
                    raise SourceFailed(f"{self.source} answered {status}: {where}")
                reason = f"status {status}"
                asked = _retry_after(response)
                if asked is not None:
                    if asked > MAX_WAIT_S:
                        raise SourceFailed(f"{self.source} asked us to wait {asked:.0f}s: {where}")
                    wait = asked
            if attempt < self._max_attempts:
                self._sleep(wait)
        raise SourceFailed(
            f"{self.source} failed {self._max_attempts} times ({reason}): {where}"
        ) from None
