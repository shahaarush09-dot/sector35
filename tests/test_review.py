from s35.review import build_queue, checked_by


def company(key, address, **more):
    return {
        "key": key, "name": key, "ticker": key[-4:], "address": address, "status": "review",
        "reasons": ["because"], "runner_up": None, "filing_url": None,
        "first_seen": "2026-12-23", "left_on": None,
    } | more  # fmt: skip


def right(address, by="Claude", random=False):
    return {"shown": address, "answer": address, "random": random, "by": by}


def moved(shown, answer, by="Claude"):
    return {"shown": shown, "answer": answer, "random": False, "by": by}


def queue(companies, answers=None, suggestions=None, sizes=None):
    return build_queue(companies, sizes or {}, suggestions or {}, answers or {})


def test_a_check_counts_only_while_the_company_stays_where_it_was_checked():
    assert checked_by(None, "A5") is None
    assert checked_by(right("A5"), "A5") == "Claude"
    assert checked_by(right("A5", "Aarush"), "A5") == "Aarush"
    assert checked_by(right("A5"), "A4") is None  # The rules changed their mind since


def test_a_correction_beats_the_rules_even_before_it_is_published():
    assert checked_by(moved("A5", "B3", "Aarush"), "A5") == "Aarush"
    assert checked_by(moved("A5", "B3", "Aarush"), "B3") == "Aarush"


def test_a_company_that_joins_the_list_waits_for_a_check():
    rows = queue([company("cik:1", "A5"), company("cik:2", "C5")], {"cik:1": right("A5")})
    waiting = [row["key"] for row in rows if row["key"] != "cik:1"]
    assert waiting == ["cik:2"]


def test_a_company_the_rules_moved_after_its_check_is_asked_about_again():
    [row] = queue([company("cik:1", "A4")], {"cik:1": right("A5")})
    assert row["address"] == "A4"  # The page sees this differs from what was checked


def test_an_answered_company_keeps_what_the_rules_said_then():
    """His own correction must not count as the rules' answer."""
    [row] = queue([company("cik:1", "B3", status="corrected")], {"cik:1": moved("A5", "B3")})
    assert row["address"] == "A5"


def test_the_ones_with_no_subsector_come_first_then_the_newest_then_the_largest():
    rows = queue(
        [
            company("cik:1", "A5"),
            company("cik:2", "A5"),
            company("cik:3", "A5", first_seen="2027-01-05"),
            company("name:csl", None, status="no subsector yet"),
        ],
        suggestions={"name:csl": {"address": "A1", "why": "plasma medicines"}},
        sizes={"cik:2": 9e9},
    )
    assert [row["key"] for row in rows] == ["name:csl", "cik:3", "cik:2", "cik:1"]
    assert rows[0]["suggestion"] == {"address": "A1", "why": "plasma medicines"}


def test_weak_clues_and_companies_that_left_are_not_asked_about():
    rows = queue(
        [
            company("name:dhl", None, status="one weak clue"),
            company("cik:4", None, status="exposure only"),
            company("cik:5", "A5", left_on="2026-12-20"),
            company("cik:6", None, status="gone", left_on="2026-12-20"),
        ]
    )
    assert rows == []


def test_the_random_sample_stays_marked():
    [row] = queue([company("cik:1", "A5")], {"cik:1": right("A5", random=True)})
    assert row["random"]
