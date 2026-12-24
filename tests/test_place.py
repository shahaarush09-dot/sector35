import json
from datetime import date
from pathlib import Path

import pytest

from s35.universe.place import Facts, Override, place, read_overrides
from s35.universe.reading import read_text

# ruff: noqa: E501
BIOTECH = (
    "We are a clinical-stage biopharmaceutical company developing drug candidates for cancer. "
)
RULES = json.loads(Path("config/placement_rules.json").read_text("utf-8"))

# One plain-English description for each of the 37 addresses.
WORKED = {
    "A1": (
        "We are a global pharmaceutical company. We sell prescription medicines and our medicines "
        "treat patients in many disease areas. Phase 3 trials continue.",
        {"revenue": 50e9, "brands": 60, "sic": "2834"},
    ),
    "A2": (
        "We are a specialty pharmaceutical company with a sales force selling branded products for "
        "CNS disorders and dermatology, approved under 505(b)(2). Extended-release drugs.",
        {"revenue": 4e8, "brands": 5, "sic": "2834"},
    ),
    "A3": (
        "We make generic drugs and biosimilars, filed as abbreviated new drug applications. Our "
        "generic products are off-patent pharmaceuticals. The FDA approves each generic drug.",
        {"revenue": 3e9, "generics": 200, "brands": 5, "sic": "2834"},
    ),
    "A4": (
        "We are a commercial-stage biotechnology company. Net product sales of our approved product "
        "for a rare disease grew. We market our FDA-approved drug and have product candidates.",
        {"revenue": 9e8, "brands": 2, "sic": "2836"},
    ),
    "A5": (BIOTECH + "Our lead product candidate is in Phase 2.", {"sic": "2834", "trials": 4}),
    "A6": (
        BIOTECH + "Our gene therapy uses AAV vectors, and our CRISPR gene editing and cell therapy "
        "programs treat patients.",
        {"sic": "2836"},
    ),
    "A7": (
        "We are a clinical-stage techbio company. Our artificial intelligence and machine learning "
        "drug discovery platform finds drug candidates. Our AI-driven generative platform.",
        {"sic": "2834"},
    ),
    "A8": (
        "We sell animal health medicines to veterinarians for livestock and companion animals.",
        {},
    ),
    "B1": ("We sell reagents, mass spectrometry and chromatography laboratory instruments.", {}),
    "B2": ("We are a contract research organization offering clinical research services.", {}),
    "B3": ("We are a contract development and manufacturing organization, a CDMO, for drugs.", {}),
    "B4": ("Our genetic testing uses next-generation sequencing in a CLIA-certified lab.", {}),
    "B5": ("Our clinical laboratory services include routine testing and esoteric testing.", {}),
    "C1": ("Our transcatheter heart valves and stents treat structural heart disease.", {}),
    "C2": ("Our orthopedic implants include knee and hip replacement and spinal implants.", {}),
    "C3": ("Our robotic-assisted surgical robot platform and robotic surgery system.", {}),
    "C4": ("We make magnetic resonance and computed tomography medical imaging systems.", {}),
    "C5": ("Our continuous glucose monitor and insulin pump help diabetes management.", {}),
    "C6": ("We make dental products and clear aligners for dentists and orthodontists.", {}),
    "C7": ("We make syringes, needles, infusion pumps and wound care hospital supplies.", {}),
    "D1": ("We own and operate acute care hospitals with 5,000 licensed beds.", {}),
    "D2": ("We operate ambulatory surgery centers and outpatient imaging centers.", {}),
    "D3": ("We provide skilled nursing facilities, home health and hospice.", {}),
    "D4": ("We provide dialysis and behavioral health at outpatient mental health clinics.", {}),
    "D5": ("Our value-based care model takes capitated risk with primary care physicians.", {}),
    "D6": (
        "Our telehealth platform offers virtual care and an online pharmacy to subscribers.",
        {},
    ),
    "E1": (
        "We are a health benefits company in managed care with commercial health plans, "
        "administrative services only and health insurance products. Medical membership grew.",
        {"sic": "6324"},
    ),
    "E2": (
        "We run Medicaid health plans and Medicare Advantage plans for government-sponsored "
        "programs and health insurance marketplaces for dual-eligible members.",
        {"sic": "6324"},
    ),
    "E3": ("We are a pharmacy benefit manager, a PBM, and a specialty pharmacy.", {}),
    "E4": (
        "We administer health savings accounts and consumer-directed benefits for employers.",
        {},
    ),
    "F1": ("Our electronic health records software helps clinical workflow in hospitals.", {}),
    "F2": ("Our revenue cycle software handles claims processing and medical billing.", {}),
    "F3": ("We sell cloud software for the life sciences industry to pharmaceutical brands.", {}),
    "G1": (
        "We are a pharmaceutical distributor, with wholesale distribution of medical supplies.",
        {},
    ),
    "G2": (
        "We operate retail pharmacies and drugstores. Same-store prescriptions filled rose.",
        {},
    ),
    "G3": (
        "We are a real estate investment trust owning senior housing and medical office buildings.",
        {},
    ),
    "G4": ("We sell cannabis. We cultivate cannabis and run dispensaries. " * 4, {"sic": "2833"}),
}


