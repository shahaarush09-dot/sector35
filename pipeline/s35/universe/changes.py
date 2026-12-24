"""Listings, mergers, bankruptcies, name changes and exits, worked out from SEC filings alone."""

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from s35.universe.deals import deal_terms
from s35.universe.names import plain_name

ARCHIVE = "https://www.sec.gov/Archives/edgar/data"
EDGAR = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}"
DELIST = ("25", "25-NSE")
DEREGISTER = ("15-12B", "15-12G", "15F-12B", "15F-12G")
# A tender offer (SC TO-T) is left out: the SEC lists it under the buyer too.
MERGER_PAPERS = ("PREM14A", "DEFM14A", "SC 14D9")
EARLY_NOTICE = ("DEFA14A", "SC14D9C")
REPORTS = ("10-K", "10-Q", "20-F", "40-F", "6-K")
NEAR = timedelta(days=10)
# A Form 15 normally follows a Form 25 within weeks. Later than this, it belongs to something else.
SOON = timedelta(days=60)
# An agreement with no merger filing after this long wasn't a sale of the company.
LAPSES = timedelta(days=120)
# Nearly every deal closes or ends within this. An older one is no longer news.
LONGEST_DEAL = timedelta(days=548)
SEPARATION_WINDOW = timedelta(days=200)
TROUBLE_WINDOW = timedelta(days=730)
Kind = Literal[
    "listed",
    "deal announced",
    "deal ended",
    "separated from its parent",
    "bankruptcy",
    "left its exchange",
    "left the market",
    "changed name",
]


@dataclass(frozen=True)
class Filing:
    form: str
    filed: date
    accepted: datetime
    items: frozenset[str]
    url: str


@dataclass(frozen=True)
class CorporateEvent:
    cik: int
    kind: Kind
    announced_at: datetime
    effective_on: date
    detail: str
    source_url: str
    until: datetime | None = None  # When a pending deal lapses, if nothing more is filed
    confirmed: bool | None = None  # Whether the filing says this company is the one being bought


def read_filings(body: Mapping[str, Any]) -> list[Filing]:
    """Oldest first, from one company's file at the SEC."""
    recent = body["filings"]["recent"]
    out = []
    for n, form in enumerate(recent["form"]):
        folder = recent["accessionNumber"][n].replace("-", "")
        out.append(
            Filing(
                form,
                date.fromisoformat(recent["filingDate"][n]),
                datetime.fromisoformat(recent["acceptanceDateTime"][n]),
                frozenset(x for x in recent["items"][n].split(",") if x),
                f"{ARCHIVE}/{int(body['cik'])}/{folder}/{recent['primaryDocument'][n]}",
            )
        )
    return sorted(out, key=lambda f: (f.accepted, f.url))


def _near(
    filings: Iterable[Filing], day: date, before: timedelta, after: timedelta
) -> list[Filing]:
    return [f for f in filings if day - before <= f.filed <= day + after]


def _deals(filings: list[Filing]) -> list[tuple[Filing, bool, bool]]:
    """Each first sign that the company is being bought, whether merger papers followed, and whether
    it answered a tender offer, which only the company being bought does."""
    out: list[tuple[Filing, bool, bool]] = []
    for f in filings:
        if out and (out[-1][1] or f.accepted <= out[-1][0].accepted + LAPSES):
            continue  # Part of a deal already known
        # An agreement on the same day as a letter to shareholders about a vote or a tender
        notice = "1.01" in f.items and any(
            n.form in EARLY_NOTICE for n in _near(filings, f.filed, timedelta(1), timedelta(1))
        )
        if notice or f.form in MERGER_PAPERS:
            later = _near(filings, f.filed, timedelta(0), LAPSES)
            papers = {p.form for p in later}
            out.append((f, bool(papers & set(MERGER_PAPERS)), "SC 14D9" in papers))
    return out


def changes(
    cik: int, filings: list[Filing], former_names: Iterable[Mapping[str, str]], name: str
) -> list[CorporateEvent]:
    out: list[CorporateEvent] = []

    def add(kind: Kind, f: Filing, detail: str = "", until: datetime | None = None) -> None:
        out.append(CorporateEvent(cik, kind, f.accepted, f.filed, detail, f.url, until))

    listed = next((f for f in filings if f.form == "8-A12B"), None)
    if listed:
        add("listed", listed)
    for f in filings:
        if "1.03" in f.items:
            add("bankruptcy", f)

    exits = _exits(filings)
    for kind, f, detail in exits:
        add(kind, f, detail)
    left = [f.filed for kind, f, _ in exits if kind == "left the market"]

    for first, followed, answered in _deals(filings):
        add("deal announced", first, until=first.accepted + (LONGEST_DEAL if followed else LAPSES))
        if answered:
            out[-1] = replace(out[-1], confirmed=True)
        for f in filings:
            closing = "2.01" in f.items or any(abs(day - f.filed) <= NEAR for day in left)
            during = first.accepted < f.accepted <= first.accepted + LONGEST_DEAL
            if during and "1.02" in f.items and not closing:
                add("deal ended", f)

    for f in filings:
        if "5.01" in f.items and not any(abs(day - f.filed) <= NEAR for day in left):
            earlier = _near(filings, f.filed, SEPARATION_WINDOW, timedelta(0))
            papers = {e.form for e in earlier}
            # An S-4 with a purchase closing the same day is a merger, not a separation
            if "10-12B" in papers or ("S-4" in papers and "2.01" not in f.items):
                add("separated from its parent", f)

    past = sorted(former_names, key=lambda n: n["to"])
    after = [n["name"] for n in past[1:]] + [name]
    for old, new in zip(past, after, strict=False):
        if plain_name(old["name"]) != plain_name(new):
            when = datetime.fromisoformat(old["to"]).replace(tzinfo=UTC)
            url = EDGAR.format(cik=cik)
            detail = f"was {old['name']}"
            out.append(CorporateEvent(cik, "changed name", when, when.date(), detail, url))
    return sorted(out, key=lambda e: (e.announced_at, e.kind))


