import json

import pytest

from s35.publish.check import PublishBlocked, check_public, require_clean

STATUS = {
    "schema": "source/v0",
    "source": "Treasury real yields",
    "state": "fresh",
    "as_of": "2026-12-22",
    "reason": None,
    "provenance": {
        "source": "US Treasury",
        "source_url": "https://home.treasury.gov/x",
        "period": "2026-12-22",
        "known_at": "2026-12-22T21:00:00Z",
        "fetched_at": "2026-12-23T09:00:00Z",
    },
    "rows": [{"date": "2026-12-22", "term": "10 YR", "percent": 2.86}],
}


def site(tmp_path, name="v0/sources/treasury_real_yields.json", body=STATUS):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")
    return tmp_path


def test_known_file_with_known_fields_passes(tmp_path):
    assert check_public(site(tmp_path)) == []


def test_unknown_file_blocks_publish(tmp_path):
    [found] = check_public(site(tmp_path, "v0/prices.json"))
    assert "v0/prices.json" in str(found)


def test_unknown_field_blocks_publish(tmp_path):
    assert check_public(site(tmp_path, body={**STATUS, "extra": 1}))


@pytest.mark.parametrize("planted", [{"close": 123.45}, {"pct_move": -0.031}])
def test_planted_price_or_percent_move_blocks_and_is_not_repeated(tmp_path, planted):
    row = {**STATUS["rows"][0], **planted}
    found = check_public(site(tmp_path, body={**STATUS, "rows": [row]}))
    assert found
    assert not any(str(value) in str(found) for value in planted.values())


def test_planted_secret_in_an_allowed_field_blocks(tmp_path):
    secret = "Zx9" * 8
    body = {**STATUS, "reason": f"failed with {secret}"}
    found = check_public(site(tmp_path, body=body), secrets=[secret])
    assert found
    assert secret not in str(found)


def test_credential_shaped_url_blocks(tmp_path):
    prov = {**STATUS["provenance"], "source_url": "https://x.test/?api_key=abc"}
    assert check_public(site(tmp_path, body={**STATUS, "provenance": prov}))


def test_broken_json_blocks(tmp_path):
    assert check_public(site(tmp_path, body="{"))


def test_empty_folder_blocks(tmp_path):
    assert check_public(tmp_path)


def test_require_clean_stops_the_job(tmp_path):
    with pytest.raises(PublishBlocked):
        require_clean(site(tmp_path, "v0/prices.json"))
