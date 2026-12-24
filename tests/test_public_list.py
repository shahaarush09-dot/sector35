import httpx
import pytest

from s35.http import SourceClient, SourceFailed
from s35.nightly_private import public_table


def site(status, body=None):
    reply = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    return SourceClient("our public site", min_interval_s=0, max_attempts=1, transport=reply)


def test_before_the_public_job_first_publishes_there_is_simply_no_list_yet():
    assert public_table("https://x.test", "companies", site(404)) is None
    assert (
        public_table("https://x.test", "companies", site(200, {"rows": [], "provenance": None}))
        is None
    )


def test_a_published_list_is_read():
    body = {"rows": [{"key": "cik:1"}], "provenance": {"source": "SEC"}}
    assert public_table("https://x.test/", "companies", site(200, body)) == [{"key": "cik:1"}]


def test_a_real_failure_is_still_a_failure():
    with pytest.raises(SourceFailed):
        public_table("https://x.test", "companies", site(500))
