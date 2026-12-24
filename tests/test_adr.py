import json
import zipfile
from datetime import date

import polars as pl
import pytest

from s35.sources.adr import front_page, incorporated_abroad, ratio, reading, shares_behind, to_read

ADS = "American Depositary Shares, "


# Real wording from annual reports filed in 2026.
@pytest.mark.parametrize(
    ("words", "shares"),
    [
        (ADS + "each representing 2 Ordinary Shares, Par value 31 1/4 pence GSK", 2),
        (ADS + "each representing 100,000 ordinary shares BDRX", 100_000),
        (ADS + "each representing five thousand Ordinary Shares, nominal value £0.0004", 5_000),
        (ADS + "each representing ten thousand (10,000) Ordinary Shares (1) RDHL", 10_000),
        (ADS + "each representing thirty - five (35) Ordinary Shares, no par value", 35),
        (ADS + "each representing five-hundred Ordinary Shares* KZIA", 500),
        (ADS + "each representing one half of one ordinary share, par value €2 SNY", 0.5),
        (ADS + "each representing one-half of one ordinary share EVO", 0.5),
        ("American depositary shares (each representing four ordinary shares) AAPG", 4),
        ("American Depository Shares, each representing 2,000 Ordinary Shares AKTX", 2_000),
        ("American Depositary Shares (each representing 20\u2018A\u2019 Ordinary Shares) TRIB", 20),
        ("American Depositary Shares each representing 1 share NVS", 1),
        (ADS + "each RDY New York Stock Exchange representing one equity share", 1),
        (ADS + "each representing 30 Class A ordinary shares, par value US$0.0001", 30),
        (ADS + "each ADXN The Nasdaq Stock Market LLC representing 120 ordinary shares", 120),
        # The table's next column cuts this one in half.
        (
            "American depositary shares, each ADS representing one ADAG The Nasdaq Stock Market "
            "LLC and one quarter (The Nasdaq Global Market) ordinary shares, par value",
            1.25,
        ),
        (
            "American depositary shares, each ten (10) American depositary shares representing "
            "twenty-three (23) ordinary shares NBP",
            2.3,
        ),
        # The newest ratio comes first.
        (
            ADS + "each representing 200 Ordinary Shares (each representing 10 Ordinary Shares "
            "prior to September 28, 2026)",
            200,
        ),
    ],
)
def test_reads_how_many_shares_one_adr_stands_for(words, shares):
    assert ratio(words) == pytest.approx(shares)


@pytest.mark.parametrize(
    "words",
    [
        "American Depositary Shares representing ordinary shares FMS",
        "American Depositary Shares New York Stock Exchange Ordinary Shares of 20¢ each SNN",
        ADS + "each representing thirty (35) ordinary shares",  # Contradicts itself
        ADS + "each representing 5 or 10 ordinary shares",
        ADS + "each representing zero ordinary shares",
    ],
)
def test_an_unclear_ratio_is_missing_and_never_guessed(words):
    assert ratio(words) is None


PAGE = (
    "FORM 20-F REGISTRATION STATEMENT PURSUANT TO SECTION 12(b) OR (g) OF THE SECURITIES EXCHANGE "
    "ACT OF 1934 ACME LIMITED Securities registered or to be registered pursuant to Section 12(b) "
    "of the Act: {} "
    "Indicate the number of outstanding shares: 5,000 "
    "D. American Depositary Shares 143 In 2021 American Depositary Shares, each representing 10 "
    "ordinary shares, began trading."
)


def test_only_the_list_of_registered_shares_counts():
    """The contents page always names ADRs, and older ratios turn up further down."""
    text = PAGE.format("Ordinary Shares MDXH Nasdaq")
    assert "MDXH" in front_page(text)
    assert "143" not in front_page(text)
    assert "LIMITED" not in front_page(text)
    assert reading(text) == (False, None)
    assert reading(PAGE.format(ADS + "each representing 3 ordinary shares")) == (True, 3)


