import pytest

from s35.universe.gather import FinraRow, SecRow, gather
from s35.universe.names import core_name, plain_name
from s35.universe.titles import issuer, kind_of


@pytest.mark.parametrize(
    ("symbol", "title", "kind"),
    [
        ("A", "Agilent Technologies Inc.", "share"),
        ("ANTH", "Anthera Pharmaceuticals, Inc.", "share"),
        ("CHGCF", "Chugai Pharmaceutical Co Ltd O", "share"),
        ("ALPMY", "Astellas Pharma Inc Unsponsore", "adr"),
        ("RHHBY", "Roche Holding AG American Depo", "adr"),
        ("SMERY", "SIEMENS ENERGY AG SPONSORED AD", "adr"),
        ("AONCW", "AMERICAN ONCOLOGY NETWORK INC", "warrant"),
        ("ABCDW", "Abcd Bio Inc. Warrant", "warrant"),
        ("ABCDR", "Abcd Acquisition Corp Right", "right"),
        ("ABCDU", "Abcd Acquisition Corp Unit", "unit"),
        ("ENBFF", "Enbridge Inc Preference Shares", "preferred"),
        ("ENFPF", "Enbridge Inc. Cum Red Pfd Shs", "preferred"),
        ("SOJC", "The Southern Company Series 20", "debt"),
        ("XYZN", "Xyz Health 6.50% Notes due 20", "debt"),
        ("AIQD", "MicroSectors -3x Short Artific", "fund"),
        ("LLYX", "Defiance Daily Target 2X Long", "fund"),
        ("COF-PI", "", "preferred"),
        ("BLUAW", "BLUERIVER ACQUISITION CORP", "warrant"),
        ("ABCDPRD", "Abcd Trust, Inc. Class A Whate", "preferred"),
        ("BAYRY", "Bayer Aktiengesellschaft Ameri", "adr"),
        ("IFHDF", "ISHARES VII PLC ISHARES S&P 50", "fund"),
        ("CELG-RI", "", "right"),
        ("ABC-WT", "", "warrant"),
        ("ABC-UN", "", "unit"),
        ("BRK-B", "", "share"),
        ("SPRY", "ARS Pharmaceuticals, Inc. Comm", "share"),
        ("RPRX", "Royalty Pharma plc Class A Ord", "share"),
        # A 30-character title can lose nearly all of "American Depositary Shares".
        ("LEGN", "Legend Biotech Corporation Ame", "adr"),
        ("GPCR", "Structure Therapeutics Inc. Am", "adr"),
        ("NBP", "NovaBridge Biosciences America", "adr"),
        ("BNR", "Burning Rock Biotech Limited A", "adr"),
        # Words that look like something else but are ordinary shares.
        ("ODC", "Oil-Dri Corporation of America", "share"),
        ("SERA", "Sera Prognostics, Inc. Class A", "share"),
        ("AMER", "Short Bio America", "share"),
        ("BIPU", "Copyright Health Inc Common St", "share"),
        ("GHRS", "Global Healthcare Trust Inc", "share"),
        ("USPH", "Unither Health Partners Common", "share"),
    ],
)
def test_kind_of_security(symbol, title, kind):
    base = {"AONC", "ABCD", "S", "R"}
    assert kind_of(symbol, title, base) == kind


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Astellas Pharma Inc Unsponsore", "Astellas Pharma Inc"),
        ("Astellas Pharma Inc Ordinary S", "Astellas Pharma Inc"),
        ("AOTX HEALTH CORP COM (Canada)", "AOTX HEALTH CORP"),
        ("Takeda Pharmaceutical SHS (Jap", "Takeda Pharmaceutical"),
        ("Acme Bio, Inc. Class A Common", "Acme Bio, Inc."),
        ("Comcast Health Corp", "Comcast Health Corp"),
        ("Roche Holdings AG Basel Americ", "Roche Holdings AG"),
        ("Roche Holdings AG Basel INHABE", "Roche Holdings AG"),
        ("Bayer Aktiengesellschaft Ameri", "Bayer Aktiengesellschaft"),
        ("Merck KGaA, Darmstadt, Germany", "Merck KGaA"),
        ("Roche Holding AG Basel", "Roche Holding AG"),
        ("Ono Pharmaceutical Co Ltd Unsp", "Ono Pharmaceutical Co Ltd"),
        ("Chugai Pharmaceutical Ltd Unsp", "Chugai Pharmaceutical Ltd"),
        ("Nippon Shinyaku Co Ltd America", "Nippon Shinyaku Co Ltd"),
        ("Investment AB Latour Ordinary ", "Investment AB Latour"),
        ("Otsuka Holdings Co. Ltd, Tokyo", "Otsuka Holdings Co. Ltd"),
        ("Lonza Group Ag Zuerich Namen A", "Lonza Group Ag"),
        ("Lonza Group Ag Zuerich Unspons", "Lonza Group Ag"),
        ("Chugai Pharmaceutical Co Ltd O", "Chugai Pharmaceutical Co Ltd"),
        ("Health Bank of America", "Health Bank of America"),
        ("Smith, Jones, Inc.", "Smith, Jones, Inc."),
    ],
)
def test_issuer_drops_the_security_words_even_when_cut_short(title, name):
    assert issuer(title) == name


