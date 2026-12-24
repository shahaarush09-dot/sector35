from s35.universe.evidence import Match, Records, judge, match_names
from s35.universe.gather import Company


def company(name="Acme Bio Inc", cik=1, primary="ACME"):
    return Company(name, cik, primary, (primary,), "Nasdaq")


def verdict(c=None, sic=None, former=(), **records):
    c = c or company()
    return judge([c], {c.cik: sic}, {c.cik: list(former)}, Records(**records))[0]


def test_core_industry_code_makes_a_candidate_but_not_a_certain_one():
    v = verdict(company("Plain Name Inc"), "2834")
    assert (v.status, [s.kind for s in v.signals]) == ("likely", ["industry code"])


def test_two_independent_signals_confirm():
    v = verdict(sic="2836", trials={"Acme Bio, Inc.": 4})
    assert v.status == "confirmed"
    assert {s.kind for s in v.signals} == {"industry code", "trial sponsor"}
    assert "4" in next(s.detail for s in v.signals if s.kind == "trial sponsor")


def test_healthcare_company_under_an_odd_code_is_found():
    v = verdict(sic="3990", funds={"Health Fund": {"Acme Bio Inc"}}, trials={"ACME BIO": 1})
    assert v.status == "confirmed"


def test_a_check_code_alone_is_not_enough():
    assert verdict(company("Plain Software Inc"), "7372").status == "no"


def test_a_big_outsider_with_fda_records_only_goes_to_review():
    v = verdict(company("Generic Conglomerate Co"), "3990", devices={"Generic Conglomerate Co": 9})
    assert v.status == "review"


def test_a_healthcare_word_in_the_name_is_weak():
    assert verdict(company("Healthy Snacks Therapeutics Inc"), "2050").status == "review"
    assert verdict(company("Roche Pharma Ltd", None), None).status == "review"


def test_blank_check_company_waits_for_its_merger():
    assert verdict(company("Health Acquisition Corp"), "6770").status == "blank check"


def test_blank_check_company_that_finished_its_merger_is_judged_on_its_records():
    v = verdict(company("Merged Therapeutics Inc"), "6770", trials={"Merged Therapeutics": 3})
    assert v.status == "likely"
    held = {"Health Fund": {"Merged Therapeutics Inc"}}
    v = verdict(company("Merged Therapeutics Inc"), "6770", trials={"Merged Therapeutics": 3},
                funds=held)  # fmt: skip
    assert v.status == "confirmed"


def test_foreign_company_with_no_industry_code_needs_drug_or_trial_records():
    galderma = company("Galderma AG", None, "GALDY")
    pharma = company("Ono Pharma Co Ltd", None, "OPHLF")
    assert verdict(pharma, None, trials={"Ono Pharma": 1}).status == "likely"
    assert verdict(galderma, None, trials={"Galderma": 12}).status == "likely"
    assert verdict(galderma, None, trials={"Galderma": 2}).status == "review"
    assert verdict(galderma, None, trials={"Galderma": 2}, drugs={"Galderma": 3}).status == "likely"


def test_adr_filing_code_says_nothing_about_the_business():
    shionogi = company("Shionogi & Co Ltd", 5, "SGIOY")
    v = verdict(shionogi, "8880", trials={"Shionogi": 12}, drugs={"Shionogi": 11})
    assert v.status == "likely"


def test_shortened_name_never_pulls_in_an_unrelated_company():
    impax = company("Impax Group Plc", None, "IPXAF")
    v = verdict(impax, None, drugs={"IMPAX LABS": 157}, devices={"Impax Laboratories": 1})
    # With no industry code to check against, a person decides.
    assert (v.status, [s.kind for s in v.signals]) == ("review", ["possible match"])
    array = company("Array Technologies, Inc.", 6, "ARRY")
    assert verdict(array, "3674", drugs={"ARRAY BIOPHARMA": 2}).status == "no"


def test_a_past_name_counts_only_if_the_company_is_still_in_healthcare():
    held = {"Health Fund": {"Sonnet Therapeutics Inc"}}
    crypto = company("Hyperliquid Strategies Inc", 7, "PURR")
    assert verdict(crypto, "6199", ["Sonnet Therapeutics Inc"], funds=held).status == "no"


def test_foreign_device_maker_with_many_clearances_is_likely():
    coloplast = company("Coloplast AS", None, "CLPBY")
    assert verdict(coloplast, None, devices={"Coloplast": 234}).status == "likely"
    assert verdict(coloplast, None, devices={"Coloplast": 3}).status == "review"