@pytest.mark.parametrize(
    ("inside", "shares"),
    [
        ("Each American Depositary Share represents two ordinary shares.", 2),  # Smith & Nephew
        # Fresenius Medical Care, which also tells the story of an older ratio
        (
            "Two ADSs represent one share. We effected a two-for-one split of our ADSs, which "
            "changed the ratio from one ADS representing one share to two ADSs representing one "
            "share. Where ADSs are held, two ADSs represent one share.",
            0.5,
        ),
        ("“ADS” means an American Depositary Share, representing 0.5 shares of stock.", 0.5),
        ("our ADSs, each of which represents 300 of our ordinary shares, are listed", 300),
        ("Each ADS represents 5 shares. Later on, each ADS represents 10 shares.", None),
        # A sale of many ADRs says nothing about one.
        ("We sold 750,000 additional ADSs representing 125,000 ordinary shares.", None),
        ("Nothing at all.", None),
    ],
)
def test_a_ratio_missing_from_the_front_page_is_looked_for_inside(inside, shares):
    page = PAGE.replace(", each representing 10 ordinary shares,", "")
    text = page.format("American Depositary Shares ACME NYSE") + " " + inside
    assert reading(text) == (True, shares)


@pytest.mark.parametrize(
    ("title_says_adr", "listed", "page", "adr", "shares", "reason"),
    [
        (True, True, (True, 4.0), True, 4.0, None),
        # Nasdaq cut the end off Ascendis's title, so the filing knows better.
        (False, True, (True, 1.0), True, 1.0, None),
        (False, True, (False, None), False, 1.0, None),
        (False, False, (False, None), False, 1.0, None),
        (True, True, (True, None), True, None, "doesn't say clearly how many"),
        # An ADR the company didn't set up itself isn't in its filing.
        (True, False, (False, None), True, None, "doesn't mention its ADR"),
        # The filing is about the ADR, and this ticker may be the plain share.
        (False, False, (True, 4.0), False, None, "can't tell"),
    ],
)
def test_the_ticker_and_the_filing_have_to_agree(title_says_adr, listed, page, adr, shares, reason):
    got = shares_behind(title_says_adr, listed, page)
    assert got[:2] == (adr, shares)
    assert (got[2] is None) if reason is None else (reason in got[2])


def test_reads_foreign_filers_adrs_and_anyone_whose_class_list_names_an_adr(tmp_path):
    ciks = [1, 2, 3, 4]
    pl.DataFrame({"key": [f"cik:{n}" for n in ciks], "address": ["A5"] * 4}).write_parquet(
        tmp_path / "placements.parquet"
    )
    pl.DataFrame(
        {
            "cik": ciks,
            "adr": [False, True, False, False],
            "exchange": ["Nasdaq", "OTC", "NYSE", "NYSE"],
        }
    ).write_parquet(tmp_path / "everyone.parquet")
    pl.DataFrame(
        {
            "cik": ciks,
            "annual_form": ["20-F", "10-K", "10-K", "10-K"],
            "annual_filed": [date(2026, 3, 1)] * 4,
            "annual_url": [f"https://www.sec.gov/{n}" for n in ciks],
        }
    ).write_parquet(tmp_path / "filers.parquet")
    assert [row["cik"] for row in to_read(tmp_path)] == [1, 2]
    # Opthea is Australian and files like an American company.
    assert [row["cik"] for row in to_read(tmp_path, abroad={4})] == [1, 2, 4]
    pl.DataFrame({"cik": [3, 4], "adr": [True, False]}).write_parquet(
        tmp_path / "share_counts.parquet"
    )
    rows = to_read(tmp_path)
    assert [row["cik"] for row in rows] == [1, 2, 3]
    assert [row["listed"] for row in rows] == [True, False, True]


def test_knows_who_is_incorporated_outside_the_us(tmp_path):
    states = {1: "DE", 2: "C3", 3: "", 4: "X0", 5: "PR"}
    with zipfile.ZipFile(tmp_path / "s.zip", "w") as z:
        for cik, state in states.items():
            z.writestr(f"CIK{cik:010d}.json", json.dumps({"stateOfIncorporation": state}))
    # A blank says nothing, so the front page gets read to be sure.
    assert incorporated_abroad(tmp_path / "s.zip", [1, 2, 3, 4, 5, 6]) == {2, 3, 4}


def test_a_date_is_never_earlier_than_the_filing():
    """The SEC gives only the day here, so it counts as known when that day ends."""
    from s35.sources.adr import known_at

    assert known_at(date(2026, 3, 6)).isoformat() == "2026-03-07T04:59:59+00:00"
