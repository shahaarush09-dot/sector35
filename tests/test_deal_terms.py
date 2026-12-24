# ruff: noqa: E501  Quoted filing text reads better on one line
import pytest

from s35.universe.deals import deal_terms

OWN = "each share of common stock of the Company will be canceled and "


@pytest.mark.parametrize(
    ("said", "terms"),
    [
        (OWN + "converted into the right to receive $23.50 in cash, without interest", "$23.50 in cash per share"),
        (
            OWN + "be converted into the right to receive $6.28 per share in cash, without interest "
            "(the “Base Consideration”) plus one (1) contingent value right per share (each, a “CVR”)",
            "$6.28 in cash per share, plus a contingent payment right",
        ),
        (
            "the holders of Company Ordinary Shares will have the right to receive, for each such "
            "share, $6.6667 in cash (the “Per Share Consideration”)",
            "$6.6667 in cash per ordinary share",
        ),
        (
            OWN + "shall be converted into the right to receive, in accordance with the terms of this "
            "Agreement, 0.015383618 (the “Exchange Ratio”) of a Parent Share",
            "0.015383618 of a buyer's share per share",
        ),
        (OWN + "converted into the right to receive an amount in cash equal to $128.00.", "$128.00 in cash per share"),
        (OWN + "converted into the right to receive the Merger Consideration", None),
        ("Each option will be converted into the right to receive a cash payment.", None),
        # A break-up fee or a loan isn't the price
        (OWN + "be converted into the Merger Consideration. The Company must pay $50.0 million in cash", None),
    ],
)  # fmt: skip
def test_the_price_is_read_from_the_filing(said, terms):
    assert deal_terms(said) == terms


def test_the_payment_right_is_not_mistaken_for_the_price():
    """Lantheus: $102.50 now, and a right to up to $12.00 later."""
    said = (
        "each share of Common Stock (other than shares whose holder demands appraisal and who "
        f"complies{' in every respect' * 30} with the law) will be converted into the right to "
        "receive (x) $102.50 per share in cash, without interest and (y) one contractual "
        "contingent value right (each, a “CVR”), which represents the right to receive up to $12.00 "
        "in cash upon the achievement of certain milestones"
    )
    assert deal_terms(said) == "$102.50 in cash per share, plus a contingent payment right"


def test_a_fixed_payment_right_is_not_a_second_price():
    """Rhythm: the price is $128.00. The $14.00 is paid only if a milestone is reached."""
    said = OWN + (
        "converted into the right to receive (A) $128.00 in cash per share (the “Closing Amount”), "
        "plus (B) one contingent value right (each, a “CVR”) per Share, representing the right to "
        "receive a contingent payment in cash equal to $14.00 per share upon the milestone"
    )
    assert deal_terms(said) == "$128.00 in cash per share, plus a contingent payment right"


def test_a_payment_right_alone_gives_no_price():
    said = "each share (each, a “CVR”), which represents the right to receive up to $12.00 in cash"
    assert deal_terms(said) is None


def test_what_option_holders_get_is_not_the_price():
    said = "Each Company Option will be converted into the right to receive $4.00 in cash"
    assert deal_terms(said) is None


def test_a_mix_of_cash_and_shares_names_both():
    said = OWN + (
        "converted into the right to receive (i) $12.00 in cash, without interest, and "
        "(ii) 0.4521 of a share of Parent common stock"
    )
    assert deal_terms(said) == "$12.00 in cash and 0.4521 of a buyer's share per share"


def test_two_different_prices_for_common_stock_are_not_guessed_between():
    said = OWN + "converted into the right to receive $10.00 in cash. "
    assert deal_terms(said + said.replace("10.00", "11.00")) is None


def test_when_someone_can_choose_cash_or_shares_no_single_price_is_given():
    said = OWN + (
        "converted into the right to receive, at the election of the holder, (i) $374.00 in cash "
        "or (ii) 3.8721 shares of Parent common stock"
    )
    assert deal_terms(said) is None


def test_a_shorter_mention_doesnt_hide_the_full_price():
    full = OWN + (
        "converted into the right to receive (i) $33.00 in cash, without interest and (ii) 0.4735 "
        "shares of common stock of the buyer. "
    )
    assert deal_terms(full + OWN + "converted into the right to receive $33.00 in cash. ") == (
        "$33.00 in cash and 0.4735 of a buyer's share per share"
    )
