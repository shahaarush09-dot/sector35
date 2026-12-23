import pytest

from s35.settings import MissingKey, load_settings


def write_env(tmp_path, raw: bytes):
    path = tmp_path / ".env"
    path.write_bytes(raw)
    return path


@pytest.mark.parametrize(
    "raw",
    [
        b"\xef\xbb\xbfMASSIVE_API_KEY=abc123\r\n",
        b'MASSIVE_API_KEY="abc123"\r\n',
        b"MASSIVE_API_KEY='abc123'  \n",
        b"  MASSIVE_API_KEY = abc123  \r\n",
        b"export MASSIVE_API_KEY=abc123\n",
    ],
)
def test_env_with_bom_crlf_quotes_and_spaces_loads_clean(tmp_path, raw):
    settings = load_settings(write_env(tmp_path, raw), environ={})
    assert settings.require("MASSIVE_API_KEY").get_secret_value() == "abc123"


def test_value_containing_equals_and_hash_is_kept_whole(tmp_path):
    settings = load_settings(write_env(tmp_path, b"SESSION_SECRET=a=b#c\n"), environ={})
    assert settings.require("SESSION_SECRET").get_secret_value() == "a=b#c"


def test_real_environment_beats_the_file(tmp_path):
    path = write_env(tmp_path, b"BLS_API_KEY=from-file\n")
    settings = load_settings(path, environ={"BLS_API_KEY": "from-env"})
    assert settings.require("BLS_API_KEY").get_secret_value() == "from-env"


def test_missing_key_error_names_variable_only(tmp_path):
    settings = load_settings(write_env(tmp_path, b"BLS_API_KEY=topsecret\nMASSIVE_API_KEY=\n"), {})
    with pytest.raises(MissingKey, match="MASSIVE_API_KEY") as err:
        settings.require("MASSIVE_API_KEY")
    assert "topsecret" not in str(err.value)


def test_no_env_file_is_fine(tmp_path):
    settings = load_settings(tmp_path / "absent", environ={"BLS_API_KEY": "k"})
    assert settings.has("BLS_API_KEY")
    assert not settings.has("MASSIVE_API_KEY")


def test_repr_never_shows_values(tmp_path):
    settings = load_settings(write_env(tmp_path, b"BLS_API_KEY=topsecret\n"), environ={})
    assert "topsecret" not in repr(settings)


def test_spaces_inside_quotes_and_trailing_comments_are_not_part_of_the_key(tmp_path):
    raw = b'A="abc "\nB=abc # my key\nC="a # b"\nD=\'abc\' # note\n'
    settings = load_settings(write_env(tmp_path, raw), environ={})
    got = {name: settings.require(name).get_secret_value() for name in "ABCD"}
    assert got == {"A": "abc", "B": "abc", "C": "a # b", "D": "abc"}
