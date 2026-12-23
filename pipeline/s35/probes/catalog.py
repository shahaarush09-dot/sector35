"""One test per source in the spec. Each asks for something real and reports counts and dates."""

import csv
import io
import json
import re
import zipfile
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from functools import cache
from pathlib import Path
from typing import Any

from s35.http import Expect, Fetched, SourceClient
from s35.probes.base import Finding, Probe
from s35.settings import Settings

CASES = json.loads(
    (Path(__file__).resolve().parents[3] / "config" / "probe_cases.json").read_text("utf-8")
)
MASSIVE = "https://api.massive.com"
ALPACA = "https://data.alpaca.markets/v2/stocks"


@cache
def _client(name: str, interval_s: float) -> SourceClient:
    return SourceClient(name, interval_s, timeout_s=25, max_attempts=2)


def last_weekday(today: date | None = None) -> date:
    day = (today or datetime.now(UTC).date()) - timedelta(days=1)
    while day.weekday() > 4:
        day -= timedelta(days=1)
    return day


def simple(
    source: str,
    url: str,
    expect: Expect,
    terms: str,
    read: Callable[[Fetched], tuple[int, str | None]],
    *,
    params: dict[str, Any] | None = None,
    key: tuple[str, str] | None = None,
    note: str = "",
    limited: bool = False,
    interval_s: float = 1.0,
) -> Probe:
    """A test that needs one GET. `key` is (query parameter, setting name)."""
    host = url.split("/")[2]

    def call(settings: Settings) -> Finding:
        query = dict(params or {})
        if key:
            query[key[0]] = settings.require(key[1]).get_secret_value()
        rows, as_of = read(_client(host, interval_s).get(url, query or None, expect=expect))
        return Finding(rows=rows, as_of=as_of, note=note, limited=limited)

    return Probe(source, host, terms, call, (key[1],) if key else ())


# --- Licensed prices. These report counts only. ---------------------------------------------


def massive_grouped(client: SourceClient, key: str, day: str, *, include_otc: bool) -> Finding:
    data = client.get(
        f"{MASSIVE}/v2/aggs/grouped/locale/us/market/stocks/{day}",
        {"adjusted": "false", "include_otc": str(include_otc).lower(), "apiKey": key},
        expect="json",
    ).json()
    rows = data.get("results") or []
    otc = sum(1 for row in rows if row.get("otc"))
    return Finding(rows=len(rows), as_of=day, note=f"{otc} of them over the counter")


def _massive_probes() -> list[Probe]:
    terms = "https://massive.com/legal/market-data-terms-of-service"
    client = SourceClient("massive", 12.5, timeout_s=25, max_attempts=1)
    day = last_weekday().isoformat()

    def key(settings: Settings) -> str:
        return settings.require("MASSIVE_API_KEY").get_secret_value()

    def dead(case: dict[str, str]) -> Callable[[Settings], Finding]:
        month = case["last_full_month"]

        def call(settings: Settings) -> Finding:
            data = client.get(
                f"{MASSIVE}/v2/aggs/ticker/{case['symbol']}/range/1/day/{month}-01/{month}-28",
                {"apiKey": key(settings)},
                expect="json",
            ).json()
            rows = len(data.get("results") or [])
            note = "history kept after delisting" if rows else "no history after delisting"
            return Finding(rows=rows, as_of=month, note=note, limited=not rows)

        return call

    probes = [
        Probe(
            f"Massive whole-market day{' with OTC' if otc else ''}",
            "massive",
            terms,
            lambda s, otc=otc: massive_grouped(client, key(s), day, include_otc=otc),
            ("MASSIVE_API_KEY",),
        )
        for otc in (False, True)
    ]
    # SGEN is older than the two years this plan covers, so it is tested on Alpaca only.
    probes += [
        Probe(f"Massive dead ticker {c['symbol']}", "massive", terms, dead(c), ("MASSIVE_API_KEY",))
        for c in CASES["dead"]
        if str(c["last_full_month"]) >= "2025"
    ]
    return probes


