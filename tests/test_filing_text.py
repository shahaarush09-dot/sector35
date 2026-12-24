import httpx

from s35.http import SourceClient
from s35.sources.filing_text import reader


def client(handler):
    return SourceClient("t", 0, transport=httpx.MockTransport(handler), sleep=lambda _: None)


def test_each_filing_is_fetched_once_and_read_as_plain_text(tmp_path):
    asked = []

    def handler(request):
        asked.append(request.url.path)
        page = "<html><p>Company&nbsp;Common Stock</p></html>"
        return httpx.Response(200, html=page)

    read = reader(client(handler), tmp_path)
    assert read("https://www.sec.gov/a.htm") == "Company Common Stock"
    assert reader(client(handler), tmp_path)("https://www.sec.gov/a.htm") == "Company Common Stock"
    assert asked == ["/a.htm"]


def test_a_filing_that_cannot_be_read_is_unknown_and_tried_again_later(tmp_path):
    read = reader(client(lambda request: httpx.Response(404)), tmp_path)
    assert read("https://www.sec.gov/a.htm") is None
    assert not list(tmp_path.iterdir())
