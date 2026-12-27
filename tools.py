"""The only things the agent can do. Each tool returns finished numbers, so the model never does math."""
import csv
import os
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"
PROJECT = os.getenv("GCP_PROJECT")          # blank = your default Google Cloud project
SOURCE = os.getenv("DATA_SOURCE", "csv")    # "csv" (saved copy) or "bigquery" (live)
MAX_BYTES = 100 * 1024 * 1024               # BigQuery refuses any query over 100 MB

FIRST_YEAR, LAST_YEAR = 2017, 2026          # years end in November
CHANNELS = ["Club", "Grocery"]
SPIRITS = ["Whiskey", "Vodka", "Tequila", "Rum", "Gin", "Liqueur", "Brandy", "Ready-to-drink", "Other"]
SIZES = ["375 ml", "750 ml", "1.75 L", "Party packs", "Other sizes"]

# Fixed queries. The model never writes SQL.
SQL = {
    "spirits_by_year": """
        SELECT channel, spirit,
               EXTRACT(YEAR FROM DATE_ADD(month, INTERVAL 1 MONTH)) AS year,
               ROUND(SUM(sales)) AS sales, ROUND(SUM(liters)) AS liters
        FROM `spirits_review.monthly_full`
        WHERE month >= '2016-12-01'
        GROUP BY channel, spirit, year""",
    "rtd_size_by_year": """
        SELECT channel, size_group, year_ending_nov AS year,
               ROUND(SUM(sales)) AS sales, SUM(bottles) AS bottles
        FROM `spirits_review.rtd_monthly_size`
        WHERE year_ending_nov >= 2017
        GROUP BY channel, size_group, year""",
    "forecast": """
        SELECT series,
               ROUND(SUM(IF(type = 'Actual' AND month >= '2025-12-01', sales, 0))) AS last_12_months,
               ROUND(SUM(IF(type = 'Forecast' AND month >= '2027-01-01', sales, 0))) AS model_2027
        FROM `spirits_review.forecast_2027`
        GROUP BY series""",
}