def facts(text, **known):
    return Facts(text=read_text(text), **known)


def test_there_is_an_example_for_every_address():
    assert set(WORKED) == set(RULES["names"])


@pytest.mark.parametrize("address", sorted(WORKED))
def test_worked_example(address):
    text, known = WORKED[address]
    everyday = " Physicians and hospitals rely on us to care for patients."
    assert place(facts(text + everyday, **known)).address == address


def test_high_confidence_needs_something_besides_the_filing_itself():
    text = "Our transcatheter heart valves and stents treat structural heart disease. " * 3
    alone = place(facts(text, sic="3841"))
    assert alone.confidence == "review"
    backed = place(facts(text, sic="3841", committees={"Cardiovascular": 12}))
    assert backed.confidence == "high"
    assert any("Cardiovascular" in reason for reason in backed.reasons)


def test_independent_evidence_that_disagrees_keeps_it_in_review():
    text = "Our transcatheter heart valves and stents treat structural heart disease. " * 3
    v = place(facts(text, committees={"Dental": 12}))
    assert v.confidence == "review"


def test_healthcare_code_with_unrelated_business_is_excluded():
    v = place(
        facts("We mine bitcoin and own data centers. Hosting revenue grew. " * 20, sic="2834")
    )
    assert (v.address, v.confidence) == (None, "not healthcare")


def test_product_sales_line_is_twenty_five_million():
    text = "We are a biotechnology company. Net product sales grew. We market our approved product to patients. "
    assert place(facts(text, sic="2834", revenue=24e6, brands=1)).address == "A5"
    assert place(facts(text, sic="2834", revenue=26e6, brands=1)).address == "A4"


def test_partnership_revenue_does_not_make_a_biotech_commercial():
    text = BIOTECH + "Collaboration revenue and license revenue came from our partner. " * 4
    assert place(facts(text, sic="2834", revenue=90e6)).address == "A5"


def test_gene_method_beats_clinical_stage():
    text = BIOTECH + "Our gene therapy candidates use AAV. Gene therapy is one-time. CRISPR. "
    assert place(facts(text, sic="2836", revenue=0)).address == "A6"


def test_no_description_means_records_only_and_always_review():
    v = place(Facts(text=None, brands=30, trials=12))
    assert (v.address[0], v.confidence) == ("A", "review")
    assert place(Facts(text=None)).address is None


def test_a_drug_seller_with_one_gene_therapy_is_not_a_gene_therapy_company():
    text = (
        "We are a biotechnology company with approved medicines for patients. Net product sales "
        "of our approved product grew. We have one CRISPR gene therapy with a partner. "
    )
    assert place(facts(text, sic="2834", revenue=12e9, brands=9)).address == "A4"


def test_big_partnership_income_with_no_approval_is_still_clinical_stage():
    text = "We are a biopharmaceutical company with drug candidates for patients with cancer. " * 5
    assert place(facts(text, sic="2834", revenue=219e6)).address == "A5"


