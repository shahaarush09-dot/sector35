"""Any provider can be pulled from the public site with one switch."""

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from s35 import nightly_public
from s35.http import SourceFailed
from s35.nightly_public import SECRET_NAMES, PublicSource, already_done, republish, run_public
from s35.provenance import Provenance
from s35.publish import providers, schemas
from s35.publish.check import check_public
from s35.publish.providers import NEEDS, load_switches, releases, switched_off, without

ROOT = Path(__file__).resolve().parent.parent
DAY = date(2026, 12, 24)
NOW = datetime(2026, 12, 24, 9, tzinfo=UTC)
ORIGIN = Provenance(
    source="TEST", source_url="https://x.test", period=str(DAY), known_at=NOW, fetched_at=NOW
)
YIELD = {"date": "2026-12-23", "term": "10 YR", "percent": 2.86}


def company(ticker, **more):
    base = dict.fromkeys(schemas.CompanyRow.model_fields)
    return base | {
        "key": f"cik:{len(ticker)}", "name": ticker, "ticker": ticker, "other_tickers": [],
        "finra_tickers": [], "finra_exchange": False, "exchange": "Nasdaq", "adr": False,
        "address": "A5", "status": "high", "reasons": [], "deal_pending": False,
    } | more  # fmt: skip


def one_table(name, rows):
    return PublicSource(name, name, lambda day: (rows, ORIGIN))


def read(root, name):
    return json.loads((root / f"v0/{name}.json").read_bytes())


def test_every_provider_has_a_switch_and_every_table_names_real_ones():
    names = {row["name"] for row in load_switches().values()}
    assert {"Massive", "Alpaca", "Tiingo", "TradingView", "FINRA", "SEC EDGAR"} <= names
    assert set(NEEDS) == set(schemas.ROW_TYPES)
    assert set().union(*NEEDS.values()) <= set(load_switches())


def test_a_switch_that_is_not_plainly_true_counts_as_off():
    switches = {"a": {"public": True}, "b": {"public": False}, "c": {"public": "true"}, "d": {}}
    assert switched_off(switches) == {"b", "c", "d"}


def test_a_table_whose_provider_is_off_goes_blank_even_if_it_is_live_now(tmp_path):
    tables = [one_table("treasury_real_yields", [YIELD])]
    run_public(DAY, tmp_path / "mon", tmp_path / "none", tables)
    manifest = run_public(DAY, tmp_path / "tue", tmp_path / "mon", tables, off={"treasury"})
    assert (manifest.sources[0].state, manifest.off) == ("off", ["treasury"])
    body = read(tmp_path / "tue", "sources/treasury_real_yields")
    assert (body["rows"], body["provenance"]) == ([], None)
    assert check_public(tmp_path / "tue", off={"treasury"}) == []


def test_a_failed_fetch_does_not_bring_back_what_was_pulled(tmp_path):
    rows = [company("LSTD"), company("OTCF", finra_tickers=["OTCF"])]
    run_public(DAY, tmp_path / "mon", tmp_path / "none", [one_table("companies", rows)])

    def down(day):
        raise SourceFailed("timed out")

    late = [PublicSource("companies", "companies", down)]
    run_public(DAY, tmp_path / "tue", tmp_path / "mon", late, off={"finra"})
    body = read(tmp_path / "tue", "sources/companies")
    assert (body["state"], [row["ticker"] for row in body["rows"]]) == ("stale", ["LSTD"])


def test_without_finra_its_companies_tickers_and_labels_go():
    rows = [
        company("OTCF", finra_tickers=["OTCF"]),
        company("NAME", key="name:only finra knows it"),
        company("LSTD", other_tickers=["LSTDF", "LSTDW"], finra_tickers=["LSTDF"], adr=True),
        company("NOEX", exchange="OTC", finra_exchange=True),
    ]
    left = {row["ticker"]: row for row in without("companies", rows, {"finra"})}
    assert set(left) == {"LSTD", "NOEX"}
    assert left["LSTD"]["other_tickers"] == ["LSTDW"]
    assert (left["LSTD"]["exchange"], left["NOEX"]["exchange"]) == ("Nasdaq", None)
    assert left["LSTD"]["adr"] is None
    assert not any(row["finra_tickers"] or row["finra_exchange"] for row in left.values())
    assert rows[2]["adr"] is True  # The original isn't changed


