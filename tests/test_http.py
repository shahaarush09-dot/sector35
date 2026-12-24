from datetime import UTC, datetime

import httpx
import pytest

from s35.http import BadPayload, BlockedBySource, SourceClient, SourceFailed


class FakeClock:
    def __init__(self):
        self.now = 1000.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def make(responses, *, min_interval_s=0.0, clock=None):
    """A real client over a scripted transport. Returns it with the list of requests it sent."""
    sent: list[httpx.Request] = []
    script = iter(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        item = next(script)
        if isinstance(item, Exception):
            raise item
        return item

    clock = clock or FakeClock()
    client = SourceClient(
        "test",
        min_interval_s=min_interval_s,
        transport=httpx.MockTransport(handler),
        monotonic=clock.time,
        sleep=clock.sleep,
    )
    return client, sent, clock


def test_good_json_comes_back_with_its_origin():
    client, sent, _ = make([httpx.Response(200, json={"a": 1})])
    got = client.get("https://x.test/a", params={"q": "1"}, expect="json")
    assert got.json() == {"a": 1}
    assert got.source_url == "https://x.test/a?q=1"
    assert got.fetched_at.tzinfo is not None
    assert abs((datetime.now(UTC) - got.fetched_at).total_seconds()) < 60
    assert "sector35" in sent[0].headers["user-agent"]


@pytest.mark.parametrize("status", [401, 403])
def test_403_raises_blocked_and_is_never_retried(status):
    client, sent, _ = make([httpx.Response(status)] * 4)
    with pytest.raises(BlockedBySource):
        client.get("https://x.test/a", expect="json")
    assert len(sent) == 1


def test_404_is_not_retried():
    client, sent, _ = make([httpx.Response(404)] * 4)
    with pytest.raises(SourceFailed):
        client.get("https://x.test/a", expect="json")
    assert len(sent) == 1


def test_429_honors_retry_after():
    client, sent, clock = make(
        [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=[1])]
    )
    assert client.get("https://x.test/a", expect="json").json() == [1]
    assert len(sent) == 2
    assert clock.sleeps == [7]


def test_very_long_retry_after_fails_instead_of_hanging():
    client, sent, _ = make([httpx.Response(429, headers={"Retry-After": "86400"})] * 4)
    with pytest.raises(SourceFailed):
        client.get("https://x.test/a", expect="json")
    assert len(sent) == 1


def test_500_retries_then_fails():
    client, sent, _ = make([httpx.Response(500)] * 9)
    with pytest.raises(SourceFailed):
        client.get("https://x.test/a", expect="json")
    assert len(sent) == 4


def test_dropped_connection_is_retried():
    client, sent, _ = make([httpx.ConnectError("boom"), httpx.Response(200, json=[1])])
    client.get("https://x.test/a", expect="json")
    assert len(sent) == 2


HTML = b"<!DOCTYPE html><html><body>Down for maintenance</body></html>"


@pytest.mark.parametrize("expect", ["json", "csv", "text", "zip"])
def test_200_with_html_when_data_expected_is_bad_payload(expect):
    client, _, _ = make([httpx.Response(200, content=HTML)])
    with pytest.raises(BadPayload):
        client.get("https://x.test/a", expect=expect)


@pytest.mark.parametrize("body", [b"", b"  \r\n "])
def test_200_empty_body_is_bad_payload(body):
    client, _, _ = make([httpx.Response(200, content=body)])
    with pytest.raises(BadPayload):
        client.get("https://x.test/a", expect="csv")


@pytest.mark.parametrize("param", ["api_key", "apiKey", "registrationkey", "token"])
def test_api_key_never_in_source_url_or_exception_text(param):
    client, _, _ = make([httpx.Response(200, json=[1]), httpx.Response(404)])
    params = {param: "SECRETVALUE", "q": "1"}
    assert client.get("https://x.test/a", params=params, expect="json").source_url.endswith("?q=1")
    with pytest.raises(SourceFailed) as err:
        client.get("https://x.test/a", params=params, expect="json")
    assert "SECRETVALUE" not in str(err.value)


def test_network_error_text_hides_the_key_and_its_cause():
    client, _, _ = make([httpx.ConnectError("https://x.test/?api_key=SECRETVALUE")] * 4)
    with pytest.raises(SourceFailed) as err:
        client.get("https://x.test/a", params={"api_key": "SECRETVALUE"}, expect="json")
    assert "SECRETVALUE" not in str(err.value)
    assert err.value.__cause__ is None
    assert err.value.__suppress_context__


def test_min_interval_enforced_per_source():
    client, _, clock = make([httpx.Response(200, json=[1])] * 3, min_interval_s=12)
    for _ in range(3):
        client.get("https://x.test/a", expect="json")
    assert clock.sleeps == [12, 12]


def test_a_web_page_is_fine_only_when_a_page_was_asked_for():
    client, _, _ = make([httpx.Response(200, content=HTML), httpx.Response(200, content=b"a,b")])
    assert "maintenance" in client.get("https://x.test/a", expect="html").text()
    with pytest.raises(BadPayload):
        client.get("https://x.test/a", expect="html")


def test_json_requests_ask_for_json():
    client, sent, _ = make([httpx.Response(200, json=[1])])
    client.get("https://x.test/a", expect="json")
    assert sent[0].headers["accept"] == "application/json"


def test_a_filing_with_an_xml_line_before_the_page_is_still_a_web_page():
    page = b"<?xml version='1.0'?>\n<!-- by a tool -->\n<html><body>Item 1</body></html>"
    client = SourceClient(
        "t", 0, transport=httpx.MockTransport(lambda _: httpx.Response(200, content=page))
    )
    assert "Item 1" in client.get("https://x.test/a", expect="html").text()