def test_names_compare_without_legal_endings():
    assert plain_name("The Bayer Aktiengesellschaft") == plain_name("BAYER AG")
    assert plain_name("Johnson & Johnson") == "johnson and johnson"
    assert plain_name("Novo-Nordisk A/S") == plain_name("NOVO NORDISK A S")
    assert plain_name("Merck & Co., Inc.") != plain_name("Merck KGaA")
    assert core_name("Hikma Pharmaceuticals PLC") == "hikma"
    assert core_name("Health Sciences Inc") == "health sciences"  # Never strips to nothing


SEC = [
    SecRow(1, "Acme Bio Inc", "ACME", "Nasdaq"),
    SecRow(1, "Acme Bio Inc", "ACMEW", "Nasdaq"),
    SecRow(2, "Dual Class Health Corp", "DUAL-A", "NYSE"),
    SecRow(2, "Dual Class Health Corp", "DUAL-B", "NYSE"),
    SecRow(3, "Only Units Trust", "OUT-UN", "NYSE"),
]
FINRA = [
    FinraRow("ACME", "Acme Bio Inc. Common Stock", "NNM"),
    FinraRow("ACMEW", "Acme Bio Inc. Warrant", "NNM"),
    FinraRow("RHHBY", "Roche Holding AG American Depo", "OTC"),
    FinraRow("RHHBF", "Roche Holding AG Ordinary Shar", "OTC"),
    FinraRow("DCHFF", "Dual Class Health Corp Ordina", "OTC"),
    FinraRow("SPYX", "Some Index ETF", "ARCA"),
]


def found():
    return {company.name: company for company in gather(SEC, FINRA)}


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Cigna Group/The", "Cigna Group"),
        ("PENNANT GROUP INC(THE)", "Pennant Group, Inc."),
        ("ACCENDRA HEALTH INC/VA/", "Accendra Health Inc"),
        ("U S PHYSICAL THERAPY INC /NV", "U.S. Physical Therapy, Inc."),
        ("CENTENE CORP DEL", "CENTENE CORP"),
        ("HAEMONETICS CORP MASS", "HAEMONETICS CORP"),
        ("MEDPACE HLDGS INC", "Medpace Holdings, Inc."),
        ("MEDTRONIC PUBLIC LIMITED COMPANY", "Medtronic plc"),
        ("OMNIAB INC/OLD", "OmniAb, Inc."),
        ("Cooper Cos Inc/The", "COOPER COMPANIES, INC."),
        ("VEEVA SYS INC", "Veeva Systems Inc"),
        ("Roche Holding AG", "Roche Holdings AG"),
        ("Getinge AB (publ)", "Getinge AB"),
        ("MERCK Kommanditgesellschaft auf Aktien", "Merck KGaA"),
        ("Schrodinger Inc/United States", "Schrodinger, Inc."),
        ("WEST PHARMACEUTICAL SVCS INC", "West Pharmaceutical Services Inc"),
    ],
)
def test_the_same_company_written_two_ways(one, other):
    assert plain_name(one) == plain_name(other)


@pytest.mark.parametrize(
    ("fda", "sec"),
    [
        ("CORCEPT THERAP", "Corcept Therapeutics Inc"),
        ("ACADIA PHARMS INC", "ACADIA PHARMACEUTICALS INC"),
        ("ANI PHARMS", "ANI Pharmaceuticals, Inc."),
        ("BAXTER HLTHCARE CORP", "Baxter Healthcare Corp"),
        ("AMPHASTAR PHARM", "Amphastar Pharmaceuticals, Inc."),
    ],
)
def test_fda_short_forms_match_the_full_name(fda, sec):
    assert plain_name(fda) == plain_name(sec)


def test_two_share_classes_are_one_company():
    assert set(found()["Dual Class Health Corp"].symbols) == {"DUAL-A", "DUAL-B", "DCHFF"}


def test_warrants_units_and_funds_are_removed():
    everything = {s for c in found().values() for s in c.symbols}
    assert not everything & {"ACMEW", "OUT-UN", "SPYX"}


def test_adr_without_sec_filings_is_kept_with_its_ordinary_shares():
    roche = found()["Roche Holding AG"]
    assert roche.cik is None
    assert set(roche.symbols) == {"RHHBY", "RHHBF"}
    assert roche.primary == "RHHBY"


def test_listed_shares_are_primary_over_the_counter_ones():
    assert found()["Dual Class Health Corp"].primary == "DUAL-A"


