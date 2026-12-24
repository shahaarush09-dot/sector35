import json

import httpx

from s35.http import SourceClient
from s35.sources.subsidiaries import collect, exhibit_url, listed_names, owners
from s35.universe.evidence import Match, Records, judge, match_names
from s35.universe.gather import Company

INDEX = """<table><tr><td>1</td><td>10-K</td><td><a href="/Archives/x/main.htm">main.htm</a></td>
<td>10-K</td></tr><tr class="evenRow"><td>4</td><td>EX-21.1</td>
<td><a href="/Archives/x/subs.htm">subs.htm</a></td><td>EX-21.1</td></tr></table>"""
LIST = """<p>Subsidiaries of Parent Corp</p><table><tr><td>Name</td><td>Jurisdiction</td></tr>
<tr><td>Altor BioScience, LLC</td><td>Delaware</td></tr>
<tr><td>Janssen Research &amp; Development, LLC (1)</td><td>New Jersey</td></tr></table>"""
PARENT = Company("Parent Corp", 1, "PRNT", ("PRNT",), "NYSE")
OTHER = Company("Other Corp", 2, "OTHR", ("OTHR",), "NYSE")


def test_finds_the_subsidiary_list_by_its_type_not_its_file_name():
    assert exhibit_url(INDEX, "10-K") == "https://www.sec.gov/Archives/x/subs.htm"
    assert exhibit_url(INDEX, "20-F") is None  # Foreign filers use exhibit 8
    assert exhibit_url(INDEX.replace("EX-21.1", "EX-8.1"), "20-F")


def test_reads_names_out_of_a_table():
    names = listed_names(LIST)
    assert "altor bioscience" in names
    assert "janssen research and development" in names


def test_subsidiary_sponsor_maps_to_parent():
    owned = owners({1: ["altor bioscience"], 2: ["something else"]})
    found = match_names(["Altor BioScience"], [PARENT, OTHER], {}, owned)
    assert found == {"Altor BioScience": Match(PARENT, exact=False)}
    records = Records(trials={"Altor BioScience": 7}, owned=owned)
    verdict = judge([PARENT], {1: "2836"}, {}, records)[0]
    assert verdict.status == "confirmed"
    assert "7" in next(s.detail for s in verdict.signals if s.kind == "trial sponsor")


def test_a_name_two_parents_list_belongs_to_neither():
    assert owners({1: ["shared venture"], 2: ["shared venture"]}) == {}


def test_a_company_with_its_own_shares_is_not_given_to_its_old_parent():
    owned = owners({1: ["other"]})
    assert match_names(["Other Corp"], [PARENT, OTHER], {}, owned)["Other Corp"].company == OTHER


def test_short_or_plain_words_never_link():
    assert owners({1: ["delaware", "name", "inc", "pharma", "medical", "abc"]}) == {}


def test_collect_saves_each_list_once_and_says_when_there_is_none(tmp_path):
    asked = []

    def handler(request):
        asked.append(request.url.path)
        if request.url.path.endswith("-index.htm"):
            body = INDEX if "/1/" in request.url.path else INDEX.replace("EX-21.1", "EX-99")
            return httpx.Response(200, text="<html>" + body)
        return httpx.Response(200, text="<html>" + LIST)

    client = SourceClient("t", 0, transport=httpx.MockTransport(handler), sleep=lambda _: None)
    base = "https://www.sec.gov/Archives/edgar/data"
    rows = [
        {"cik": n, "annual_form": "10-K", "annual_url": f"{base}/{n}/00000000012600000{n}/a.htm"}
        for n in (1, 2)
    ]
    assert collect(rows, tmp_path, client) == {"kept": 0, "new": 1, "none": 1, "failed": 0}
    assert any(path.endswith("0000000001-26-000001-index.htm") for path in asked)
    saved = json.loads((tmp_path / "1.json").read_text("utf-8"))
    assert saved["url"].endswith("subs.htm")
    assert "altor bioscience" in saved["names"]
    count = len(asked)
    assert collect(rows, tmp_path, client)["kept"] == 2
    assert len(asked) == count