@lru_cache(maxsize=None)
def load(name):
    """Read one table, from BigQuery or from the saved CSV."""
    if SOURCE == "bigquery" and name in SQL:
        from google.cloud import bigquery
        config = bigquery.QueryJobConfig(maximum_bytes_billed=MAX_BYTES)
        rows = [dict(r) for r in bigquery.Client(project=PROJECT).query(SQL[name], job_config=config).result()]
    else:
        with open(DATA / f"{name}.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    text = {"channel", "spirit", "size_group", "series"}
    return [{k: v if k in text else float(v) for k, v in r.items()} for r in rows]


def pick(value, allowed, label):
    """Match what the model typed to an allowed value, or raise a clear error."""
    clean = lambda s: str(s).lower().replace(" ", "").replace("-", "")
    for a in allowed:
        if clean(a) == clean(value):
            return a
    raise ValueError(f"{label} must be one of {allowed}, not {value!r}")


def years(start, end):
    start, end = int(start), int(end)
    if not FIRST_YEAR <= start < end <= LAST_YEAR:
        raise ValueError(f"Years must run from {FIRST_YEAR} to {LAST_YEAR}, with the start before the end.")
    return start, end


def pct(new, old):
    return round(100 * (new / old - 1), 1) if old else None


def total(rows, field, year, **match):
    return round(sum(r[field] for r in rows
                     if r["year"] == year and all(r[k] == v for k, v in match.items() if v is not None)))


def get_spirit_sales(channel, spirit="All", start_year=2025, end_year=2026):
    channel = None if str(channel).lower() in ("both", "all") else pick(channel, CHANNELS, "channel")
    spirit = None if str(spirit).lower() in ("all", "all spirits") else pick(spirit, SPIRITS, "spirit")
    start, end = years(start_year, end_year)
    rows = load("spirits_by_year")
    by_year = [{"year": y, "sales_usd": total(rows, "sales", y, channel=channel, spirit=spirit),
                "liters": total(rows, "liters", y, channel=channel, spirit=spirit)} for y in range(start, end + 1)]
    a, b = by_year[0], by_year[-1]
    peak = max(by_year, key=lambda r: r["sales_usd"])
    everything = total(rows, "sales", end, channel=channel)
    return {"channel": channel or "Club and Grocery", "spirit": spirit or "All spirits", "by_year": by_year,
            "sales_change_usd": b["sales_usd"] - a["sales_usd"], "sales_change_pct": pct(b["sales_usd"], a["sales_usd"]),
            "liters_change_pct": pct(b["liters"], a["liters"]),
            "peak_year": peak["year"], "change_from_peak_pct": pct(b["sales_usd"], peak["sales_usd"]),
            "share_of_all_spirits_pct": round(100 * b["sales_usd"] / everything, 1)}


def compare_spirits(channel, start_year=2025, end_year=2026):
    channel = None if str(channel).lower() in ("both", "all") else pick(channel, CHANNELS, "channel")
    start, end = years(start_year, end_year)
    rows, out = load("spirits_by_year"), []
    for s in SPIRITS:
        a, b = (total(rows, "sales", y, channel=channel, spirit=s) for y in (start, end))
        out.append({"spirit": s, "start_sales_usd": a, "end_sales_usd": b,
                    "sales_change_usd": b - a, "sales_change_pct": pct(b, a)})
    out.sort(key=lambda r: r["sales_change_pct"], reverse=True)
    return {"channel": channel or "Club and Grocery", "start_year": start, "end_year": end,
            "fastest_growing_first": out}


def get_rtd_by_size(channel, start_year=2025, end_year=2026):
    channel = pick(channel, CHANNELS, "channel")
    start, end = years(start_year, end_year)
    rows, out = load("rtd_size_by_year"), []
    everything = total(rows, "sales", end, channel=channel)
    for s in SIZES:
        a, b = (total(rows, "sales", y, channel=channel, size_group=s) for y in (start, end))
        ba, bb = (total(rows, "bottles", y, channel=channel, size_group=s) for y in (start, end))
        out.append({"size": s, "start_sales_usd": a, "end_sales_usd": b, "sales_change_usd": b - a,
                    "sales_change_pct": pct(b, a), "start_bottles": ba, "end_bottles": bb,
                    "bottles_change_pct": pct(bb, ba), "share_of_rtd_sales_pct": round(100 * b / everything, 1)})
    out.sort(key=lambda r: r["end_sales_usd"], reverse=True)
    return {"category": "Ready-to-drink cocktails", "channel": channel, "start_year": start, "end_year": end,
            "total_end_sales_usd": everything, "sizes": out}


def get_forecast(channel, category="Ready-to-drink"):
    channel = pick(channel, CHANNELS, "channel")
    category = pick(category, ["All spirits", "Ready-to-drink"], "category")
    series = f"{channel} | {category}"
    f = next(r for r in load("forecast") if r["series"] == series)
    t = next(r for r in load("forecast_test") if r["series"] == series)
    out = {"series": series, "last_12_months_usd": round(f["last_12_months"]), "model_2027_usd": round(f["model_2027"]),
           "model_change_pct": pct(f["model_2027"], f["last_12_months"]),
           "model_miss_last_year_pct": t["model_miss_pct"], "simple_guess_miss_last_year_pct": t["simple_guess_miss_pct"]}
    if series == "Grocery | Ready-to-drink":
        out["published_outlook"] = {"expected_growth_pct": 2, "low_pct": 0, "high_pct": 6,
                                    "why": "Lower than the model because 375 ml growth is slowing."}
    else:
        out["published_outlook"] = "None. The predicted change is smaller than the model's miss last year, so no direction can be claimed."
    return out


def cannot_answer(reason):
    return {"cannot_answer": True, "reason": reason}


def schema(name, description, props, required):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": required}}}


CH = {"type": "string", "enum": CHANNELS}
CH_BOTH = {"type": "string", "enum": CHANNELS + ["Both"]}
YR = {"type": "integer", "minimum": FIRST_YEAR, "maximum": LAST_YEAR}

SCHEMAS = [
    schema("get_spirit_sales", "Sales and liters by year for one spirit type, or all spirits. Includes change, peak year and share.",
           {"channel": CH_BOTH, "spirit": {"type": "string", "enum": ["All"] + SPIRITS}, "start_year": YR, "end_year": YR},
           ["channel", "spirit", "start_year", "end_year"]),
    schema("compare_spirits", "Ranks every spirit type by sales growth between two years.",
           {"channel": CH_BOTH, "start_year": YR, "end_year": YR}, ["channel", "start_year", "end_year"]),
    schema("get_rtd_by_size", "Ready-to-drink cocktail sales and bottles by bottle size. Covers ready-to-drink only, not vodka, whiskey or other liquor.",
           {"channel": CH, "start_year": YR, "end_year": YR}, ["channel", "start_year", "end_year"]),
    schema("get_forecast", "The 2027 forecast, how far off the model was last year, and the published outlook.",
           {"channel": CH, "category": {"type": "string", "enum": ["All spirits", "Ready-to-drink"]}}, ["channel", "category"]),
    schema("cannot_answer", "Use when the data cannot answer the question, such as shopper prices, profit, other states, single stores, brands, or other channels.",
           {"reason": {"type": "string"}}, ["reason"]),
]
FUNCTIONS = {f.__name__: f for f in (get_spirit_sales, compare_spirits, get_rtd_by_size, get_forecast, cannot_answer)}


def run(name, args):
    """Run one tool. Mistakes come back as text so the model can fix its call."""
    if name not in FUNCTIONS:
        return {"error": f"No tool named {name}. Use one of {list(FUNCTIONS)}."}
    try:
        return FUNCTIONS[name](**(args or {}))
    except (ValueError, TypeError) as e:
        return {"error": str(e)}
