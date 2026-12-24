import io
import json
import zipfile
from datetime import date

import httpx
import pytest

from s35.http import SourceClient, SourceFailed
from s35.sources import fda
from s35.sources.bulk import download
from s35.sources.fda import applicants, grouped
from s35.sources.finra import latest_short_interest, parse_short_interest
from s35.sources.funds import parse_holdings

HEAD = (
    '"accountingYearMonthNumber"|"symbolCode"|"issueName"|"marketClassCode"'
    '|"currentShortPositionQuantity"|"settlementDate"\n'
)


def client(handler):
    return SourceClient("t", 0, transport=httpx.MockTransport(handler), sleep=lambda _: None)


def test_reads_finra_symbols():
    rows = parse_short_interest(HEAD + '"20261130"|"A"|"Agilent"|"NYSE"|"5"|"2026-11-30"\n')
    assert rows == [("A", "Agilent", "NYSE")]


def test_finra_changing_its_columns_is_an_error():
    with pytest.raises(ValueError, match="columns"):
        parse_short_interest('"symbol"|"name"\n"A"|"Agilent"\n')


def test_uses_the_newest_settlement_date_that_is_published():
    def handler(request):
        if "partitions" in request.url.path:
            days = [{"partitions": [d]} for d in ("2026-11-30", "2026-12-15", "2026-11-13")]
            return httpx.Response(200, json={"availablePartitions": days})
        if "20261215" in request.url.path:
            return httpx.Response(403)
        return httpx.Response(200, text=HEAD + '"1"|"A"|"Agilent"|"NYSE"|"5"|"2026-11-30"\n')

    day, rows, url = latest_short_interest(client(handler))
    assert (day, len(rows)) == (date(2026, 11, 30), 1)
    assert url.endswith("shrt20261130.csv")


@pytest.mark.parametrize("block", [7, 50, 1 << 24])
def test_counts_fda_applicants(tmp_path, monkeypatch, block):
    monkeypatch.setattr(fda, "BLOCK", block)
    path = tmp_path / "f.zip"
    with zipfile.ZipFile(path, "w") as z:
        rows = [{"applicant": "Acme"}, {"applicant": 'A "B"'}, {"applicant": "Acme"}]
        rows += [{"applicant": ""}, {"note": "applicant: Nobody"}, {}]
        z.writestr("f.json", json.dumps({"results": rows}, indent=2))
    assert applicants(path, "applicant") == {"Acme": 2, 'A "B"': 1}


def test_fda_changing_its_layout_is_an_error_not_an_empty_list(tmp_path):
    path = tmp_path / "f.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("f.json", json.dumps({"results": [{"applicant": "Acme"}]}))
    with pytest.raises(ValueError, match="layout"):
        applicants(path, "applicant")


FUND = """<edgarSubmission xmlns="http://www.sec.gov/edgar/nport"><formData><genInfo>
<repPdDate>2026-09-30</repPdDate></genInfo><invstOrSecs>
<invstOrSec><name>Acme Bio Inc</name><assetCat>EC</assetCat></invstOrSec>
<invstOrSec><name>Cash Fund</name><assetCat>STIV</assetCat></invstOrSec>
<invstOrSec><name>N/A</name><assetCat>EC</assetCat></invstOrSec>
</invstOrSecs></formData></edgarSubmission>"""


def test_fund_holdings_keep_stocks_only():
    assert parse_holdings(FUND.encode()) == (date(2026, 9, 30), {"Acme Bio Inc"})


def test_download_never_leaves_a_half_file(tmp_path):
    target = tmp_path / "big.zip"
    body = io.BytesIO(b"PKshort").getvalue()

    def short(_):
        return httpx.Response(200, headers={"content-length": "99"}, stream=httpx.ByteStream(body))

    with pytest.raises(SourceFailed):
        download("t", "https://x.test/a.zip", target, transport=httpx.MockTransport(short))
    assert not target.exists()

    def whole(_):
        return httpx.Response(200, content=body)

    download("t", "https://x.test/a.zip", target, transport=httpx.MockTransport(whole))
    assert target.read_bytes() == body


def test_groups_fda_records_by_specialty(tmp_path):
    path = tmp_path / "f.zip"
    rows = [
        {"committee": "Dental", "applicant": "Acme"},
        {"committee": "Dental", "applicant": "Acme"},
        {"committee": "Radiology", "applicant": "Bolt"},
    ]
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("f.json", json.dumps({"results": rows}, indent=2))
    assert grouped(path, "applicant", "committee") == {
        "Acme": {"Dental": 2},
        "Bolt": {"Radiology": 1},
    }
    rows.append({"applicant": "No committee"})
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("f.json", json.dumps({"results": rows}, indent=2))
    with pytest.raises(ValueError, match="layout"):
        grouped(path, "applicant", "committee")
