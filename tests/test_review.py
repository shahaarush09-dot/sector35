from s35.review import build_queue


def company(key, address, **more):
    return {
        "key": key, "name": key, "primary": key[-4:], "address": address, "confidence": "review",
        "found_by": "likely", "reasons": ["because"], "runner_up": None, "source_url": None,
    } | more  # fmt: skip


PLACED = [company(f"cik:{n}", "A5") for n in range(1000)]
LOST = company("name:csl", None)
WEAK = company("name:dhl", None, found_by="review")
STEEL = company("cik:5000", None, confidence="not healthcare")
SIZES = {f"cik:{n}": 1000.0 - n for n in range(500)}


def queue(placed=(*PLACED, LOST, WEAK, STEEL), answers=None, suggestions=None):
    return build_queue(list(placed), SIZES, suggestions or {}, answers or {})


def test_the_ones_with_no_subsector_come_first_and_weak_clues_stay_out():
    rows = queue(suggestions={"name:csl": {"address": "A1", "why": "plasma medicines"}})
    assert rows[0]["key"] == "name:csl"
    assert rows[0]["suggestion"] == {"address": "A1", "why": "plasma medicines"}
    assert not {"name:dhl", "cik:5000"} & {row["key"] for row in rows}


def test_there_are_100_random_ones_and_the_300_largest():
    rows = queue()
    assert sum(row["random"] for row in rows) == 100
    largest = {row["key"] for row in rows if row["largest"]}
    assert largest == {f"cik:{n}" for n in range(300)}
    assert len({row["key"] for row in rows}) == len(rows)


def test_the_random_ones_dont_change_from_night_to_night():
    """A new company can take one place. It can't reshuffle the sample."""
    before = {row["key"] for row in queue() if row["random"]}
    after = {row["key"] for row in queue((*PLACED, company("cik:7777", "C5"))) if row["random"]}
    assert len(before & after) >= 99


def test_a_company_answered_as_not_healthcare_stays_in_the_count():
    """Otherwise every mistake he finds would leave the sample and flatter the score."""
    key = next(row["key"] for row in queue() if row["random"])
    placed = [row for row in PLACED if row["key"] != key]
    placed.append(company(key, None, confidence="not healthcare"))
    answers = {key: {"shown": "A5", "answer": None, "random": True}}
    [row] = [row for row in queue(placed, answers) if row["key"] == key]
    assert row["random"]
    assert row["address"] == "A5"
