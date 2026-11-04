"""Versioned common field structure for bank data, shared by every bank in the pilot.

Each value is one record:
  metric, period, scope, value, unit, status, source {key, page, table}
  optional: note, restatement {original_value, original_source, reason},
            override {value, reason, version}
status is "reported" (as published), "calculated" (derived from other published figures)
or "not_captured" (value is null and the note says why).
An override replaces the value everywhere downstream; the original value stays on the record.
"""

import json

SCHEMA_VERSION = "1.0"
STATUSES = ("reported", "calculated", "not_captured")
SCOPES = ("standalone", "consolidated")

CR, PCT, RS, BPS = "INR crore", "percent", "INR per share", "bps"
METRICS = {
    "interest_income": ("Interest earned on advances, investments and balances", CR),
    "interest_expense": ("Interest expended on deposits and borrowings", CR),
    "nii": ("Net interest income: interest earned less interest expended", CR),
    "other_income": ("Non-interest income: fees, trading, FX and other income", CR),
    "opex": ("Operating expenses", CR),
    "provisions": ("Provisions and contingencies charged to P&L (excluding tax)", CR),
    "loan_loss_provisions": ("Provisions for loan losses within provisions and contingencies", CR),
    "pbt": ("Profit before tax", CR),
    "pat": ("Profit after tax", CR),
    "deposits": ("Total deposits at period end", CR),
    "ca": ("Current account (demand) deposits at period end", CR),
    "sa": ("Savings account deposits at period end", CR),
    "borrowings": ("Borrowings at period end", CR),
    "equity": ("Net worth: equity capital plus reserves at period end", CR),
    "total_assets": ("Total assets at period end", CR),
    "net_advances": ("Advances net of specific provisions at period end", CR),
    "gnpa_open": ("Gross NPAs at start of period", CR),
    "npa_amalgamation": ("Gross NPAs added on amalgamation", CR),
    "slippages": ("Gross additions to NPAs in the period", CR),
    "upgrades": ("NPAs upgraded to standard in the period", CR),
    "recoveries": ("Cash recoveries from NPAs, excluding upgraded accounts", CR),
    "upgrades_recoveries": ("Upgrades and recoveries combined (quarterly decks do not split them)", CR),
    "writeoffs": ("NPAs written off (technical and other)", CR),
    "gnpa_cr": ("Gross NPAs at period end", CR),
    "nnpa_cr": ("Net NPAs at period end", CR),
    "gnpa_pct": ("Gross NPAs / gross advances", PCT),
    "nnpa_pct": ("Net NPAs / net advances", PCT),
    "car": ("Total capital adequacy ratio (Basel III)", PCT),
    "tier1": ("Tier-1 capital ratio (Basel III)", PCT),
    "eps": ("Basic earnings per share", RS),
    "dps": ("Dividend per share declared for the year", RS),
    "bvps": ("Book value per share at year end", RS),
    "final_dividend_per_share": ("Final dividend proposed after year end, paid in the following year", RS),
    "roe_reported": ("Return on average net worth as reported", PCT),
    "casa_reported": ("CASA deposits / total deposits as reported", PCT),
    "nim_reported": ("Net interest margin as reported; basis varies by year, see note", PCT),
    "cost_of_funds_reported": ("Cost of funds including shareholders' funds, as reported", PCT),
    "credit_cost_bps_reported": ("Annualised credit cost as reported", BPS),
    "mix_mortgage": ("Mortgage loans within advances under management", CR),
    "mix_retail_other": ("Other retail assets within advances under management", CR),
    "mix_business_banking": ("Business banking loans within advances under management", CR),
    "mix_commercial_transport": ("Commercial transportation loans within advances under management", CR),
    "mix_corporate": ("Corporate and other wholesale loans within advances under management", CR),
}
MIX = [m for m in METRICS if m.startswith("mix_")]


def errors(data):
    """Every schema problem in a bank file; empty when valid."""
    out = [] if data.get("schema_version") == SCHEMA_VERSION else [f"schema_version must be {SCHEMA_VERSION}"]
    periods = {p["period"] for p in data["periods"]}
    seen = set()
    for r in data["records"]:
        tag = f"{r.get('metric')} {r.get('period')}"
        if r.get("metric") not in METRICS:
            out.append(f"{tag}: unknown metric")
            continue
        if (r["metric"], r["period"]) in seen:
            out.append(f"{tag}: duplicate")
        seen.add((r["metric"], r["period"]))
        if r["period"] not in periods:
            out.append(f"{tag}: unknown period")
        if r.get("scope") not in SCOPES:
            out.append(f"{tag}: bad scope")
        if r.get("unit") != METRICS[r["metric"]][1]:
            out.append(f"{tag}: unit must be {METRICS[r['metric']][1]}")
        if r.get("status") not in STATUSES:
            out.append(f"{tag}: bad status")
        elif (r["value"] is None) != (r["status"] == "not_captured"):
            out.append(f"{tag}: null value needs status not_captured and vice versa")
        if r.get("status") in ("calculated", "not_captured") and not r.get("note"):
            out.append(f"{tag}: {r.get('status')} needs a note")
        for src in [r.get("source")] + [(r.get("restatement") or {}).get("original_source")] * bool(r.get("restatement")):
            if not src or src.get("key") not in data["sources"] or not src.get("page") or not src.get("table"):
                out.append(f"{tag}: source needs a known key, page and table")
        if r.get("restatement") and not {"original_value", "reason"} <= set(r["restatement"]):
            out.append(f"{tag}: restatement needs original_value and reason")
        if r.get("override") and not (r["override"].get("reason") and r["override"].get("version")
                                      and "value" in r["override"]):
            out.append(f"{tag}: override needs value, reason and version")
    return out


def effective(record):
    return record["override"]["value"] if record.get("override") else record["value"]


def load(path):
    """Validate a bank file and return period rows (metric -> effective value) for the model."""
    data = json.loads(path.read_text(encoding="utf-8"))
    problems = errors(data)
    if problems:
        raise ValueError("; ".join(problems[:10]))
    rows = {p["period"]: dict(p, sources=[], status={}) for p in data["periods"]}
    for r in data["records"]:
        row = rows[r["period"]]
        row[r["metric"]] = effective(r)
        row["status"][r["metric"]] = r["status"]
        if r["status"] != "not_captured" and r["source"]["key"] not in row["sources"]:
            row["sources"].append(r["source"]["key"])
    for row in rows.values():
        if row["kind"] == "quarter":
            mix = {m[4:]: row.pop(m, None) for m in MIX}
            row["mix"] = mix if None not in mix.values() else None
    by_kind = {k: [r for r in rows.values() if r["kind"] == k] for k in ("opening", "annual", "quarter")}
    return dict(data, opening=by_kind["opening"][0], annual=by_kind["annual"], quarters=by_kind["quarter"])
