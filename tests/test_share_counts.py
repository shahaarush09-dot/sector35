from datetime import date

import pytest

from s35.sources.share_counts import Count, tagged_counts, total_shares

ON = date(2026, 10, 30)


def counts(**classes):
    return [Count(float(n), tuple(name.split("__")), ON) for name, n in classes.items()]


# Real class lists from front pages filed in 2026. Values are in shares.
@pytest.mark.parametrize(
    ("classes", "total"),
    [
        # Regeneron, UHS and Novo Nordisk: every class is a real share of the company
        ({"CommonClassAMember": 1_817_146, "CommonStockMember": 101_630_713}, 103_447_859),
        ({"AShareCapitalMember": 1_074_872_000, "BShareCapitalMember": 3_390_128_000},
         4_465_000_000),
        # Kiniksa, whose first line is the total of the other four
        (
            {"CommonStockMember": 78_571_705, "CommonClassAMember": 48_836_965,
             "CommonClassBMember": 895_158, "CommonClassA1Member": 12_781_964,
             "CommonClassB1Member": 16_057_618},
            78_571_705,
        ),
        # Aligos, whose parts are nested inside the total
        (
            {"CommonStockMember": 6_248_478, "CommonStockMember__VotingCommonStocksMember":
             5_448_478, "CommonStockMember__NonVotingCommonStocksMember": 800_000},
            6_248_478,
        ),
        # Takeda repeats some of its shares as ADRs. Annexon adds warrants. AstraZeneca adds a
        # few preference shares
        ({"ADSMember": 143_310_556, "OrdinarySharesMember": 1_579_836_830}, 1_579_836_830),
        ({"CommonStockMember": 1_124_448_350, "AdrMember": 506_386_050}, 1_124_448_350),
        ({"CommonStockMember": 190_763_984, "PrefundedWarrantMember": 14_745_093}, 190_763_984),
        ({"OrdinarySharesMember": 1_550_907_927, "PreferenceSharesMember": 50_000}, 1_550_907_927),
        ({"CommonClassAMember": 44_397_650, "CommonClassBMember": 0}, 44_397_650),
        # Two real classes that happen to be the same size
        ({"CommonClassAMember": 5_000, "CommonClassBMember": 5_000}, 10_000),
        ({"CommonStockMember": 5_000, "CommonClassAMember": 5_000}, 5_000),
    ],
)  # fmt: skip
def test_adds_up_the_classes_that_are_shares_once_each(classes, total):
    got = total_shares(counts(**classes))
    assert (got.value, got.on, got.reason) == (total, ON, None)


@pytest.mark.parametrize(
    ("classes", "reason"),
    [
        # Grifols: the ADR is the preference share, over a third of the company
        ({"OrdinarySharesMember": 426_129_798, "PreferenceSharesMember": 261_425_110}, "preferred"),
        # Green Thumb: one of these turns into 100 ordinary ones
        ({"SubordinateVotingSharesMember": 198_084_922, "SuperVotingSharesMember": 186_690},
         "converts"),
        # Longeveron tags only the class that doesn't trade
        ({"CommonClassBMember": 138_405}, "only one"),
        ({"TrackingUnitsMember": 5_000, "CommonStockMember": 10}, "isn't clear"),
        ({"PrefundedWarrantMember": 14_745_093}, "no share count"),
        ({}, "no share count"),
    ],
)  # fmt: skip
def test_an_unclear_list_of_classes_is_missing(classes, reason):
    got = total_shares(counts(**classes))
    assert got.value is None
    assert reason in got.reason


def test_a_front_page_that_lists_adrs_says_so():
    """Amarin files like an American company, and no ticker list calls it an ADR."""
    amarin = counts(OrdinarySharesMember=421_464_785, AmericanDepositaryShareMember=20_634_070)
    assert total_shares(amarin).adr
    assert not total_shares(counts(CommonStockMember=5)).adr


def test_the_newest_count_wins_when_a_page_gives_two_dates():
    old, new = date(2025, 12, 31), date(2026, 2, 10)
    got = total_shares([Count(64_377_450.0, (), old), Count(64_238_408.0, (), new)])
    assert (got.value, got.on) == (64_238_408, new)


def _page(*tags):
    contexts = "".join(
        f'<{p}context id="c{n}"><{p}entity><{p}segment>{member}</{p}segment></{p}entity>'
        f"<{p}period><{p}instant>2026-10-30</{p}instant></{p}period></{p}context>"
        for n, (p, member, _) in enumerate(tags)
    )
    numbers = "".join(tag.replace("REF", f"c{n}") for n, (_, _, tag) in enumerate(tags))
    return f"<html><ix:header>{contexts}</ix:header><body>{numbers}</body></html>"


NAME = 'name="dei:EntityCommonStockSharesOutstanding"'
CLASS_A = (
    '<xbrldi:explicitMember dimension="us-gaap:StatementClassOfStockAxis">'
    "us-gaap:CommonClassAMember</xbrldi:explicitMember>"
)


def test_reads_the_tags_with_their_scale_class_and_date():
    page = _page(
        ("xbrli:", CLASS_A,
         f'<ix:nonFraction contextRef="REF" {NAME} scale="3">275,510</ix:nonFraction>'),
        ("", "", f'<ix:nonFraction {NAME} contextRef="REF" scale="6"><span>588.9</span>'
         "</ix:nonFraction>"),
        ("xbrli:", CLASS_A.replace("ClassA", "ClassB"),
         f'<ix:nonFraction {NAME} contextRef="REF">no</ix:nonFraction>'),
    )  # fmt: skip
    assert tagged_counts(page) == [
        Count(275_510_000.0, ("CommonClassAMember",), ON),
        Count(588_900_000.0, (), ON),
        Count(0.0, ("CommonClassBMember",), ON),
    ]


def test_a_tag_that_cannot_be_read_spoils_the_page_and_is_not_skipped():
    """Skipping one class would make the company look smaller than it is."""
    page = _page(("", "", f'<ix:nonFraction {NAME} contextRef="REF">see note</ix:nonFraction>'))
    assert tagged_counts(page) is None
