import json
import os

from s35.universe.place import Facts, place
from s35.universe.reading import read_all, read_text

HEART = "Our transcatheter heart valves and stents help patients with structural heart disease. "
MINING = "We mine bitcoin and own data centers. Hosting revenue grew. "


def save(folder, cik, text):
    folder.mkdir(exist_ok=True)
    body = {"cik": cik, "text": text, "url": f"https://x/{cik}", "filed": "2026-02-01"}
    path = folder / f"{cik}.json"
    path.write_text(json.dumps({**body, "how": "business section"}), "utf-8")
    return path


def test_text_with_almost_no_healthcare_is_counted_but_not_scored():
    text = read_text(MINING * 50 + HEART)
    assert text.per_thousand < 4
    assert not any(text.scores.values())
    assert place(Facts(text=text, funds=("XLV",))).confidence == "not healthcare"


def test_reads_every_file_with_its_link_and_date(tmp_path):
    save(tmp_path / "b", 1, HEART)
    save(tmp_path / "b", 2, MINING)
    got = read_all(tmp_path / "b", tmp_path / "saved.json", workers=1)
    assert set(got) == {1, 2}
    text, url, filed = got[1]
    assert (text, url, filed) == (read_text(HEART), "https://x/1", "2026-02-01")


def test_a_saved_reading_is_the_same_and_only_new_files_are_read(tmp_path, monkeypatch):
    folder, saved = tmp_path / "b", tmp_path / "saved.json"
    path = save(folder, 1, HEART)
    save(folder, 2, MINING)
    first = read_all(folder, saved, workers=1)

    opened = []
    import s35.universe.reading as reading

    real = reading.read_file
    monkeypatch.setattr(reading, "read_file", lambda p: opened.append(p.name) or real(p))
    assert read_all(folder, saved, workers=1) == first
    assert opened == []

    path.write_text(path.read_text("utf-8").replace("stents", "bitcoin"), "utf-8")
    os.utime(path, (1, 1))
    assert read_all(folder, saved, workers=1)[1] != first[1]
    assert opened == ["1.json"]


def test_changed_rules_throw_the_saved_readings_away(tmp_path, monkeypatch):
    folder, saved = tmp_path / "b", tmp_path / "saved.json"
    save(folder, 1, HEART)
    read_all(folder, saved, workers=1)
    import s35.universe.reading as reading

    monkeypatch.setattr(reading, "fingerprint", lambda: "other rules")
    opened = []
    real = reading.read_file
    monkeypatch.setattr(reading, "read_file", lambda p: opened.append(p.name) or real(p))
    read_all(folder, saved, workers=1)
    assert opened == ["1.json"]


def test_a_filing_with_no_description_is_unread_and_not_called_unrelated(tmp_path):
    path = save(tmp_path / "b", 1, "Amount of Registration Fee Carry Forward")
    path.write_text(path.read_text("utf-8").replace("business section", "whole filing"), "utf-8")
    text, _, _ = read_all(tmp_path / "b", tmp_path / "saved.json", workers=1)[1]
    assert text is None
    assert place(Facts(text=None, sic="2834")).confidence == "review"
