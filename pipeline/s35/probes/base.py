"""Runs source tests: different hosts at once, one host one call at a time, never hanging."""

import time
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from threading import Thread
from typing import Literal

from pydantic import BaseModel

from s35.http import SourceFailed
from s35.settings import Settings

Verdict = Literal["working", "limited", "rejected", "untested"]


class Finding(BaseModel):
    """What one successful call showed. Counts and dates only, never a price."""

    rows: int
    as_of: str | None = None
    note: str = ""
    limited: bool = False


class ProbeResult(BaseModel):
    source: str
    verdict: Verdict
    as_of: str | None = None
    rows: int | None = None
    latency_ms: int | None = None
    terms_url: str
    tested_on: date
    note: str = ""


@dataclass(frozen=True)
class Probe:
    source: str
    host: str
    terms_url: str
    call: Callable[[Settings], Finding]
    needs: tuple[str, ...] = field(default=())


def _run_one(probe: Probe, settings: Settings) -> ProbeResult:
    base = {
        "source": probe.source,
        "terms_url": probe.terms_url,
        "tested_on": datetime.now(UTC).date(),
    }
    missing = [name for name in probe.needs if not settings.has(name)]
    if missing:
        return ProbeResult(**base, verdict="untested", note=f"needs {', '.join(missing)}")
    started = time.monotonic()
    try:
        found = probe.call(settings)
    except SourceFailed as err:
        return ProbeResult(**base, verdict="rejected", note=str(err))
    except Exception as err:
        # An unexpected error's text could hold a key. Report only what kind it was.
        return ProbeResult(**base, verdict="rejected", note=f"unexpected {type(err).__name__}")
    return ProbeResult(
        **base,
        verdict="limited" if found.limited else "working",
        as_of=found.as_of,
        rows=found.rows,
        latency_ms=round((time.monotonic() - started) * 1000),
        note=found.note,
    )


def run_all(
    probes: Iterable[Probe], settings: Settings, deadline_s: float = 60
) -> list[ProbeResult]:
    probes = list(probes)
    done: dict[str, ProbeResult] = {}
    by_host: dict[str, list[Probe]] = defaultdict(list)
    for probe in probes:
        by_host[probe.host].append(probe)

    def work(queue: list[Probe]) -> None:
        for probe in queue:
            done[probe.source] = _run_one(probe, settings)

    threads = [Thread(target=work, args=(queue,), daemon=True) for queue in by_host.values()]
    for thread in threads:
        thread.start()
    stop_at = time.monotonic() + deadline_s
    for thread in threads:
        thread.join(max(0.0, stop_at - time.monotonic()))

    finished = dict(done)
    return [
        finished.get(p.source)
        or ProbeResult(
            source=p.source,
            verdict="untested",
            terms_url=p.terms_url,
            tested_on=datetime.now(UTC).date(),
            note=f"no answer within {deadline_s:g} seconds",
        )
        for p in probes
    ]
