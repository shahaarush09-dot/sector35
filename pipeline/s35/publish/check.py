"""The last gate before anything goes public.

This is an allowlist. Only registered files with registered fields pass, because a licensed price
looks like any other number and no scan could tell them apart.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from s35.publish.schemas import ROW_TYPES, Manifest, SourceFile

SOURCE_FILE = re.compile(r"v0/sources/([a-z0-9_]+)\.json")
KEY_IN_URL = re.compile(r"[?&](?:api_?key|token|registrationkey|key|secret)=", re.IGNORECASE)


class PublishBlocked(Exception):
    pass


@dataclass(frozen=True)
class Violation:
    file: str
    reason: str

    def __str__(self) -> str:
        return f"{self.file}: {self.reason}"


def _where(err: ValidationError) -> str:
    # Says which field broke and how. The value itself stays out, since it may be licensed.
    return "; ".join(
        f"{'.'.join(map(str, e['loc']))}: {e['type']}"
        for e in err.errors(include_input=False, include_url=False, include_context=False)[:5]
    )


def _check_file(name: str, text: str, secrets: list[str]) -> str | None:
    if any(secret in text for secret in secrets):
        return "contains a secret"
    if KEY_IN_URL.search(text):
        return "contains a URL with a key in it"
    try:
        if name == "v0/manifest.json":
            Manifest.model_validate_json(text)
            return None
        match = SOURCE_FILE.fullmatch(name)
        if not match or match[1] not in ROW_TYPES:
            return "not a registered public file"
        for row in SourceFile.model_validate_json(text).rows:
            ROW_TYPES[match[1]].model_validate(row)
    except ValidationError as err:
        return _where(err)
    return None


def check_public(root: Path, secrets: Iterable[str] = ()) -> list[Violation]:
    known = [secret for secret in secrets if len(secret) >= 8]
    files = sorted(path for path in root.rglob("*") if path.is_file())
    if not files:
        return [Violation(".", "nothing to publish")]
    found = []
    for path in files:
        name = path.relative_to(root).as_posix()
        reason = _check_file(name, path.read_text(encoding="utf-8", errors="replace"), known)
        if reason:
            found.append(Violation(name, reason))
    return found


def require_clean(root: Path, secrets: Iterable[str] = ()) -> None:
    if found := check_public(root, secrets):
        raise PublishBlocked("publish stopped:\n" + "\n".join(map(str, found)))
