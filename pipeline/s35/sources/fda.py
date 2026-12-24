"""Who holds FDA drug approvals and device clearances. Public domain, from openFDA's bulk files."""

import json
import re
import zipfile
from collections import Counter
from pathlib import Path

BLOCK = 1 << 24
BULK = "https://download.open.fda.gov/{path}-0001-of-0001.json.zip"
# Dataset -> (path in openFDA, field with the company's name, page a person can check)
DATASETS = {
    "drugs": ("drug/drugsfda/drug-drugsfda", "sponsor_name", "https://open.fda.gov/data/drugsfda/"),
    "510k": ("device/510k/device-510k", "applicant", "https://open.fda.gov/data/510k/"),
    "pma": ("device/pma/device-pma", "applicant", "https://open.fda.gov/data/PMA/"),
}


def applicants(path: Path, field: str) -> dict[str, int]:
    """Reads block by block. The device file is far too big to hold in memory."""
    key = re.compile(rb'\n\s*"' + field.encode() + rb'":\s*("(?:[^"\\\n]|\\.)*")')
    counts: Counter[str] = Counter()
    with zipfile.ZipFile(path) as archive, archive.open(archive.namelist()[0]) as file:
        rest = b""
        while block := file.read(BLOCK):
            block = rest + block
            end = block.rfind(b"\n")  # A line cut by the block's edge waits for the next one
            whole, rest = (block[:end], block[end:]) if end >= 0 else (b"", block)
            counts.update(key.findall(whole))
        counts.update(key.findall(rest))
    counts = Counter({json.loads(name): count for name, count in counts.items()})
    if not counts:
        raise ValueError(f"the FDA changed the layout of {path.name}")
    del counts[""]
    return dict(counts)
