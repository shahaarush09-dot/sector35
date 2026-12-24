import pickle
import zipfile

import pytest

from s35.sources.bulk import BulkZip


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "big.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("CIK1.json", b"one" * 500, zipfile.ZIP_DEFLATED)
        z.writestr("CIK2.json", b"two", zipfile.ZIP_STORED)
        z.writestr("notes/x.txt", b"three")
    return path


def test_reads_only_what_was_asked_for(archive):
    with BulkZip(archive, {"CIK1.json", "CIK2.json", "CIK9.json"}) as z:
        assert z.read("CIK1.json") == b"one" * 500
        assert z.read("CIK2.json") == b"two"
        assert "CIK9.json" not in z
        assert "notes/x.txt" not in z


def test_can_pick_names_by_a_rule_and_travel_to_another_process(archive):
    z = pickle.loads(pickle.dumps(BulkZip(archive, lambda name: name.startswith("CIK"))))  # noqa: S301
    with z:
        assert z.read("CIK2.json") == b"two"


def test_more_files_than_the_old_format_allows(tmp_path):
    path = tmp_path / "many.zip"
    with zipfile.ZipFile(path, "w") as z:
        for n in range(66_000):
            z.writestr(f"{n}.json", b"%d" % n)
    with BulkZip(path, {"65999.json", "0.json"}) as z:
        assert (z.read("0.json"), z.read("65999.json")) == (b"0", b"65999")


def test_a_damaged_file_is_an_error_not_a_blank(archive):
    data = bytearray(archive.read_bytes())
    data[42] ^= 0xFF
    archive.write_bytes(data)
    with BulkZip(archive, {"CIK1.json"}) as z, pytest.raises((ValueError, OSError)):
        z.read("CIK1.json")


def test_a_file_that_is_not_a_zip_says_so(tmp_path):
    (tmp_path / "x.zip").write_bytes(b"<html>sorry</html>")
    with pytest.raises(ValueError, match="not a complete zip"):
        BulkZip(tmp_path / "x.zip", {"a"})
