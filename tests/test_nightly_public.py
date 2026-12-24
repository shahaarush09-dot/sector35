import json
from datetime import UTC, date, datetime

import pytest

from s35.http import SourceFailed
from s35.nightly_public import PublicSource, already_done, run_public
from s35.provenance import Provenance
from s35.publish.check import check_public

DAY = date(2026, 12, 23)


def fetched(value=2.86, day="2026-12-22", at=datetime(2026, 12, 23, 9, tzinfo=UTC)):
    provenance = Provenance(
        source="US Treasury",
        source_url="https://home.treasury.gov/x",
        period=day,
        known_at=datetime(2026, 12, 22, 21, tzinfo=UTC),
        fetched_at=at,
    )
    return [{"date": day, "term": "10 YR", "percent": value}], provenance


def source(call):
    return PublicSource("treasury_real_yields", "Treasury real yields", call)


def fail(_day):
    raise SourceFailed("answered 500: https://home.treasury.gov/x")


def read(root, name="sources/treasury_real_yields.json"):
    return json.loads((root / "v0" / name).read_text(encoding="utf-8"))


def test_good_run_publishes_and_passes_its_own_check(tmp_path):
    manifest = run_public(DAY, tmp_path / "out", tmp_path / "none", [source(lambda _d: fetched())])
    assert manifest.sources[0].state == "fresh"
    assert manifest.sources[0].rows == 1
    assert read(tmp_path / "out")["rows"][0]["percent"] == 2.86
    assert check_public(tmp_path / "out") == []


def test_failed_source_keeps_last_good_and_marks_stale(tmp_path):
    run_public(DAY, tmp_path / "mon", tmp_path / "none", [source(lambda _d: fetched())])
    manifest = run_public(DAY, tmp_path / "tue", tmp_path / "mon", [source(fail)])
    status = manifest.sources[0]
    assert (status.state, status.as_of, status.rows) == ("stale", "2026-12-22", 1)
    assert "500" in status.reason
    kept = read(tmp_path / "tue")
    assert kept["state"] == "stale"
    assert kept["rows"] == read(tmp_path / "mon")["rows"]
    assert kept["provenance"] == read(tmp_path / "mon")["provenance"]


def test_failure_with_no_history_says_failed_and_shows_no_rows(tmp_path):
    manifest = run_public(DAY, tmp_path / "out", tmp_path / "none", [source(fail)])
    assert manifest.sources[0].state == "failed"
    assert read(tmp_path / "out")["rows"] == []


def test_unexpected_error_text_is_never_published(tmp_path):
    def crash(_day):
        raise RuntimeError("key=SECRETVALUE")

    run_public(DAY, tmp_path / "out", tmp_path / "none", [source(crash)])
    assert "SECRETVALUE" not in (tmp_path / "out" / "v0" / "manifest.json").read_text("utf-8")


def test_one_bad_source_does_not_stop_the_rest(tmp_path):
    other = PublicSource("health_rules", "Federal Register", lambda _d: ([], fetched()[1]))
    manifest = run_public(DAY, tmp_path / "out", tmp_path / "none", [source(fail), other])
    assert [s.state for s in manifest.sources] == ["failed", "fresh"]


def test_second_run_same_date_is_byte_identical_except_run_metadata(tmp_path):
    first = source(lambda _d: fetched())
    later = source(lambda _d: fetched(at=datetime(2026, 12, 23, 15, tzinfo=UTC)))
    run_public(DAY, tmp_path / "a", tmp_path / "none", [first])
    run_public(DAY, tmp_path / "b", tmp_path / "a", [later])
    name = "v0/sources/treasury_real_yields.json"
    assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


@pytest.mark.parametrize("name", ["../x", "a/b", ""])
def test_source_ids_must_be_plain_names(name):
    with pytest.raises(ValueError, match="plain"):
        PublicSource(name, "x", fail)


def test_a_source_that_quietly_stopped_updating_is_stale(tmp_path):
    old = PublicSource(
        "treasury_real_yields", "T", lambda _d: fetched(day="2026-11-02"), max_age_days=6
    )
    [status] = run_public(DAY, tmp_path / "out", tmp_path / "none", [old]).sources
    assert status.state == "stale"
    assert "2026-11-02" in status.reason
    assert status.rows == 1


def test_a_long_weekend_is_not_stale(tmp_path):
    # Tuesday after a Monday holiday: Friday's data is four days old and as new as it gets.
    source_ = PublicSource(
        "treasury_real_yields", "T", lambda _d: fetched(day="2026-12-19"), max_age_days=6
    )
    [status] = run_public(DAY, tmp_path / "out", tmp_path / "none", [source_]).sources
    assert status.state == "fresh"


def test_a_second_start_is_skipped_only_after_a_clean_night(tmp_path):
    tonight = date(2026, 12, 24)
    log = tmp_path / "manifest.json"
    assert not already_done(log, tonight)  # No night recorded yet

    def record(*states):
        sources = [
            {"id": f"s{n}", "source": "S", "state": s, "as_of": None, "rows": 0, "reason": None}
            for n, s in enumerate(states)
        ]
        at = "2026-12-24T06:00:00Z"
        body = {"schema": "manifest/v0", "run_id": "1", "run_date": "2026-12-24"}
        log.write_text(json.dumps(body | {"started_at": at, "finished_at": at, "sources": sources}))

    record("fresh", "fresh")
    assert already_done(log, tonight)
    assert not already_done(log, date(2026, 12, 25))
    record("fresh", "failed")
    assert not already_done(log, tonight)  # The second start is there to repair this
    log.write_text("half a file")
    assert not already_done(log, tonight)