def test_a_healthcare_landlord_talks_mostly_about_property():
    lease = "We are a real estate investment trust. Tenants pay rent under each lease agreement. "
    text = (
        lease * 24 + "We own senior housing, medical office buildings and healthcare properties. "
    )
    reading = read_text(text)
    assert 8 <= reading.per_thousand < 12
    assert place(Facts(text=reading, sic="6798")).address == "G3"
    assert place(Facts(text=reading, sic="7372")).address is None


def test_text_alone_needs_a_strong_match_to_a_subsector():
    boats = "We paint boats and sheds for sailors, farmers and builders all over the coast. " * 4
    text = boats + "One patient liked it. "
    vague = text + "Our livestock paint. "
    assert 12 <= read_text(vague).per_thousand < 19
    assert place(facts(vague, text_only=True)).confidence == "not healthcare"
    assert place(facts(vague)).address == "A8"


def test_cost_of_goods_sold_proves_a_company_sells_something():
    text = "We are a biotechnology company with drug candidates for patients with cancer. " * 5
    assert place(facts(text, sic="2834", revenue=272e6, cost_of_sales=6e7)).address == "A4"
    assert place(facts(text, sic="2834", revenue=272e6, cost_of_sales=0.0)).address == "A5"


HEART = (
    "Our transcatheter heart valves and stents help patients with structural heart disease. " * 3
)


def test_override_beats_rule():
    fix = Override("C7", "Most revenue is hospital supplies", "2026-12-24", "Aarush")
    v = place(facts(HEART, committees={"Cardiovascular": 12}), fix)
    assert (v.address, v.confidence) == ("C7", "corrected")
    assert v.reasons[0] == "corrected by Aarush on 2026-12-24: Most revenue is hospital supplies"
    assert place(facts(HEART), None).address == "C1"


def test_override_can_take_a_company_out():
    v = place(facts(HEART), Override(None, "Sells car parts", "2026-12-24", "Aarush"))
    assert (v.address, v.confidence) == (None, "corrected")


def test_every_saved_override_has_a_reason_a_date_and_a_real_address():
    saved = read_overrides(Path("config/overrides.json"))
    for key, fix in saved.items():
        assert key.startswith(("cik:", "name:"))
        assert fix.address is None or fix.address in RULES["names"]
        assert fix.reason and fix.by and date.fromisoformat(fix.date)


def test_broad_company_under_20_percent_is_exposure_only():
    broad = HEART + "Most of our sales are steel beams, paint and engine parts for factories. " * 40
    assert read_text(broad).per_thousand < 12
    v = place(facts(broad, share=0.19, committees={"Cardiovascular": 9}))
    assert (v.address, v.confidence, v.share) == (None, "exposure only", 0.19)
    v = place(facts(broad, share=0.20, committees={"Cardiovascular": 9}))
    assert (v.address, v.share) == ("C1", 0.20)


def test_missing_segments_show_primary_only():
    v = place(facts(HEART))
    assert (v.address, v.share) == ("C1", None)


def test_specialty_and_biotech_too_close_to_call_goes_to_review():
    close = (
        "We are a pharmaceutical company with a sales force for our branded products in dermatology. "
        "We are also a commercial-stage company selling a rare disease drug to patients. "
        "Net product sales grew. "
    )
    text = read_text(close)
    low, high = sorted((text.scores["A2"], text.scores["A4"]))
    assert 0 < high < RULES["clear_lead"] * low
    v = place(Facts(text=text, sic="2834", revenue=9e8, brands=3))
    assert v.address in ("A2", "A4")
    assert v.confidence == "review"
    assert any("too close" in reason for reason in v.reasons)


def test_costs_equal_to_revenue_are_a_filing_slip_not_proof_of_sales():
    text = "We are a biotechnology company with drug candidates for patients with cancer. " * 5
    assert place(facts(text, sic="2834", revenue=39e6, cost_of_sales=39e6)).address == "A5"


def test_text_full_of_healthcare_counts_even_without_a_clear_subsector():
    text = "We help patients, doctors and hospitals. Our revenue cycle tools help clinicians. " * 3
    reading = read_text(text)
    assert reading.per_thousand > RULES["mostly_healthcare"]
    v = place(Facts(text=reading, text_only=True))
    assert (v.address, v.confidence) == ("F2", "review")


