"""What kind of security a symbol is. FINRA's titles stop at 30 characters, often mid-word."""

import re
from collections.abc import Set as AbstractSet
from typing import Literal

Kind = Literal["share", "adr", "preferred", "warrant", "right", "unit", "debt", "fund"]


def _cut(word: str, least: int) -> str:
    """Matches a word, or at the end of a title any beginning of it with at least that length."""
    starts = "|".join(re.escape(word[:n]) for n in range(len(word), least - 1, -1))
    return rf"(?:\b{re.escape(word)}s?\b|\b(?:{starts})$)"


# "America" can end a real name, so that one length is left out.
ADR_WORDS = r"(?:\bamerican depositary\b|\bamerican d[a-z]*$|\bamerican?$(?<!america)|\bameric?$)"
TITLE_RULES: list[tuple[Kind, str]] = [
    (
        "fund",
        r"\bETFs?\b|\bETNs?\b|exchange.traded|\bfunds?\b|microsectors|\bishares\b"
        r"|leverage shar|\bdaily\b|\b-?[1-5]x\b|\bgraniteshares\b|\bproshares\b|\bdirexion\b",
    ),
    ("warrant", _cut("warrant", 4) + r"|\bwts?\b"),
    ("right", r"\brights?$|\brts?$|contingent value|\bCVRs?\b"),
    ("preferred", r"\bpref|\bpfd|\bcum\b.*\bred|\bperpetual\b"),
    ("debt", r"\bnotes?\b|\bdebentures?\b|\bdue 20|\bseries 20\d*$|\bbonds?\b|\d%"),
    ("unit", r"(?<!common )\bunits?$"),
    ("adr", ADR_WORDS + r"|\bADRs?\b|\bADS\b|\b(?:un)?sponsored\b|\bunspon"),
]
TITLE = [(kind, re.compile(pattern, re.I)) for kind, pattern in TITLE_RULES]
SUFFIX: list[tuple[Kind, re.Pattern[str]]] = [
    ("preferred", re.compile(r"-P[A-Z]?$")),
    ("warrant", re.compile(r"-WT[A-Z]?$|-WS$")),
    ("unit", re.compile(r"-UN?$")),
    ("right", re.compile(r"-RI?$")),
]
FIFTH_LETTER: dict[str, Kind] = {"W": "warrant", "R": "right", "U": "unit", "P": "preferred"}
SECURITY_WORDS = re.compile(
    r"\s+(?:"
    + "|".join(
        [
            _cut("ordinary", 3),
            _cut("common", 4),
            ADR_WORDS,
            _cut("inhaber", 4),
            _cut("namen", 4),
            _cut("unsponsored", 5),
            _cut("sponsored", 5),
            r"\bCOM\b(?=\s|$)",
            r"\bSHS\b",
            r"\bSTK\b",
            r"\bADRs?\b",
            r"\bADS\b",
            r"\bord\b",
            r"\bclass [A-Z]\b",
            r"\bcl [A-Z]\b",
            r"\bnew$",
        ]
    )
    + r").*$",
    re.I,
)


CUT_AT = 30
LEGAL_END = r"(?:Ltd|Limited|Inc|AG|SA|Corp|PLC|NV|SE|AB|SpA|KGaA)\b\.?"
# What is left of a security word, as in "Ono Pharmaceutical Co Ltd Unsp".
LEFTOVER = re.compile(rf"(\b{LEGAL_END})\s+\w{{1,8}}$", re.I)
HOME_TOWN = re.compile(rf"(?:(?<=KGaA|. AG|. SE|. SA), \w+|(?<= Ltd)), (?!{LEGAL_END})\w+$", re.I)


# In a title cut at 30 characters, what is left of "American Depositary Shares".
CUT_ADR = re.compile(rf"(?:(?<!\bof)(?<!\bthe) (?:Am|Ame|Amer|America)|\b{LEGAL_END} A)$", re.I)
SWISS_SEAT = re.compile(r"(?<= AG) (?:Basel|Zurich|Zuerich|Zug|Bern|Geneva)$", re.I)


def kind_of(symbol: str, title: str, listed: AbstractSet[str] = frozenset()) -> Kind:
    """`listed` holds other symbols of the market, so ABCDW is a warrant only if ABCD exists."""
    for kind, pattern in SUFFIX:
        if pattern.search(symbol):
            return kind
    for kind, pattern in TITLE:
        if pattern.search(title):
            return kind
    if len(title) == CUT_AT and CUT_ADR.search(title):
        return "adr"
    if re.search(r"^.{3,}PR[A-Z]$", symbol) and symbol[:-3] in listed:
        return "preferred"  # FINRA writes ABR-PD as ABRPRD
    if len(symbol) == 5 and symbol[:4] in listed and symbol[4] in FIFTH_LETTER:
        return FIFTH_LETTER[symbol[4]]
    if len(symbol) == 5 and symbol[4] == "W":
        return "warrant"  # Still quoted after its share is gone
    if len(symbol) == 5 and symbol[4] == "Y":
        return "adr"  # Over-the-counter ADRs end in Y
    return "share"


ENDINGS = (
    "ltd limited corp corporation co company inc plc holdings unsponsored sponsored american "
    "depositary registered ordinary shares"
).split()


def without_fragment(name: str) -> str | None:
    """'Aimei Health Technology Co., L' without its cut 'L'. None if the last word is a real one."""
    start, _, last = name.rpartition(" ")
    if len(name) < CUT_AT or not any(word.startswith(last.lower()) for word in ENDINGS):
        return None
    return start


def issuer(title: str) -> str:
    """The company's name, without the words that describe the security."""
    name = SECURITY_WORDS.sub("", title)
    if name == title and len(title) == CUT_AT:
        name = LEFTOVER.sub(r"\1", name)
    name = SWISS_SEAT.sub("", name)
    return HOME_TOWN.sub("", name).strip(" ,-")
