"""What a buyer offers, read from the merger filing. Anything unclear is left out."""

import re

RECEIVE = re.compile(r"(?:the )?right to receive\b", re.I)
REACH = 260  # The price follows closely. Further on, the text turns to options and fees.
AMOUNT = r"\$\s?(\d{1,4}(?:,\d{3})*(?:\.\d+)?)(?!\s*(?:million|billion))"
CASH = re.compile(rf"{AMOUNT}(?: per (?:company )?share)?,? in cash|\bcash equal to {AMOUNT}", re.I)
SHARES = re.compile(
    r"(?<![\d$.,])(\d{0,3}\.\d{2,})\s*(?:\([^)]{0,40}\)\s*)?(?:of a|shares? of|of one)\b"
    r"[^.;]{0,60}?(?:share|stock|parent)",
    re.I,
)
EXTRA = re.compile(r"contingent value right|\bCVRs?\b", re.I)
# Whose stock the sentence is about: "each share of ...", "each Company Option ..."
SUBJECT = re.compile(
    r"\b(?:each|every|all|holders of)\b(?!, an? )[^.;]{0,60}?\b"
    r"(share|option|warrant|preferred|restricted|RSU|PSU|award|note|unit)s?\b",
    re.I,
)
CHOICE = re.compile(r"\belect(?:s|ion)?\b", re.I)
LATER = re.compile(r"^[^$]{0,60}\b(?:up to|contingent payment)\b", re.I)
ORDINARY = re.compile(r"\bordinary shares?\b", re.I)


def deal_terms(text: str) -> str | None:
    """'$23.50 in cash per share', or None when no price is stated or two prices disagree."""
    text = " ".join(text.split())
    found = []
    for hit in RECEIVE.finditer(text):
        before = text[max(0, hit.start() - 1200) : hit.start()]
        subject = max(SUBJECT.finditer(before), key=lambda m: m.start(), default=None)
        if not subject or subject[1].lower() != "share" or "preferred" in subject[0].lower():
            continue
        after = text[hit.end() : hit.end() + REACH]
        if LATER.search(after):
            continue  # A payment right that may never pay
        cash, shares = CASH.search(after), SHARES.search(after)
        if CHOICE.search(after):
            return None  # Cash or shares, and somebody gets to choose
        parts = []
        if cash:
            parts.append(f"${cash[1] or cash[2]} in cash")
        if shares:
            parts.append(f"{shares[1]} of a buyer's share")
        if parts:
            kind = "ordinary share" if ORDINARY.search(before[subject.start() :]) else "share"
            extra = ", plus a contingent payment right" if EXTRA.search(after) else ""
            found.append((set(parts), f"{' and '.join(parts)} per {kind}{extra}"))
    if not found:
        return None
    fullest, terms = max(found, key=lambda each: len(each[0]))
    return terms if all(parts <= fullest for parts, _ in found) else None
