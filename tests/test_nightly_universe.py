from datetime import date

import polars as pl

from s35.universe.build import COMPANIES, carry_dates
from s35.universe.nightly import STEPS, remember, run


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
    failed = run(lambda module: 1 if module == "s35.universe.gaps" else 0)
    assert failed == ["s35.universe.gaps"]
    assert STEPS[-1].module == "s35.figures"


def test_first_seen_dates_survive_a_lost_cache(tmp_path):
    """Without this, every company would look brand new the morning after the cache is dropped."""
    live = tmp_path / "companies.json"
    live.write_text(
        '{"rows": [{"key": "cik:1", "name": "Old Co", "first_seen": "2026-12-23"},'
        ' {"key": "cik:2", "name": "No Date", "first_seen": null}]}'
    )
    remember(live, tmp_path / "universe")
    before = pl.read_parquet(tmp_path / "universe/companies.parquet")
    row = {"key": "cik:1", "name": "Old Co", "status": "confirmed", "first_seen": date(2027, 1, 5)}
    today = pl.DataFrame([row], schema=COMPANIES)
    [kept] = carry_dates(before, today).to_dicts()
    assert (kept["first_seen"], kept["status"]) == (date(2026, 12, 23), "confirmed")


def test_a_saved_list_is_never_replaced_by_the_published_one(tmp_path):
    saved = tmp_path / "companies.parquet"
    pl.DataFrame({"key": ["cik:9"]}).write_parquet(saved)
    remember(tmp_path / "missing.json", tmp_path)
    assert pl.read_parquet(saved)["key"].to_list() == ["cik:9"]
