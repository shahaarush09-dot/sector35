"""Reads keys from the environment or a local .env file, and never shows them."""

import os
import re
from collections.abc import Mapping
from pathlib import Path

from pydantic import SecretStr

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class MissingKey(Exception):
    def __init__(self, name: str):
        super().__init__(f"{name} is not set. Add it to .env, or to the repo's GitHub secrets.")
        self.name = name


class Settings:
    def __init__(self, values: Mapping[str, str]):
        self._values = {name: SecretStr(value) for name, value in values.items() if value}

    def has(self, name: str) -> bool:
        return name in self._values

    def require(self, name: str) -> SecretStr:
        if name not in self._values:
            raise MissingKey(name)
        return self._values[name]

    def __repr__(self) -> str:
        return f"Settings(set={sorted(self._values)})"


def _parse(text: str) -> dict[str, str]:
    """Handles what Windows editors do to a .env: BOM, CRLF, quotes and stray spaces."""
    values = {}
    for raw in text.splitlines():
        line = raw.strip().removeprefix("export ")
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        quoted = re.match(r"""(["'])(.*?)\1\s*(?:#.*)?$""", value)
        value = quoted[2] if quoted else re.split(r"\s#", value, maxsplit=1)[0]
        values[name] = value.strip()
    return values


def load_settings(
    env_path: Path | None = None, environ: Mapping[str, str] | None = None
) -> Settings:
    path = env_path or ENV_FILE
    values = _parse(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}
    environ = os.environ if environ is None else environ
    values.update({name: value.strip() for name, value in environ.items() if value.strip()})
    return Settings(values)
