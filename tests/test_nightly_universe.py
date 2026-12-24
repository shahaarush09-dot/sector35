import json
from datetime import date

import polars as pl

from s35.http import SourceFailed
from s35.universe.build import COMPANIES, carry_dates
from s35.universe.nightly import STEPS, refresh_trials, remember, run


def test_steps_run_in_order_and_a_failed_download_does_not_stop_the_rest():
    ran = []

    def call(module):
        ran.append(module)
        return 1 if module == "s35.sources.business" else 0

    assert run(call) == ["s35.sources.business"]
    assert ran == [step.module for step in STEPS]


def test_a_held_company_list_stops_the_night():
    """Placing or publishing from a list that just jumped would spread the mistake."""
    ran = []

    def call(module):
        ran.append(module)
        return 1 if module == "s35.universe.build" else 0

    assert run(call) == ["s35.universe.build"]
    assert ran[-1] == "s35.universe.build"


def test_a_name_with_no_reason_is_reported_but_the_figures_still_run():
    ran = []

    def call(module):
        ran.append(module)
        return 1 if module == "s35.universe.gaps" else 0

    failed = run(call)
    assert failed == ["s35.universe.gaps"]
    assert "s35.figures" in ran


def test_share_counts_come_after_the_figures_they_fill_in_and_before_the_adrs():
    order = [step.module for step in STEPS]
    wanted = ["s35.figures", "s35.sources.share_counts", "s35.sources.adr"]
    assert order[-3:] == wanted


def test_a_failed_adr_step_does_not_stop_the_night():
    assert run(lambda module: 1 if module == "s35.sources.adr" else 0) == ["s35.sources.adr"]


def test_first_seen_dates_survive_a_lost_cache(tmp_path):
    """Without this, every company would look brand new the morning after the cache is dropped."""
    before = published(
        tmp_path,
        {"key": "cik:1", "status": "high"},
        {"key": "cik:2", "status": "high", "first_seen": None},
    )
    row = {"key": "cik:1", "name": "Old Co", "status": "confirmed", "first_seen": date(2027, 1, 5)}
    today = pl.DataFrame([row], schema=COMPANIES)
    [kept] = carry_dates(before, today, {"OLD"}).to_dicts()
    assert (kept["first_seen"], kept["status"]) == (date(2026, 12, 23), "confirmed")


def test_a_saved_list_is_never_replaced_by_the_published_one(tmp_path):
    saved = tmp_path / "companies.parquet"
    pl.DataFrame({"key": ["cik:9"]}).write_parquet(saved)
    remember(tmp_path / "missing.json", tmp_path)
    assert pl.read_parquet(saved)["key"].to_list() == ["cik:9"]


def published(tmp_path, *rows):
    live = tmp_path / "companies.json"
    base = {"ticker": "OLD", "other_tickers": [], "exchange": "NYSE", "left_on": None,
            "first_seen": "2026-12-23", "name": "Old Co", "address": None}  # fmt: skip
    body = {"provenance": {"period": "2026-12-23"}, "rows": [base | row for row in rows]}
    live.write_text(json.dumps(body))
    remember(live, tmp_path / "universe")
    return pl.read_parquet(tmp_path / "universe/companies.parquet")


def test_companies_that_left_survive_a_lost_cache(tmp_path):
    before = published(
        tmp_path,
        {"key": "cik:1", "status": "gone", "left_on": "2026-12-20"},
        {"key": "cik:2", "status": "high", "ticker": "STAY"},
        {"key": "cik:3", "status": "one weak clue", "ticker": "WEAK"},
        {"key": "cik:4", "status": "corrected", "address": None, "ticker": "OUT"},
        {"key": "cik:5", "status": "corrected", "address": "C7", "ticker": "MOVED"},
    )
    assert before.select("key", "status", "last_seen").rows() == [
        ("cik:1", "gone", date(2026, 12, 20)),
        ("cik:2", "published", date(2026, 12, 23)),
        ("cik:3", "review", date(2026, 12, 23)),
        ("cik:4", "review", date(2026, 12, 23)),
        ("cik:5", "published", date(2026, 12, 23)),
    ]
    after = carry_dates(before, pl.DataFrame(schema=COMPANIES), {"STAY", "WEAK", "OUT", "MOVED"})
    assert after.select("key", "status", "last_seen").rows() == [
        ("cik:1", "gone", date(2026, 12, 20))
    ]


def test_a_trial_registry_outage_uses_the_last_snapshot(tmp_path):
    old = tmp_path / "trials/date=2026-12-23/part.parquet"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"kept")

    def down(day):
        raise SourceFailed("ClinicalTrials.gov answered 503")

    assert refresh_trials(tmp_path, date(2026, 12, 24), down) is False
    assert [p.parent.name for p in tmp_path.glob("trials/date=*/part.parquet")] == [
        "date=2026-12-23"
    ]