def test_a_healthcare_fund_vouches_for_a_foreign_company_with_a_short_name():
    roche = company("Roche Holdings AG", None, "RHHBY")
    funds = {"Health Fund": {"Roche Holding AG"}}
    v = verdict(roche, None, funds=funds, drugs={"ROCHE": 48})
    assert (v.status, "possible match" in {s.kind for s in v.signals}) == ("confirmed", False)


def test_a_fund_holding_never_picks_a_namesake():
    wrong = company("Otsuka Corp", None, "OSUKF")
    right = company("Otsuka Holdings Co. Ltd", None, "OTSKY")
    funds = {"Health Fund": {"Otsuka Holdings Co., Ltd."}}
    assert verdict(wrong, None, funds=funds).status == "no"
    assert verdict(right, None, funds=funds).status == "likely"


def test_a_company_name_cut_at_thirty_letters_still_matches():
    cut = company("HANGZHOU TIGERMED CONSULTING C", None, "HTMDF")
    funds = {"Health Fund": {"Hangzhou Tigermed Consulting Co., Ltd"}}
    assert verdict(cut, None, funds=funds).status == "likely"


def test_finance_firm_held_by_one_fund_is_a_leftover_from_a_merger():
    tpg = company("TPG Inc.", 9, "TPG")
    one = {"Fund A": {"TPG Inc"}}
    assert verdict(tpg, "6282", funds=one).status == "review"
    corvel = company("CorVel Corp", 10, "CRVL")
    two = {"Fund A": {"CorVel Corp"}, "Fund B": {"CorVel Corp"}}
    assert verdict(corvel, "6411", funds=two).status == "likely"


def test_software_company_with_a_stray_device_record_goes_to_review():
    box = company("Box Inc", 11, "BOX")
    assert verdict(box, "7372", devices={"BOX INC": 1}).status == "review"


def test_consumer_giant_with_many_fda_records_still_goes_to_review():
    giant = company("Procter & Gamble Co", 8, "PG")
    v = verdict(giant, "2840", drugs={"Procter & Gamble": 3}, devices={"Procter & Gamble": 34})
    assert v.status == "review"


def test_a_former_name_still_matches():
    v = verdict(company("Newname Inc"), "2834", former=["Oldname Therapeutics Inc"],
                trials={"Oldname Therapeutics": 2})  # fmt: skip
    assert v.status == "confirmed"


def test_shortened_names_match_only_when_one_company_fits():
    one = [company("Hikma Pharmaceuticals PLC", 1, "HKMPF")]
    assert match_names(["HIKMA"], one, {}) == {"HIKMA": Match(one[0], exact=False)}
    two = [*one, company("Hikma Medical Holdings Inc", 2, "HMH")]
    assert match_names(["HIKMA"], two, {}) == {}


def test_a_name_cut_at_thirty_letters_still_matches():
    kestra = company("KESTRA MEDICAL TECHNOLOGIES, LTD.", 3, "KMTS")
    assert match_names(["Kestra Medical Technologies In"], [kestra], {})
    assert match_names(["Kestra Medical Technologies Internat"], [kestra], {}) == {}


def test_a_short_or_generic_word_never_matches_by_core():
    others = [company("Bio Holdings Inc", 1, "BIOH"), company("Apex Medical Corp", 2, "APEX")]
    assert match_names(["BIO", "APEX LABS"], others, {}) == {}
    assert match_names(["APEX MEDICAL"], others, {})["APEX MEDICAL"].company.primary == "APEX"


def test_a_unit_named_after_its_parent_belongs_to_it():
    roche = Company("Roche Holdings AG", None, "RHHBY", ("RHHBY",), "OTC")
    astellas = Company("Astellas Pharma Inc", None, "ALPMY", ("ALPMY",), "OTC")
    gilead = Company("Gilead Sciences, Inc.", 1, "GILD", ("GILD",), "Nasdaq")
    pfizer = Company("PFIZER INC", 2, "PFE", ("PFE",), "NYSE")
    names = {
        "Astellas Pharma Global Development, Inc.": astellas,
        "Kite, A Gilead Company": gilead,
        "Seagen, a wholly owned subsidiary of Pfizer": pfizer,
        "Hoffmann-La Roche": roche,
        "Genentech, Inc.": roche,
    }
    found = match_names(names, [roche, astellas, gilead, pfizer], {})
    assert {name: match.company for name, match in found.items()} == names
    assert not any(match.exact for match in found.values())


def test_a_longer_name_with_its_own_words_is_a_different_company():
    sun = Company("Summit Therapeutics Inc", 1, "SMMT", ("SMMT",), "Nasdaq")
    assert match_names(["Summit Orthopedic Surgeons", "Summit Biolabs"], [sun], {}) == {}