def _alpaca_probes() -> list[Probe]:
    terms = "https://alpaca.markets/disclosures"
    needs = ("ALPACA_KEY_ID", "ALPACA_SECRET_KEY")
    client = SourceClient("alpaca", 0.35, timeout_s=25, max_attempts=2)

    def get(settings: Settings, url: str, **params: Any) -> Any:
        headers = {
            "APCA-API-KEY-ID": settings.require("ALPACA_KEY_ID").get_secret_value(),
            "APCA-API-SECRET-KEY": settings.require("ALPACA_SECRET_KEY").get_secret_value(),
        }
        return client.get(url, params, headers, expect="json").json()

    def bars(settings: Settings, symbol: str, feed: str, start: str, end: str) -> list[Any]:
        data = get(
            settings,
            f"{ALPACA}/{symbol}/bars",
            feed=feed,
            timeframe="1Day",
            start=start,
            end=end,
            limit=10_000,
        )
        return data.get("bars") or []

    def snapshot(settings: Settings) -> Finding:
        symbol = CASES["etf"]["symbol"]
        data = get(settings, f"{ALPACA}/snapshots", symbols=symbol, feed="iex")
        trade = (data.get(symbol) or {}).get("latestTrade") or {}
        kind = settings.require("ALPACA_KEY_ID").get_secret_value()[:2]
        account = {"PK": "paper", "AK": "live"}.get(kind, "unknown")
        return Finding(rows=len(data), as_of=trade.get("t"), note=f"{account} account key")

    def capacity(settings: Settings) -> Finding:
        # A paper key and a live key use different hosts, so read symbols from the exchange file.
        listing = _client("www.nasdaqtrader.com", 1.0).get(
            "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt", expect="text"
        )
        symbols = [
            line.split("|")[0]
            for line in listing.text().splitlines()[1:]
            if re.fullmatch(r"[A-Z]{1,5}", line.split("|")[0])
        ]
        best = 0
        for size in (200, 500, 1000):
            data = get(
                settings, f"{ALPACA}/snapshots", symbols=",".join(symbols[:size]), feed="iex"
            )
            best = max(best, len(data))
        calls = -(-1500 // max(best, 1))
        return Finding(rows=best, note=f"1,500 names need {calls} calls a refresh, limit is 200")

    def sip_history(settings: Settings) -> Finding:
        rows = bars(
            settings, CASES["etf"]["symbol"], "sip", "2015-01-01", last_weekday().isoformat()
        )
        first = rows[0]["t"][:10] if rows else None
        return Finding(
            rows=len(rows),
            as_of=first,
            limited=not rows,
            note="first full-market day served. Check the terms cover this account type",
        )

    def otc(settings: Settings) -> Finding:
        symbol = CASES["otc_adr"]["symbol"]
        data = get(settings, f"{ALPACA}/snapshots", symbols=symbol, feed="iex")
        seen = bool(data.get(symbol))
        return Finding(
            rows=int(seen),
            limited=not seen,
            note="covers OTC" if seen else "no OTC, so Live Mode uses TradingView for those",
        )

    def dead(settings: Settings) -> Finding:
        counts = {
            c["symbol"]: len(
                bars(
                    settings,
                    c["symbol"],
                    "sip",
                    f"{c['last_full_month']}-01",
                    f"{c['last_full_month']}-28",
                )
            )
            for c in CASES["dead"]
        }
        text = ", ".join(f"{s}: {n} days" for s, n in counts.items())
        return Finding(rows=sum(counts.values()), note=text, limited=0 in counts.values())

    named = {
        "Alpaca live IEX quote": snapshot,
        "Alpaca symbols per call": capacity,
        "Alpaca full-market history": sip_history,
        "Alpaca OTC coverage": otc,
        "Alpaca dead tickers": dead,
    }
    return [Probe(name, "alpaca", terms, call, needs) for name, call in named.items()]


def _tiingo_probe() -> Probe:
    def call(settings: Settings) -> Finding:
        symbol = CASES["etf"]["symbol"]
        day = last_weekday()
        token = settings.require("TIINGO_API_KEY").get_secret_value()
        rows = (
            _client("api.tiingo.com", 1.0)
            .get(
                f"https://api.tiingo.com/tiingo/daily/{symbol}/prices",
                {"startDate": (day - timedelta(days=7)).isoformat(), "token": token},
                expect="json",
            )
            .json()
        )
        return Finding(rows=len(rows), as_of=rows[-1]["date"][:10] if rows else None)

    terms = "https://www.tiingo.com/about/terms"
    return Probe("Tiingo daily cross-check", "api.tiingo.com", terms, call, ("TIINGO_API_KEY",))


# --- SEC. Every request carries the contact email the SEC asks for. ---------------------------


def _sec_probes() -> list[Probe]:
    terms = "https://www.sec.gov/about/webmaster-frequently-asked-questions"
    client = SourceClient("sec", 0.2, timeout_s=25, max_attempts=2)

    def get(settings: Settings, url: str, expect: Expect) -> Fetched:
        contact = settings.require("SEC_CONTACT_EMAIL").get_secret_value()
        agent = {"User-Agent": f"Sector 35 Terminal {contact}"}
        return client.get(url, None, agent, expect=expect)

    def tickers(settings: Settings) -> Finding:
        data = get(
            settings, "https://www.sec.gov/files/company_tickers_exchange.json", "json"
        ).json()
        otc = sum(1 for row in data["data"] if row[3] == "OTC")
        return Finding(rows=len(data["data"]), note=f"{otc} listed as OTC")

    def submissions(settings: Settings) -> Finding:
        data = get(
            settings, f"https://data.sec.gov/submissions/CIK{CASES['sec_exit_cik']}.json", "json"
        ).json()
        recent = data["filings"]["recent"]
        exits = sorted({f for f in recent["form"] if f.startswith(("25", "15-"))})
        return Finding(
            rows=len(recent["form"]),
            as_of=recent["acceptanceDateTime"][0],
            note=f"Hologic exit forms found: {', '.join(exits) or 'none'}",
        )

    def facts(settings: Settings) -> Finding:
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{CASES['sec_facts_cik']}.json"
        data = get(settings, url, "json").json()
        return Finding(rows=len(data["facts"]["us-gaap"]), note="XBRL tags for one device company")

    def index(settings: Settings) -> Finding:
        day = last_weekday()
        quarter = (day.month - 1) // 3 + 1
        text = get(
            settings,
            f"https://www.sec.gov/Archives/edgar/daily-index/{day.year}/QTR{quarter}/"
            f"form.{day:%Y%m%d}.idx",
            "text",
        ).text()
        lines = text.splitlines()
        funds = sum(1 for line in lines if line.startswith("NPORT-P"))
        return Finding(
            rows=len(lines), as_of=str(day), note=f"{funds} N-PORT fund filings that day"
        )

    def news(settings: Settings) -> Finding:
        feed = get(settings, "https://www.sec.gov/news/pressreleases.rss", "xml")
        rows, as_of = _rss(feed)
        return Finding(rows=rows, as_of=as_of)

    named = {
        "SEC press releases": news,
        "SEC ticker list": tickers,
        "SEC filing history": submissions,
        "SEC XBRL financials": facts,
        "SEC daily index and N-PORT": index,
    }
    return [Probe(name, "sec", terms, call, ("SEC_CONTACT_EMAIL",)) for name, call in named.items()]


# --- Open sources --------------------------------------------------------------------------


def _lines(fetched: Fetched) -> int:
    return len(fetched.text().splitlines())


def _symbol_file(fetched: Fetched) -> tuple[int, str | None]:
    lines = fetched.text().splitlines()
    stamp = re.search(r"File Creation Time:\s*(\d{2})(\d{2})(\d{4})", lines[-1])
    as_of = f"{stamp[3]}-{stamp[1]}-{stamp[2]}" if stamp else None
    return len(lines) - 2, as_of


def _openfda(fetched: Fetched) -> tuple[int, str | None]:
    meta = fetched.json()["meta"]
    return meta["results"]["total"], meta["last_updated"]


def _rss(fetched: Fetched) -> tuple[int, str | None]:
    text = fetched.text()
    newest = re.search(r"<item>.*?<pubDate>(.*?)</pubDate>", text, re.DOTALL)
    return len(re.findall(r"<item[ >]", text)), _feed_date(newest[1]) if newest else None


def _feed_date(raw: str) -> str:
    """Feeds disagree on date format. Two styles are known, and anything else is shown as sent."""
    if us := re.search(r"(\d{2})/(\d{2})/(\d{4})", raw):
        return f"{us[3]}-{us[1]}-{us[2]}"
    try:
        return parsedate_to_datetime(raw).date().isoformat()
    except ValueError:
        return raw


def _treasury(fetched: Fetched) -> tuple[int, str | None]:
    rows = list(csv.DictReader(io.StringIO(fetched.text())))
    month, day, year = rows[0]["Date"].split("/")
    return len(rows), f"{year}-{month}-{day}"


def _bls(fetched: Fetched) -> tuple[int, str | None]:
    points = fetched.json()["Results"]["series"][0]["data"]
    return len(points), f"{points[0]['year']}-{points[0]['period']}"


def _zip_names(fetched: Fetched) -> tuple[int, str | None]:
    names = zipfile.ZipFile(io.BytesIO(fetched.body)).infolist()
    newest = max(names, key=lambda n: n.date_time)
    return len(names), "{:04}-{:02}-{:02}".format(*newest.date_time[:3])


def _orange_book(fetched: Fetched) -> tuple[int, str | None]:
    archive = zipfile.ZipFile(io.BytesIO(fetched.body))
    patents = next(n for n in archive.namelist() if n.lower().startswith("patent"))
    return archive.read(patents).count(b"\n"), _zip_names(fetched)[1]


def _negotiated(fetched: Fetched) -> tuple[int, str | None]:
    files = re.findall(r"maximum-fair-price-data-file-(\d{8})\.zip", fetched.text())
    newest = max(files) if files else None
    return len(files), f"{newest[:4]}-{newest[4:6]}-{newest[6:]}" if newest else None


def _open_probes() -> list[Probe]:
    day = last_weekday()
    fda = "https://open.fda.gov/terms/"
    fda_key = ("api_key", "OPENFDA_API_KEY")
    nasdaq_terms = "https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs"
    finra_terms = "https://www.finra.org/terms-of-use"
    nyfed = "https://www.newyorkfed.org/privacy/termsofuse"
    adverse = "report counts don't prove a drug caused harm"
    return [
        simple(
            "Nasdaq-listed symbols",
            "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
            "text",
            nasdaq_terms,
            _symbol_file,
        ),
        simple(
            "Other-listed symbols",
            "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
            "text",
            nasdaq_terms,
            _symbol_file,
        ),
        simple(
            "FINRA short interest, listed and OTC",
            "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest",
            "json",
            finra_terms,
            lambda f: (len(f.json()), None),
            params={"limit": 5},
            note="includes foreign OTC names, so it doubles as an OTC symbol source",
        ),
        simple(
            "FINRA daily short volume",
            f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{day:%Y%m%d}.txt",
            "text",
            finra_terms,
            lambda f: (_lines(f) - 2, str(day)),
            note="volume, not short interest",
        ),
        simple(
            "ClinicalTrials.gov",
            "https://clinicaltrials.gov/api/v2/studies",
            "json",
            "https://clinicaltrials.gov/about-site/terms-conditions",
            lambda f: (f.json()["totalCount"], None),
            params={
                "countTotal": "true",
                "pageSize": 1,
                "fields": "NCTId",
                "aggFilters": "phase:2 3,funderType:industry,status:rec act not enr",
            },
            note="active industry Phase 2 and 3 trials",
        ),
        simple(
            "openFDA approvals",
            "https://api.fda.gov/drug/drugsfda.json",
            "json",
            fda,
            _openfda,
            params={"limit": 1},
            key=fda_key,
        ),
        simple(
            "openFDA rejection letters",
            "https://api.fda.gov/transparency/crl.json",
            "json",
            fda,
            _openfda,
            params={"limit": 1},
            key=fda_key,
        ),
        simple(
            "openFDA recalls",
            "https://api.fda.gov/drug/enforcement.json",
            "json",
            fda,
            _openfda,
            params={"limit": 1},
            key=fda_key,
        ),
        simple(
            "openFDA device clearances",
            "https://api.fda.gov/device/510k.json",
            "json",
            fda,
            _openfda,
            params={"limit": 1},
            key=fda_key,
        ),
        simple(
            "openFDA adverse events",
            "https://api.fda.gov/drug/event.json",
            "json",
            fda,
            _openfda,
            params={"limit": 1},
            key=fda_key,
            note=adverse,
        ),
        simple(
            "FDA Orange Book",
            "https://www.fda.gov/media/76860/download",
            "zip",
            "https://www.fda.gov/about-fda/about-website/website-policies",
            _orange_book,
            note="patent rows",
        ),
        simple(
            "Federal Register",
            "https://www.federalregister.gov/api/v1/documents.json",
            "json",
            "https://www.federalregister.gov/reader-aids/developer-resources",
            lambda f: (f.json()["count"], f.json()["results"][0]["publication_date"]),
            params={
                "per_page": 1,
                "order": "newest",
                "conditions[agencies][]": "centers-for-medicare-medicaid-services",
            },
            note="CMS documents",
        ),
        simple(
            "CMS data catalog",
            "https://data.cms.gov/data.json",
            "json",
            "https://data.cms.gov/about",
            lambda f: (len(f.json()["dataset"]), None),
            note="dataset IDs are looked up here, since they change by year",
        ),
        simple(
            "CMS negotiated prices",
            "https://www.cms.gov/priorities/medicare-prescription-drug-affordability/overview/"
            "medicare-drug-price-negotiation-program/selected-drugs-negotiated-prices",
            "html",
            "https://www.cms.gov/about-cms/web-policies-important-links",
            _negotiated,
        ),
        simple(
            "Congress.gov",
            "https://api.congress.gov/v3/bill",
            "json",
            "https://github.com/LibraryOfCongress/api.congress.gov",
            lambda f: (f.json()["pagination"]["count"], f.json()["bills"][0]["updateDate"]),
            params={"limit": 1, "format": "json"},
            key=("api_key", "CONGRESS_API_KEY"),
        ),
        simple(
            "BLS medical care prices",
            "https://api.bls.gov/publicAPI/v2/timeseries/data/CUSR0000SAM",
            "json",
            "https://www.bls.gov/developers/termsOfService.htm",
            _bls,
            key=("registrationkey", "BLS_API_KEY"),
        ),
        simple(
            "Treasury real yields",
            "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            f"daily-treasury-rates.csv/{day.year}/all",
            "csv",
            "https://home.treasury.gov/subfooter/site-policies-and-notices",
            _treasury,
            params={
                "type": "daily_treasury_real_yield_curve",
                "field_tdr_date_value": day.year,
                "_format": "csv",
            },
        ),
        simple(
            "New York Fed policy rate",
            "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/1.json",
            "json",
            nyfed,
            lambda f: (len(f.json()["refRates"]), f.json()["refRates"][0]["effectiveDate"]),
        ),
        simple(
            "Federal Reserve H.15",
            "https://www.federalreserve.gov/feeds/h15.xml",
            "xml",
            "https://www.federalreserve.gov/disclaimer.htm",
            lambda f: (len(re.findall(r"<item[ >]", f.text())), None),
        ),
        simple(
            "CDC respiratory hospital data",
            "https://data.cdc.gov/resource/kvib-3txy.json",
            "json",
            "https://www.cdc.gov/other/agencymaterials.html",
            lambda f: (len(f.json()), f.json()[0]["date"][:10]),
            params={
                "$limit": 1,
                "$order": "date DESC",
                "$where": "date_type='Week Ending Date'",
            },
        ),
        simple(
            "Ken French factors",
            "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
            "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip",
            "zip",
            "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html",
            _zip_names,
        ),
        simple(
            "FDA press releases",
            "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/"
            "press-releases/rss.xml",
            "xml",
            "https://www.fda.gov/about-fda/about-website/website-policies",
            _rss,
        ),
        simple(
            "CMS newsroom",
            "https://www.cms.gov/newsroom/rss-feeds",
            "xml",
            "https://www.cms.gov/about-cms/web-policies-important-links",
            _rss,
        ),
        simple(
            "NIH news",
            "https://www.nih.gov/news-releases/feed.xml",
            "xml",
            "https://www.nih.gov/web-policies-notices",
            _rss,
        ),
        simple(
            "FDA Purple Book",
            "https://purplebooksearch.fda.gov/downloads",
            "html",
            "https://www.fda.gov/about-fda/about-website/website-policies",
            lambda f: (len(re.findall(r"\.(?:csv|xlsx)", f.text())), None),
            limited=True,
            note="no API. Monthly files come from a download page",
        ),
    ]


def all_probes() -> list[Probe]:
    return [*_massive_probes(), *_alpaca_probes(), _tiingo_probe(), *_sec_probes(), *_open_probes()]