def test_phrases_match_whole_words_only():
    text = "Patients see consistent, persistent and existent care from doctors in hospitals. " * 5
    assert read_text(text).scores["C1"] == 0
    assert read_text(text + "We make stents.").scores["C1"] > 0


def test_a_side_business_in_healthcare_is_never_high_confidence():
    other = "We hold bitcoin and lend it to miners in many countries around the world every day. "
    text = other * 22 + "Our stents and heart valves treat patients with heart failure. " * 2
    reading = read_text(text)
    assert 4 <= reading.per_thousand < 12
    v = place(Facts(text=reading, committees={"Cardiovascular": 12}))
    assert (v.address, v.confidence) == ("C1", "review")


def test_drug_maker_for_a_disease_is_not_a_device_company():
    text = (
        "We are a biopharmaceutical company. Our antibody treats patients with low blood sugar. "
        "Patients wear a continuous glucose monitor, a cgm, in our phase 3 trial. "
        "Patient monitoring uses the glucose monitor and wearable devices. "
    )
    assert read_text(text).scores["C5"] > read_text(text).scores["drug"] + 4
    assert place(facts(text, sic="2834", trials=4)).address == "A5"
    monitor = place(facts(text, sic="2834", committees={"Clinical Chemistry": 9}))
    assert monitor.address == "C5"


def test_t_cells_alone_are_not_a_cell_therapy():
    text = BIOTECH + "Our antibody helps T cells attack tumors. T cells matter. " * 6
    assert place(facts(text, sic="2836")).address == "A5"
    engineered = BIOTECH + "Our CAR-T cell therapy uses engineered T cells. " * 6
    assert place(facts(engineered, sic="2836")).address == "A6"


def test_other_devices_needs_the_filing_to_agree_too():
    text = "Our genetic testing finds cancer in patients. Doctors collect the sample by endoscopy. "
    v = place(facts(text * 2, sic="3841", committees={"Ear, Nose, Throat": 4}))
    assert v.address == "C7"
    assert v.confidence == "review"


def test_no_reported_revenue_means_different_things_at_home_and_abroad():
    text = (
        "We are a biopharmaceutical company treating patients. Our approved product is new. "
        "Net product sales begin soon. Net product sales will grow. Net product sales matter. "
    )
    known = {"sic": "2834", "brands": 1, "revenue": None}
    assert place(facts(text, **known)).address == "A5"
    # Many foreign filers' totals aren't in the SEC's data, so an approval has to do.
    assert place(facts(text, **known, foreign=True)).address == "A4"


def test_a_service_company_needs_device_evidence_to_be_a_device_company():
    text = (
        "Our digital program helps patients. It uses remote monitoring, wearable devices, "
        "patient monitoring and glucose monitors. Employers offer telehealth and virtual care. "
    )
    assert place(facts(text, sic="7374")).address == "D6"
    assert place(facts(text, sic="3845")).address == "C5"
    assert place(facts(text, sic="7374", committees={"Clinical Chemistry": 5})).address == "C5"


def test_a_clinic_group_that_mentions_its_records_system_is_not_software():
    text = (
        "We run a network of doctors caring for patients. We use electronic health records and "
        "an ehr with interoperability. We offer oncology practices. "
    )
    assert place(facts(text, sic="8011")).address == "D4"
    assert place(facts(text, sic="7372")).address == "F1"


def test_home_medical_equipment_is_home_care():
    text = (
        "We provide home medical equipment, home respiratory therapy and wound care supplies to "
        "patients at home. "
    )
    assert place(facts(text, sic="8082")).address == "D3"


def test_a_fund_shows_the_field_but_not_the_group():
    near = (
        "Our spine implants, our stents and our heart valves help patients. Spinal implants and "
        "knee replacement are growing. "
    )
    v = place(facts(near * 2, sic="3841", funds=("IHI",)))
    assert v.confidence == "review"
    clear = "Our spinal implants, knee replacement and orthopedic trauma tools help patients. "
    assert place(facts(clear * 2, sic="3841", funds=("IHI",))).confidence == "high"


