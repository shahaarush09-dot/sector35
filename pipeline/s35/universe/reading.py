"""Turns a business description into counts of the phrases the placement rules look for."""

import hashlib
import json
import math
import re
from collections.abc import Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from typing import Any

from s35.sources.business import usable

RULES = Path(__file__).parents[3] / "config/placement_rules.json"
READER_CODE = Path(__file__).parents[1] / "sources/business.py"
READING_RULES = (
    "opening_letters", "opening_weight", "read_letters", "healthcare_words", "backed_per_thousand",
    "phrases", "drug_signs", "cannabis", "themes",
)  # fmt: skip


PRODUCT = re.compile(
    r"net product (?:sales|revenues?)|product (?:sales|revenues?),? net|net sales of|our net sales"
    r"|sales of our (?:products?|approved)"
)
PARTNER = re.compile(
    r"collaboration (?:and license )?revenues?|licen[sc]e revenues?|milestone revenues?"
    r"|grant (?:revenues?|income)|revenues? from (?:our )?collaborat"
)


@cache
def rules() -> dict[str, Any]:
    return json.loads(RULES.read_text("utf-8"))


@cache
def patterns() -> dict[str, list[re.Pattern[str]]]:
    groups = {**rules()["phrases"], **rules()["drug_signs"]}
    return {name: [re.compile(p) for p in phrases] for name, phrases in groups.items()}


@dataclass(frozen=True)
class Text:
    """What the business description says, as counts. The text itself isn't kept."""

    per_thousand: float  # Healthcare words in every thousand
    scores: Mapping[str, float]
    first: Mapping[str, int]  # Mentions in the opening
    top: Mapping[str, tuple[str, ...]]
    product: int
    partner: int
    cannabis: float = 0.0  # Cannabis words in every thousand
    growing: int = 0  # Mentions of dispensaries and cultivation
    themes: tuple[str, ...] = ()


Reading = tuple[Text | None, str, str]  # The counts, the filing's link and its date


def read_text(text: str) -> Text:
    r = rules()
    body = re.sub(r"\s+", " ", text[: r["read_letters"]].lower().replace("\u2019", "'"))
    opening = body[: r["opening_letters"]]
    words = max(len(body.split()), 1)
    healthcare = len(re.findall(rf"\b(?:{r['healthcare_words']})\b", body))
    density = round(1000 * healthcare / words, 1)
    leaf = r["cannabis"]
    cannabis = round(1000 * len(re.findall(rf"\b(?:{leaf['words']})\b", body)) / words, 1)
    growing = len(re.findall(rf"\b(?:{leaf['grower_words']})\b", body))
    if (
        density < r["backed_per_thousand"] and cannabis < leaf["per_thousand"]
    ):  # Never placed, so there's no need to score it
        names = patterns()
        return Text(
            density, dict.fromkeys(names, 0.0), dict.fromkeys(names, 0), {}, 0, 0, cannabis, growing
        )
    scores, early, top = {}, {}, {}
    for name, group in patterns().items():
        found = {}
        early[name] = 0
        for pattern in group:
            total = _count(pattern, body)
            if total:
                first = _count(pattern, opening)
                early[name] += first
                worth = math.log2(1 + total) + r["opening_weight"] * math.log2(1 + first) / 2
                found[pattern.pattern] = (worth, total)
        scores[name] = round(sum(worth for worth, _ in found.values()), 2)
        best = sorted(found, key=lambda p: found[p][0], reverse=True)[:3]
        top[name] = tuple(_plain(p) for p in best)
    return Text(
        density,
        scores,
        early,
        top,
        len(PRODUCT.findall(body)),
        len(PARTNER.findall(body)),
        cannabis,
        growing,
        _themes(body, words),
    )


def _themes(body: str, words: int) -> tuple[str, ...]:
    out = []
    for name, theme in rules()["themes"].items():
        found = len(re.findall(rf"\b(?:{theme['words']})\b", body))
        if found >= theme["mentions"] and 1000 * found / words >= theme["per_thousand"]:
            out.append(name)
    return tuple(out)


def _count(pattern: re.Pattern[str], text: str) -> int:
    """Matches that start a word, so "consistent" isn't a stent.

    Checking the letter before each match is eight times faster than \\b in the pattern.
    """
    return sum(1 for m in pattern.finditer(text) if not text[m.start() - 1 : m.start()].isalnum())


def _plain(pattern: str) -> str:
    """The rule's phrase as a person would write it."""
    text = re.sub(r"\\b|\\|\[(.)[^\]]*\]\??|\{[^}]*\}", lambda m: m[1] or "", pattern)
    text = re.sub(r"\(\?:([^()|]*)[^()]*\)\??", r"\1", text)
    return re.sub(r"[?()*.]", "", text).strip()


def read_file(path: Path) -> dict[str, Any]:
    body = json.loads(path.read_text("utf-8"))
    good = usable(body["text"], body["how"], body.get("form", ""))
    text = asdict(read_text(body["text"])) if good else None
    return {"cik": body["cik"], "url": body["url"], "filed": body["filed"], "text": text}


def fingerprint() -> str:
    """Changes when this file or a rule it uses changes, so old readings aren't reused."""
    used = json.dumps({name: rules()[name] for name in READING_RULES}, sort_keys=True)
    return hashlib.sha256(
        Path(__file__).read_bytes() + READER_CODE.read_bytes() + used.encode()
    ).hexdigest()


def read_all(folder: Path, saved: Path, workers: int = 6) -> dict[int, Reading]:
    """Reads every description. Files that haven't changed come from the last run."""
    mark = fingerprint()
    old = json.loads(saved.read_text("utf-8")) if saved.exists() else {}
    known = old["files"] if old.get("mark") == mark else {}
    files = {}
    for path in sorted(folder.glob("*.json")):
        stat = path.stat()
        files[path] = [stat.st_mtime_ns, stat.st_size]
    new = [path for path, stamp in files.items() if known.get(path.name, [None])[0] != stamp]
    if workers == 1 or len(new) < 50:
        fresh = [read_file(path) for path in new]
    else:
        with ProcessPoolExecutor(workers) as pool:
            fresh = list(pool.map(read_file, new, chunksize=16))
    done = {path.name: [files[path], row] for path, row in zip(new, fresh, strict=True)}
    kept = {path.name: done.get(path.name) or known[path.name] for path in files}
    if new or len(kept) != len(known):
        part = saved.with_suffix(".part")
        part.write_text(json.dumps({"mark": mark, "files": kept}), "utf-8")
        part.replace(saved)
    return {row["cik"]: (_text(row["text"]), row["url"], row["filed"]) for _, row in kept.values()}


def _text(row: dict[str, Any] | None) -> Text | None:
    if row is None:
        return None
    top = {name: tuple(words) for name, words in row["top"].items()}
    return Text(**{**row, "top": top, "themes": tuple(row["themes"])})