def test_a_name_shared_by_two_sec_companies_is_never_guessed():
    twins = [
        SecRow(7, "Nova Health Inc", "NOVA", "NYSE"),
        SecRow(8, "Nova Health Ltd", "NVH", "NYSE"),
    ]
    otc = [FinraRow("NVHFF", "Nova Health Ltd Ordinary Share", "OTC")]
    companies = gather(twins, otc)
    assert len(companies) == 3


def test_a_company_that_changed_its_name_is_not_listed_twice():
    filer = [SecRow(9, "Trillium Labs Inc", "TRLN", "Nasdaq")]
    old = [FinraRow("LAB", "Standard BioTools Inc. Common", "NNM")]
    [one] = gather(filer, old, {9: ["Standard BioTools Inc."]})
    assert set(one.symbols) == {"TRLN", "LAB"}


def test_a_company_missing_from_the_ticker_list_is_found_in_the_name_index():
    rows = [FinraRow("QQQB", "Quiet Bio Inc. Common Stock", "NNM")]
    [one] = gather([], rows, {}, {"quiet bio": {55}})
    assert (one.cik, one.name) == (55, "Quiet Bio Inc.")
    [unsure] = gather([], rows, {}, {"quiet bio": {55, 56}})
    assert unsure.cik is None


def test_a_name_cut_inside_its_legal_ending_joins_its_company():
    filer = [SecRow(4, "Aimei Health Technology Co., Ltd.", "AFJK", "Nasdaq")]
    cut = [FinraRow("AFJKF", "Aimei Health Technology Co., L", "OTC")]
    assert len(gather(filer, cut)) == 1
    other = [FinraRow("AHTRF", "Aimei Health Technology Resear", "OTC")]
    assert len(gather(filer, other)) == 2


def test_order_of_input_does_not_change_the_result():
    assert gather(SEC, FINRA) == gather(SEC[::-1], FINRA[::-1])


def test_after_a_name_change_the_ticker_the_sec_lists_today_comes_first():
    """FINRA's file is up to two weeks old, so it still carries the ticker the company left."""
    filer = [SecRow(9, "Trillium Labs Inc", "TRLN", "Nasdaq")]
    old = [FinraRow("LAB", "Standard BioTools Inc. Common", "NNM")]
    [one] = gather(filer, old, {9: ["Standard BioTools Inc."]})
    assert (one.primary, one.exchange) == ("TRLN", "Nasdaq")


@pytest.mark.parametrize(
    ("code", "shown"),
    [("NNM", "Nasdaq"), ("SC", "Nasdaq"), ("AMEX", "NYSE American"), ("OTC", "OTC")],
)
def test_exchanges_are_named_the_same_way_whichever_file_they_came_from(code, shown):
    [one] = gather([], [FinraRow("QQQB", "Quiet Bio Inc. Common Stock", code)])
    assert one.exchange == shown


def test_when_the_sec_gives_no_exchange_finras_is_used_and_otherwise_it_is_missing():
    rows = [SecRow(1, "Quiet Bio Inc", "QQQB", None), SecRow(2, "Hushed Bio Inc", "HSHB", None)]
    quiet, hushed = sorted(
        gather(rows, [FinraRow("QQQB", "Quiet Bio Inc. Common Stock", "SC")]), key=lambda c: c.cik
    )
    assert (quiet.exchange, hushed.exchange) == ("Nasdaq", None)


def test_a_fund_is_not_a_company_whichever_file_says_so():
    sec = [SecRow(1, "Some Healthcare Opportunities Fund", "THQX", "NYSE")]
    finra = [
        FinraRow("THQX", "Some Healthcare Opportunities", "NYSE"),
        FinraRow("GNMX", "Global Z Funds Global Z Genomi", "NNM"),
    ]
    assert gather(sec, finra) == []


def test_a_company_remembers_whether_its_ticker_is_an_adr():
    rows = [FinraRow("AAAB", "Tall Bio plc American Deposita", "NNM"),
            FinraRow("QQQB", "Quiet Bio Inc. Common Stock", "NNM")]  # fmt: skip
    assert [(c.primary, c.adr) for c in gather([], rows)] == [("AAAB", True), ("QQQB", False)]


def test_a_company_knows_which_facts_came_from_finra():
    sec = [SecRow(1, "Listed Bio Inc", "LSTD", "Nasdaq"), SecRow(2, "Quiet Bio Inc", "QUIE", None)]
    rows = [FinraRow("LSTD", "Listed Bio Inc Common", "NNM"),
            FinraRow("LSTDF", "Listed Bio Inc", "OTC"),
            FinraRow("QUIE", "Quiet Bio Inc", "OTC"),
            FinraRow("ONLYF", "Only Finra Pharma", "OTC")]  # fmt: skip
    found = {c.primary: (c.finra_tickers, c.finra_exchange) for c in gather(sec, rows)}
    assert found == {
        "LSTD": (("LSTDF",), False), "QUIE": ((), True), "ONLYF": (("ONLYF",), True),
    }  # fmt: skip