def test_says_when_healthcare_is_only_a_small_part():
    other = "We make pumps and motors for factories, ships, trains and mines all around the world. "
    text = other * 40 + "Our syringes, needles and vials help patients in hospitals. " * 2
    assert 4 <= read_text(text).per_thousand < 12
    v = place(facts(text, sic="3841"))
    assert v.confidence == "review"
    assert any("small part" in reason for reason in v.reasons)


def test_large_revenue_from_an_unclear_source_goes_to_review():
    text = BIOTECH + "Our antibody helps patients. "
    small = place(facts(text, sic="2836", revenue=5e6, trials=9))
    assert (small.address, small.confidence) == ("A5", "high")
    large = place(facts(text, sic="2836", revenue=113e6, trials=9))
    assert (large.address, large.confidence) == ("A5", "review")
    partnered = text + "Collaboration revenue came from our partner. "
    assert place(facts(partnered, sic="2836", revenue=113e6, trials=9)).confidence == "high"


def test_a_seller_whose_method_is_cell_therapy_goes_to_review():
    text = (
        "We are a commercial-stage company. Our approved product is an autologous CAR-T cell "
        "therapy with a lentiviral vector for patients. Net product sales grew. "
    )
    reading = read_text(text)
    assert reading.scores["A6"] > reading.scores["A4"]
    v = place(Facts(text=reading, sic="2836", revenue=75e6, brands=1))
    assert (v.address, v.confidence) == ("A4", "review")


def test_a_giant_drugmaker_is_large_pharma_even_with_a_big_side_business():
    pets = "Our animal health unit sells veterinary vaccines for livestock and companion animals. "
    text = "We sell prescription medicines to patients. Phase 3 trials continue. " + pets * 4
    assert read_text(text).scores["A8"] > read_text(text).scores["drug"]
    assert place(facts(text, sic="2834", revenue=65e9)).address == "A1"
    stray = {"Cardiovascular": 2}
    assert place(facts(text, sic="2834", revenue=65e9, committees=stray)).address == "A1"
    assert place(facts(text, sic="2834", revenue=5e9)).address == "A8"
    heart = "Our heart valves, stents and pacemakers help patients with heart failure. " * 3
    device = facts(heart, sic="2834", revenue=44e9, committees={"Cardiovascular": 90})
    assert place(device).address == "C1"


def test_one_stray_record_does_not_place_a_company_with_no_filing():
    assert place(Facts(text=None, brands=1)).address is None
    assert place(Facts(text=None, brands=2, trials=1)).address == "A4"


def test_a_foreign_drugmaker_with_many_brands_is_large_pharma():
    assert place(Facts(text=None, brands=48, generics=3)).address == "A1"
    assert place(Facts(text=None, brands=48, generics=400)).address == "A3"
    assert place(Facts(text=None, brands=12)).address == "A4"


def test_a_testing_lab_that_also_develops_a_drug_is_still_a_lab():
    text = (
        "Our genetic testing and molecular diagnostics help patients. We also have a drug "
        "candidate in a phase 1 trial, a phase 2 trial and a clinical-stage product candidate. "
        "An investigational new drug and an orphan drug need a new drug application. "
    ) * 3
    assert read_text(text).scores["drug"] > read_text(text).scores["B4"] + 8
    assert place(facts(text, sic="8071", revenue=323e6)).address == "B4"
    # Some drug developers carry a lab code. With no test revenue, it's the drug that counts.
    assert place(facts(text, sic="8071", trials=3)).address == "A5"


def test_foreign_sales_we_cannot_see_keep_a_biotech_in_review():
    text = BIOTECH + "Our antibody helps patients. "
    v = place(facts(text, sic="2834", trials=6, foreign=True, brands=1))
    assert (v.address, v.confidence) == ("A5", "review")
    assert place(facts(text, sic="2834", trials=6, foreign=True)).confidence == "high"


def test_every_placement_says_why():
    weak = place(facts("We help patients in hospitals. We make a disposable. " * 3))
    assert weak.confidence == "review"
    assert weak.reasons
    records = place(Facts(text=None, brands=9))
    assert "sells its own products" not in records.reasons
    assert "it holds its own drug approvals" in records.reasons


GROWER = (
    "We grow and sell cannabis. We operate dispensaries and cultivation sites in six states. "
    "Our dispensaries sell cannabis flower, and we cultivate cannabis indoors. "
) * 4