def _exits(filings: list[Filing]) -> list[tuple[Kind, Filing, str]]:
    """A Form 25 can be for one bond. The company left only if something else says so too."""
    out: list[tuple[Kind, Filing, str]] = []
    for f in filings:
        # A stock already over the counter has no exchange left to leave, so a Form 15 ends it.
        # One that follows a recent Form 25 belongs to that Form 25.
        paired = any(e.form in DELIST for e in _near(filings, f.filed, SOON, timedelta(0)))
        if f.form not in DELIST and (paired or f.form not in DEREGISTER):
            continue
        if any(n.form in REPORTS and n.filed > f.filed + SOON for n in filings):
            continue  # Still reporting, so this was one bond, right or warrant
        close = _near(filings, f.filed, NEAR, NEAR)
        both = {"2.01", "5.01"}
        sold = any(c.items >= both or ("3.01" in c.items and c.items & both) for c in close)
        ended = any(e.form in DEREGISTER for e in _near(filings, f.filed, timedelta(0), SOON))
        warned = any("3.01" in w.items for w in _near(filings, f.filed, SOON * 3, NEAR))
        trouble = _near(filings, f.filed, TROUBLE_WINDOW, timedelta(0))
        if sold or (ended and f.form in DELIST):
            broke = any("1.03" in t.items for t in trouble)
            detail = "acquired" if sold else "bankruptcy" if broke else "delisted"
            out.append(("left the market", f, detail))
        elif warned and f.form in DELIST:
            out.append(("left its exchange", f, "may still trade over the counter"))
    return out


def exit_of(events: Iterable[CorporateEvent]) -> CorporateEvent | None:
    """The last exit, unless the company listed again afterwards."""
    out = None
    for event in events:
        if event.kind == "left the market":
            out = event
        elif event.kind == "listed" and out and event.effective_on > out.effective_on:
            out = None
    return out


def open_deal(events: Iterable[CorporateEvent], when: datetime) -> CorporateEvent | None:
    """The deal a reader at that moment knew was buying the company, if there was one."""
    pending = None
    for event in events:
        if event.announced_at > when:
            continue
        if event.kind == "deal announced":
            open_still = event.until is None or when <= event.until
            pending = event if open_still and event.confirmed is not False else None
        elif event.kind in ("deal ended", "left the market"):
            pending = None
    return pending


def deal_pending(events: Iterable[CorporateEvent], when: datetime) -> bool:
    return open_deal(events, when) is not None


# What a filing says when the company writing it is the one being bought. "The Company" is always
# the writer, so a buyer's filing names the other company instead.
OWN_SHARES = re.compile(
    r"\beach (?:\w+,? ){0,5}?(?:"
    r"(?:share|shares) of (?:the )?company(?:[\u2019']s)? (?:class a )?(?:common|ordinary)"
    r"|share of (?:the )?(?:common stock|class a common stock|stock)"
    r"(?:, par value [^,]{0,30} per share,)? of the company"
    r"|company(?:[\u2019']s)? (?:common|ordinary) shares?\b)"
    r"|\ball ordinary shares[^;]{0,80}company ordinary shares",
    re.I,
)
PAID_OUT = re.compile(
    r"(?:convert|cancel|transfer|exchange)\w*\b[^;]{0,200}?(?:right to receive|\$\s?\d)", re.I
)
# Every small company warns that it could be delisted, so only a plain statement counts.
GOING_AWAY = re.compile(
    r"will (?:also )?(?:be|cease to be)[^.;]{0,40}?(?:delisted from|listed on|traded on|quoted on)"
    r"[^.;]{0,120}?(?:deregister|withdrawn from)",
    re.I,
)
DEAL = r"(?:merger|transaction|business combination|arrangement) agreement"
ENDED = re.compile(
    rf"terminat\w+[^.]{{0,80}}{DEAL}|{DEAL}[^.]{{0,80}}(?:was|were|been) (?:\w+ )?terminated", re.I
)


def being_bought(text: str) -> bool:
    """Whether the company that wrote this filing is the one being bought."""
    text = " ".join(text.split())
    if GOING_AWAY.search(text):
        return True
    return any(PAID_OUT.search(text, m.end(), m.end() + 700) for m in OWN_SHARES.finditer(text))


def confirm(
    events: list[CorporateEvent], when: datetime, read: Callable[[str], str | None]
) -> list[CorporateEvent]:
    """Reads the filings behind any deal that may still be open. Older ones are left as they are."""
    out = []
    open_since: datetime | None = None
    for event in events:
        if event.kind == "deal announced" and (event.until is None or when <= event.until):
            open_since = event.announced_at
            text = read(event.source_url)
            if text is not None:
                sure = event.confirmed or being_bought(text)
                price = deal_terms(text) if sure else None
                event = replace(event, confirmed=sure, detail=price or event.detail)
        elif event.kind == "deal ended" and open_since:
            text = read(event.source_url)
            if text is not None and not ENDED.search(" ".join(text.split())):
                continue  # Some other agreement ended, such as a loan
        out.append(event)
    return out
