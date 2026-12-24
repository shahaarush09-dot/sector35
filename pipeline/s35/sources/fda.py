"""Who holds FDA drug approvals and device clearances. Public domain, from openFDA's bulk files."""

import json
import re
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path

BLOCK = 1 << 24
BULK = "https://download.open.fda.gov/{path}-0001-of-0001.json.zip"
# Dataset -> (path in openFDA, field with the company's name, page a person can check)
DATASETS = {
    "drugs": ("drug/drugsfda/drug-drugsfda", "sponsor_name", "https://open.fda.gov/data/drugsfda/"),
    "510k": ("device/510k/device-510k", "applicant", "https://open.fda.gov/data/510k/"),
    "pma": ("device/pma/device-pma", "applicant", "https://open.fda.gov/data/PMA/"),
}


def _values(path: Path, fields: tuple[str, ...]) -> Iterator[tuple[bytes, bytes]]:
    """(field, value) pairs, read block by block. The device file is too big to hold in memory."""
    names = "|".join(fields).encode()
    key = re.compile(rb'\n\s*"(' + names + rb')":\s*("(?:[^"\\\n]|\\.)*")')
    with zipfile.ZipFile(path) as archive, archive.open(archive.namelist()[0]) as file:
        rest = b""
        while block := file.read(BLOCK):
            block = rest + block
            end = block.rfind(b"\n")  # A line cut by the block's edge waits for the next one
            whole, rest = (block[:end], block[end:]) if end >= 0 else (b"", block)
            yield from key.findall(whole)
        yield from key.findall(rest)


def applicants(path: Path, field: str) -> dict[str, int]:
    raw = Counter(value for _, value in _values(path, (field,)))
    counts = Counter({json.loads(name): count for name, count in raw.items()})
    if not counts:
        raise ValueError(f"the FDA changed the layout of {path.name}")
    del counts[""]
    return dict(counts)


def grouped(path: Path, field: str, group: str) -> dict[str, Counter[str]]:
    """How many records each company has of each kind. Every record must have both fields."""
    found: dict[bytes, list[bytes]] = {field.encode(): [], group.encode(): []}
    for name, value in _values(path, (field, group)):
        found[name].append(value)
    names, groups = found[field.encode()], found[group.encode()]
    if not names or len(names) != len(groups):
        raise ValueError(f"the FDA changed the layout of {path.name}")
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for (name, kind), count in Counter(zip(names, groups, strict=True)).items():
        out[json.loads(name)][json.loads(kind)] += count
    out.pop("", None)
    return dict(out)