def test_cannabis_growers_and_retailers_have_their_own_subsector():
    v = place(facts(GROWER, sic="2833"))
    assert (v.address, v.confidence) == ("G4", "review")
    assert "cannabis" in v.reasons[0]


def test_a_grower_under_a_farming_code_is_treated_the_same():
    assert place(facts(GROWER, sic="0100", text_only=True)).address == "G4"


def test_a_drug_company_testing_cannabinoids_stays_a_drug_company():
    text = BIOTECH + (
        "Our product candidate is a cannabinoid, not cannabis. Cannabinoids and cbd were tested "
        "in a phase 1 trial and a phase 2 trial under an investigational new drug application. "
    )
    v = place(facts(text * 3, sic="2834", trials=4))
    assert v.address == "A5"


@pytest.mark.parametrize("code", ["6798", "7372", "5190", "2080"])
def test_landlords_software_and_suppliers_to_growers_stay_out(code):
    assert place(facts(GROWER, sic=code, text_only=True)).address is None


def test_selling_a_few_hemp_items_does_not_bring_a_company_in():
    text = "Our drinks contain hemp and cbd. Hemp drinks with thc sell well in stores. " * 4
    assert place(facts(text, sic="5990", text_only=True)).address is None


def test_override_still_beats_the_cannabis_rule():
    fix = Override("G2", "Mostly pharmacies", "2026-12-24", "Aarush")
    assert place(facts(GROWER, sic="2833"), fix).address == "G2"


def test_a_dispensary_owner_that_rarely_says_cannabis_still_counts():
    shops = "Our dispensary in Reno opened. Each dispensary has a loyal local following today. " * 6
    text = shops + "We sell cannabis. " + "Our staff and stores serve the wider community. " * 15
    reading = read_text(text)
    assert reading.cannabis >= 10
    assert place(Facts(text=reading, sic="2833")).address == "G4"


def test_a_psychedelics_developer_is_a_biotech_with_a_theme():
    text = BIOTECH + "We study psilocybin, a psychedelic, and mdma for patients with depression. "
    v = place(facts(text * 6, sic="2834", trials=4))
    assert (v.address, v.confidence, v.theme) == ("A5", "high", "psychedelics")


def test_a_passing_mention_or_another_field_gets_no_theme():
    once = BIOTECH * 6 + "Some rivals study psilocybin. "
    assert place(facts(once, sic="2834")).theme is None
    tools = "Our syringes and needles serve hospitals and patients. LSD labels are printed. " * 12
    v = place(facts(tools, sic="3841"))
    assert (v.address, v.theme) == ("C7", None)


def test_segment_share_is_ignored_for_a_clear_healthcare_company():
    """Its segments are called "Testing" and "Product", so names alone would read as 4%."""
    lab = (
        "We run genomic tests for patients. Our laboratory reports each patient's test results. "
        * 4
    )
    assert place(facts(lab, sic="8071", share=0.04)).confidence != "exposure only"


def test_a_segment_with_most_of_the_revenue_settles_the_device_group():
    mixed = (
        "We make dental implants, dental crowns, syringes and wound dressings for hospitals. " * 4
    )
    v = place(facts(mixed, sic="3841", segment_group="C7"))
    assert v.address == "C7"
    assert "most of its revenue" in " ".join(v.reasons)


def test_a_drugmaker_with_a_large_device_arm_follows_its_revenue():
    both = "Our catheters and stents treat cardiovascular disease and atrial fibrillation. " * 4
    devices = {"Cardiovascular": 60}
    v = place(facts(both, sic="2834", segment_group="drug", revenue=9e10, committees=devices))
    assert v.address == "A1"
    assert place(facts(both, sic="2834", revenue=9e10, committees=devices)).address == "C1"


def test_a_distributor_of_dental_goods_is_a_distributor():
    dental = "We sell dental and orthodontic products to dentists. " * 4
    v = place(facts(dental, sic="5047", segment_group="G1", committees={"Dental": 8}))
    assert v.address == "G1"
    assert place(facts(dental, sic="3843", segment_group="G1")).address == "C6"
