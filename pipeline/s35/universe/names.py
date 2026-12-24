"""Company names in a form that can be compared across sources."""

import re

LEGAL = (
    "inc incorporated corp corporation co company ltd limited plc llc lp llp ag sa nv se spa ab as "
    "asa oyj pl aktiengesellschaft kgaa gmbh bv pty sarl srl adr de del mass nj ny new"
).split()
# KGaA separates the two Mercks, so it stays in the name.
LEGAL.remove("kgaa")
GENERIC = (
    "pharmaceuticals pharmaceutical pharma pharms pharm therapeutics biotherapeutics biopharma "
    "biopharmaceuticals biosciences bioscience biotech biotechnology biologics laboratories labs "
    "lab medical healthcare health sciences science technologies technology holdings holding group "
    "international intl usa us global americas"
).split()


# Places of incorporation and similar notes: "/DE/", "/The", "(THE)", "/OLD".
NOTE = re.compile(
    r"\s*(?:/\s*(?:[a-z]{2}|the|old|new|adr|united states)\s*/?|\((?:the|publ)\))\s*$", re.I
)
SAME_WORD = {
    "hldgs": "holdings", "hldg": "holdings", "holding": "holdings", "grp": "group",
    "intl": "international",
    "cos": "companies", "sys": "systems", "svcs": "services", "labs": "laboratories",
    # The FDA cuts names short
    "pharms": "pharmaceuticals", "pharm": "pharmaceuticals",
    "pharmaceutical": "pharmaceuticals", "therap": "therapeutics",
    "theraps": "therapeutics", "hlthcare": "healthcare", "medcl": "medical", "prods": "products",
    "biopharms": "biopharmaceuticals",
}  # fmt: skip


def plain_name(name: str) -> str:
    """Lower case, no punctuation, no legal ending."""
    text = NOTE.sub("", name).lower().replace("&", " and ")
    text = re.sub(r"\bpublic limited company\b", "plc", text)
    text = text.replace("kommanditgesellschaft auf aktien", "kgaa")
    text = re.sub(r"\bu\.?\s?s\b\.?", "us", text)
    text = re.sub(r"\ba\s*/\s*s\b|\ba s$", " ", text)
    text = re.sub(r"\bs a$", " ", text)
    text = re.sub(r"\bs\.\s*a\.|\bn\.\s*v\.|\bs\.\s*p\.\s*a\.", " ", text)
    words = re.sub(r"[^a-z0-9]+", " ", re.sub(r"['\u2019.]", "", text)).split()
    words = [SAME_WORD.get(word, word) for word in words]
    if words[:1] == ["the"]:
        words = words[1:]
    kept = list(words)
    while len(kept) > 1 and (kept[-1] in LEGAL or kept[-1] == "and"):
        kept.pop()
    return " ".join(kept)


def core_name(name: str) -> str:
    """The distinctive part. FDA files shorten names, so 'HIKMA' has to find Hikma."""
    words = plain_name(name).split()
    kept = list(words)
    while kept and kept[-1] in GENERIC:
        kept.pop()
    return " ".join(kept or words)
