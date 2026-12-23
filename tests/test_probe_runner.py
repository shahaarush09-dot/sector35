import json
import time
from threading import Lock

import httpx

from s35.http import BlockedBySource, SourceClient
from s35.probes import catalog
from s35.probes.base import Finding, Probe, run_all
from s35.settings import Settings

NONE = Settings({})


def probe(name, call, host="a.test", needs=()):
    return Probe(source=name, host=host, terms_url="https://a.test/terms", call=call, needs=needs)


def ok(_settings):
    return Finding(rows=1, as_of="2026-12-22", note="fine")


def test_one_probe_crash_does_not_stop_others():
    def crash(_settings):
        raise RuntimeError("key=SECRETVALUE")

    results = run_all([probe("bad", crash), probe("good", ok)], NONE, deadline_s=5)
    assert [(r.source, r.verdict) for r in results] == [("bad", "rejected"), ("good", "working")]
    assert "SECRETVALUE" not in results[0].model_dump_json()


def test_a_refusal_is_rejected_with_its_reason():
    def refuse(_settings):
        raise BlockedBySource("x refused with 403: https://a.test/")

    [result] = run_all([probe("x", refuse)], NONE, deadline_s=5)
    assert result.verdict == "rejected"
    assert "403" in result.note


def test_probe_over_deadline_reported_not_hung():
    started = time.monotonic()
    results = run_all(
        [probe("slow", lambda _s: time.sleep(30)), probe("fast", ok, host="b.test")],
        NONE,
        deadline_s=0.3,
    )
    assert time.monotonic() - started < 3
    assert [(r.source, r.verdict) for r in results] == [("slow", "untested"), ("fast", "working")]


def test_same_host_never_parallel():
    lock, active, peak = Lock(), {"a": 0, "b": 0}, {"a": 0, "b": 0}

    def busy(host):
        def call(_settings):
            with lock:
                active[host] += 1
                peak[host] = max(peak[host], active[host])
            time.sleep(0.05)
            with lock:
                active[host] -= 1
            return ok(None)

        return call

    run_all([probe(f"{h}{i}", busy(h), host=h) for i in range(4) for h in "ab"], NONE, 10)
    assert peak == {"a": 1, "b": 1}


def test_missing_key_is_untested_not_rejected_and_names_the_key():
    [result] = run_all([probe("x", ok, needs=("BLS_API_KEY",))], NONE, deadline_s=5)
    assert result.verdict == "untested"
    assert "BLS_API_KEY" in result.note


def test_price_probe_result_contains_no_price_values():
    body = {"resultsCount": 1, "results": [{"T": "XLV", "c": 123.45, "o": 122.11, "v": 9876543}]}
    client = SourceClient(
        "massive", 0, transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=body))
    )
    finding = catalog.massive_grouped(client, "k", "2026-12-22", include_otc=False)
    assert finding.rows == 1
    for value in ("123.45", "122.11", "9876543"):
        assert value not in json.dumps(finding.model_dump())


def test_every_catalog_entry_has_a_terms_link_and_a_unique_name():
    probes = catalog.all_probes()
    names = [p.source for p in probes]
    assert len(names) == len(set(names))
    assert all(p.terms_url.startswith("https://") for p in probes)
