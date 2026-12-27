"""Checks that every number in an answer appears in the tool results. Plain Python, no AI."""
import re

SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}
NUMBER = re.compile(
    r"(?P<usd>\$)?\s?(?P<num>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)"
    r"(?:\s?(?P<scale>thousand|million|billion|[KMB])(?![A-Za-z]))?"
    r"\s?(?P<pct>%|percent\b|percentage points?\b)?", re.I)
YEAR_FIELDS = {"year", "start_year", "end_year", "peak_year"}
# Labels that contain digits but are not data.
LABELS = re.compile(r"(?<![\d.$])(?:375|750)[\s-]?ml\b|(?<![\d.$])1\.75[\s-]?(?:l|liters?|litres?)\b"
                    r"|(?m:^\s*\d+[.)]\s)|\b(?:last|past|next)\s\d+\smonths\b", re.I)


def numbers_in(text):
    """Return the numbers in an answer, with the size of rounding each one implies."""
    found = []
    for m in NUMBER.finditer(LABELS.sub(" ", text)):
        raw = m["num"].replace(",", "")
        scale = SCALE[m["scale"].lower()] if m["scale"] else 1
        value = float(raw) * scale
        decimals = len(raw.split(".")[1]) if "." in raw else 0
        kind = "pct" if m["pct"] else "usd" if m["usd"] else "plain"
        if kind == "plain" and scale == 1 and "," not in m["num"] and decimals == 0 and 2016 <= value <= 2028:
            continue  # a year
        found.append({"text": m.group().strip(), "value": value, "kind": kind, "half_step": 0.5 * 10 ** -decimals * scale})
    return found


def facts_in(results):
    """Flatten tool results into (kind, value) pairs. Field names say what each number is."""
    facts = []

    def walk(x, key=""):
        if isinstance(x, dict):
            if "error" not in x:
                for k, v in x.items():
                    walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, key)
        elif isinstance(x, (int, float)) and not isinstance(x, bool) and key not in YEAR_FIELDS:
            facts.append(("pct" if key.endswith("_pct") else "usd" if key.endswith("_usd") else "plain", abs(x)))
    walk(results)
    return facts


def matches(n, kind, fact):
    if n["kind"] == "plain":
        if kind == "pct":
            return False
    elif n["kind"] != kind:
        return False
    gap = abs(n["value"] - fact)
    if gap > n["half_step"] * 1.0001 + 1e-6:
        return False
    return kind == "pct" or gap <= 0.05 * max(fact, 1)  # stops "$2M" from passing as $1.5M


def unsupported(answer, results):
    """Numbers in the answer that no tool returned. An empty list means it passed."""
    facts = facts_in(results)
    return [n["text"] for n in numbers_in(answer) if not any(matches(n, k, f) for k, f in facts)]
