import json
import zipfile

from s35.sources.sec import bulk_companies, name_index


def write_zip(path, members):
    with zipfile.ZipFile(path, "w") as z:
        for name, body in members.items():
            z.writestr(name, json.dumps(body))
    return path


def company(forms, **extra):
    recent = {
        "form": [f for f, _ in forms],
        "filingDate": [d for _, d in forms],
        "accessionNumber": [f"acc-{i}" for i in range(len(forms))],
        "primaryDocument": [f"doc{i}.htm" for i in range(len(forms))],
    }
    base = {
        "name": "ACME BIO INC", "sic": "2836", "sicDescription": "Biological Products",
        "formerNames": [{"name": "OLD ACME INC"}], "stateOfIncorporation": "DE",
        "filings": {"recent": recent, "files": []},
    }  # fmt: skip
    return base | extra


def test_reads_only_the_companies_asked_for(tmp_path):
    path = write_zip(
        tmp_path / "s.zip",
        {
            "CIK0000000001.json": company([("8-K", "2026-12-01"), ("10-K", "2026-03-01")]),
            "CIK0000000002.json": company([]),
        },
    )
    frame = bulk_companies(path, {1, 99})
    [row] = frame.to_dicts()
    assert (row["cik"], row["sic"], row["former_names"]) == (1, "2836", ["OLD ACME INC"])
    assert (row["annual_form"], row["annual_filed"].isoformat()) == ("10-K", "2026-03-01")
    assert row["annual_url"].endswith("/data/1/acc1/doc1.htm")
    assert row["last_filed"].isoformat() == "2026-12-01"


def test_a_company_that_never_filed_a_yearly_report_has_none(tmp_path):
    path = write_zip(tmp_path / "s.zip", {"CIK0000000001.json": company([("F-6", "2026-01-05")])})
    [row] = bulk_companies(path, {1}).to_dicts()
    assert row["annual_form"] is None
    assert row["annual_url"] is None


def test_missing_industry_code_is_missing_not_blank(tmp_path):
    path = write_zip(tmp_path / "s.zip", {"CIK0000000001.json": company([], sic="")})
    assert bulk_companies(path, {1})["sic"].to_list() == [None]


def test_name_index_groups_every_number_under_one_plain_name():
    text = "ROCHE HOLDING AG:0000000001:\nRoche Holding Ltd:0000000002:\nA:B INC:0000000003:\n\n"
    index = name_index(text)
    assert index["roche holdings"] == {1, 2}
    assert index["a b"] == {3}
