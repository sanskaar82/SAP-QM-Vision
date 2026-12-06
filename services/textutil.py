"""Small dependency-free text helpers: tokenisation, light stemming, IDF-weighted overlap."""
import math
import re
from collections import Counter

STOPWORDS = set("""a an and are as at be been being but by for from has have had in into is it its of on or that the their
there these this those to was were will with we our not no do does did can could should would may might than then so such
also all any each other more most only own same too very per via if while during after before over under again further once
about above below between both few some what when where which who whom why how report supplier part parts lot lots""".split())

# Domain-aware normalisation: collapse near-synonyms so "retraining"/"training" and "cracks"/"fissures" match.
SYNONYMS = {
    "retrain": "train", "retraining": "train", "training": "train", "trained": "train", "trainings": "train",
    "cracks": "crack", "cracking": "crack", "cracked": "crack", "fissure": "crack", "fissures": "crack",
    "fracture": "crack", "fractures": "crack", "hairline": "crack",
    "voids": "porosity", "void": "porosity", "porous": "porosity", "blowholes": "porosity", "pores": "porosity",
    "burrs": "burr", "flash": "burr",
    "employee": "operator", "employees": "operator", "worker": "operator", "workers": "operator",
    "operators": "operator", "negligence": "negligent", "mistake": "error", "mistakes": "error",
}


def stem(tok: str) -> str:
    if tok in SYNONYMS:
        return SYNONYMS[tok]
    for suf in ("ings", "ing", "edly", "ed", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 4:
            tok = tok[: -len(suf)]
            break
    if tok.endswith("e") and len(tok) > 4:  # damage / damaged -> damag
        tok = tok[:-1]
    return SYNONYMS.get(tok, tok)


def tokens(text: str, extra_stop: set | None = None) -> list[str]:
    out = []
    stop = STOPWORDS | (extra_stop or set())
    for w in re.findall(r"[a-zA-Z][a-zA-Z\-]{1,}", (text or "").lower()):
        for part in w.split("-"):
            if len(part) < 3 or part in stop:
                continue
            out.append(stem(part))
    return out


def idf_table(docs: list[list[str]]) -> dict[str, float]:
    n = len(docs)
    df = Counter()
    for d in docs:
        df.update(set(d))
    return {t: math.log((n + 1) / (c + 1)) + 1.0 for t, c in df.items()}


def coverage(signal_tokens: list[str], query_tokens: set[str], idf: dict[str, float]) -> float:
    """IDF-weighted share of the signal's distinctive tokens that also occur in the query (0..1)."""
    uniq = set(signal_tokens)
    if not uniq:
        return 0.0
    default = max(idf.values()) if idf else 1.0
    total = sum(idf.get(t, default) for t in uniq)
    hit = sum(idf.get(t, default) for t in uniq if t in query_tokens)
    return hit / total if total else 0.0


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0