def test_reasons_that_quote_a_pulled_source_go_too():
    reasons = ["industry code 2834", "3 drug trials", "12 FDA drug approvals"]
    row = company("LSTD", reasons=reasons)
    assert without("companies", [row], {"openfda"})[0]["reasons"] == reasons[:2]
    assert without("companies", [row], {"clinicaltrials"})[0]["reasons"] == [reasons[0], reasons[2]]


def test_names_to_check_follow_the_source_they_came_from():
    rows = [{"found_in": "fund XBI", "name": "A"}, {"found_in": "trial sponsor", "name": "B"}]
    assert [r["name"] for r in without("gaps", rows, {"sec"})] == ["B"]
    assert [r["name"] for r in without("coverage", rows, {"clinicaltrials"})] == ["A"]
    assert without("gaps", rows, set()) == rows


class CloseRow(schemas.Public):
    ticker: str
    close: float


@pytest.fixture
def closes(monkeypatch, tmp_path):
    """A price table, as Phase 2 will add one."""
    monkeypatch.setitem(schemas.ROW_TYPES, "closes", CloseRow)
    monkeypatch.setitem(NEEDS, "closes", frozenset({"massive"}))
    rows = [{"ticker": "TEST", "close": 12.5}]
    run_public(DAY, tmp_path, tmp_path / "none", [one_table("closes", rows)])
    return tmp_path


def test_a_registered_price_table_may_be_published(closes):
    assert check_public(closes) == []


def test_the_check_blocks_a_price_from_a_provider_that_is_off(closes):
    [found] = check_public(closes, off={"massive"})
    assert "massive" in str(found)
    assert "12.5" not in str(found)


def test_the_check_blocks_single_rows_from_a_provider_that_is_off(tmp_path):
    rows = [company("OTCF", finra_tickers=["OTCF"])]
    run_public(DAY, tmp_path, tmp_path / "none", [one_table("companies", rows)])
    assert check_public(tmp_path) == []
    assert "finra" in str(check_public(tmp_path, off={"finra"})[0])


def test_changing_a_switch_republishes_what_is_live_without_fetching(tmp_path):
    rows = [company("LSTD"), company("OTCF", finra_tickers=["OTCF"])]
    tables = [one_table("treasury_real_yields", [YIELD]), one_table("companies", rows)]
    before = run_public(DAY, tmp_path / "live", tmp_path / "none", tables)
    after = republish(tmp_path / "live", tmp_path / "out", {"treasury", "finra"})
    assert after.run_date == before.run_date
    assert [(s.id, s.state, s.rows) for s in after.sources] == [
        ("treasury_real_yields", "off", 0), ("companies", "fresh", 1),
    ]  # fmt: skip
    assert after.off == ["finra", "treasury"]
    assert check_public(tmp_path / "out", off={"treasury", "finra"}) == []


def test_a_pulled_source_does_not_make_the_night_look_unfinished(tmp_path):
    tables = [one_table("treasury_real_yields", [YIELD])]
    run_public(DAY, tmp_path, tmp_path / "none", tables, off={"treasury"})
    assert already_done(tmp_path / "v0/manifest.json", DAY)


def test_the_released_price_files_follow_the_massive_switch():
    switches = {"massive": {"public": False, "releases": ["prices-x"]}, "sec": {"public": True}}
    assert releases(switches) == [("prices-x", False)]
    assert ("prices-2026-12-23", True) in releases({
        "massive": load_switches()["massive"] | {"public": True}
    })  # fmt: skip


def test_the_check_looks_for_every_key_we_have():
    listed = re.findall(r"^([A-Z0-9_]+)=", (ROOT / ".env.example").read_text("utf-8"), re.M)
    assert set(SECRET_NAMES) == set(listed)


def test_keys_from_the_env_file_are_checked_on_this_computer_too(monkeypatch):
    class Fake:
        def has(self, name):
            return name == "MASSIVE_API_KEY"

        def require(self, name):
            return nightly_public.SecretStr("planted-massive-key")

    monkeypatch.setattr(nightly_public, "load_settings", Fake)
    assert nightly_public.known_secrets() == ["planted-massive-key"]
    assert providers.CONFIG.name == "providers.json"
