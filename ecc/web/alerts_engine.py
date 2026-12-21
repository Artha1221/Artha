"""Watchlist symbol validation, alert rule evaluation, and email digest formatting."""

from __future__ import annotations

import json
import math
import secrets
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
IST = timezone(timedelta(hours=5, minutes=30))
ALERT_TYPES = ("price_below", "price_above", "fair_value_upside", "material_filing")
MAX_WATCHLIST = 60
MAX_RULES = 40


def _read(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


@lru_cache(maxsize=1)
def _registry_map() -> dict[str, tuple[str, str, str]]:
    rows = _read(DATA / "registry.json", [])
    return {r[0]: (r[1], r[2], r[3]) for r in rows if r}


@lru_cache(maxsize=1)
def _screener_map() -> dict[str, dict]:
    snap = _read(DATA / "screener.json", {})
    return {r["symbol"]: r for r in snap.get("rows", []) if r.get("symbol")}


@lru_cache(maxsize=1)
def _signal_by_symbol() -> dict[str, list[dict]]:
    snap = _read(DATA / "signal_feed.json", {})
    out: dict[str, list[dict]] = {}
    for it in snap.get("items", []):
        if it.get("symbol") and not it.get("isNoise"):
            out.setdefault(it["symbol"], []).append(it)
    return out


def valid_symbols() -> set[str]:
    return set(_registry_map())


def normalize_symbols(items, limit: int = MAX_WATCHLIST) -> list[str]:
    if not isinstance(items, list):
        raise ValueError("Watchlist symbols must be a list.")
    allowed = valid_symbols()
    out, seen = [], set()
    for raw in items:
        sym = str(raw or "").strip().upper()
        if sym in allowed and sym not in seen:
            seen.add(sym)
            out.append(sym)
            if len(out) >= limit:
                break
    return out


def validate_rule(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Invalid alert rule.")
    sym = str(payload.get("symbol") or "").strip().upper()
    if sym not in valid_symbols():
        raise ValueError("Choose a listed NSE symbol.")
    rtype = str(payload.get("type") or "").strip()
    if rtype not in ALERT_TYPES:
        raise ValueError("Unsupported alert type.")

    threshold = None
    if rtype != "material_filing":
        raw_val = payload.get("threshold")
        if isinstance(raw_val, bool):
            raise ValueError("Alert target must be a valid number.")
        try:
            val = float(raw_val)
        except (TypeError, ValueError) as exc:
            raise ValueError("Enter a valid numeric target.") from exc
        if not math.isfinite(val):
            raise ValueError("Enter a finite numeric target.")
        if rtype in ("price_below", "price_above"):
            if not 0 < val <= 500000:
                raise ValueError("Price target must be between ₹0.01 and ₹5,00,000.")
            threshold = round(val, 2)
        else:
            if not -50 <= val <= 500:
                raise ValueError("Upside threshold must be between -50% and 500%.")
            threshold = round(val, 1)

    rid = str(payload.get("id") or "").strip() or secrets.token_urlsafe(8)
    created = str(payload.get("createdAt") or datetime.now(IST).date().isoformat())[:10]
    return {"id": rid[:24], "symbol": sym, "type": rtype, "threshold": threshold, "createdAt": created}


def _latest_filing(symbol: str) -> dict | None:
    hits = _signal_by_symbol().get(symbol)
    if hits:
        return hits[0]
    p = DATA / "news" / f"{symbol}.json"
    if not p.exists():
        return None
    try:
        from signal_news import clean_filings
        cleaned = clean_filings(_read(p, []), symbol=symbol)
        return next((x for x in cleaned if not x.get("isNoise")), None)
    except Exception:
        return None


def evaluate_alerts(
    rules: list[dict], days: int = 14, *, price_max_age_days: int = 7, today: date | None = None
) -> list[dict]:
    reg = _registry_map()
    scr = _screener_map()
    today = today or datetime.now(IST).date()
    cutoff = (today - timedelta(days=days)).isoformat()
    results = []

    for rule in rules or []:
        sym = rule.get("symbol", "")
        if sym not in reg:
            continue
        name = reg[sym][0]
        row = scr.get(sym, {})
        price = row.get("price")
        price_date = row.get("priceDate") or ""
        fv = row.get("arthaFv")
        upside = row.get("arthaUpside")
        rtype = rule.get("type")
        thresh = rule.get("threshold")
        triggered = False
        summary = ""
        link = f"/companies/{sym}"
        filing_date = ""
        filing_headline = ""

        stale = False
        if rtype in ("price_below", "price_above", "fair_value_upside"):
            try:
                age = (today - date.fromisoformat(price_date)).days
                stale = not 0 <= age <= price_max_age_days
            except (TypeError, ValueError):
                stale = True

        if stale:
            summary = f"Stale price (date: {price_date or 'missing'}). Alert suppressed."
        elif rtype == "price_below":
            if isinstance(price, (int, float)) and isinstance(thresh, (int, float)):
                triggered = price <= thresh
                summary = (
                    f"Close ₹{price:,.2f} ≤ ₹{thresh:,.2f} target"
                    if triggered else f"CMP ₹{price:,.2f} · Target ≤ ₹{thresh:,.2f}"
                )
            else:
                summary = f"Target ≤ ₹{thresh:,.2f}" if isinstance(thresh, (int, float)) else "Target price pending"
        elif rtype == "price_above":
            if isinstance(price, (int, float)) and isinstance(thresh, (int, float)):
                triggered = price >= thresh
                summary = (
                    f"Close ₹{price:,.2f} ≥ ₹{thresh:,.2f} target"
                    if triggered else f"CMP ₹{price:,.2f} · Target ≥ ₹{thresh:,.2f}"
                )
            else:
                summary = f"Target ≥ ₹{thresh:,.2f}" if isinstance(thresh, (int, float)) else "Target price pending"
        elif rtype == "fair_value_upside":
            if isinstance(upside, (int, float)) and isinstance(thresh, (int, float)):
                triggered = upside >= thresh
                summary = (
                    f"Artha Fair Value ₹{fv:,.0f} ({upside:+.1f}% upside ≥ {thresh:.1f}%)"
                    if isinstance(fv, (int, float)) else f"Artha upside {upside:+.1f}%"
                )
            else:
                summary = f"Target upside ≥ {thresh:.1f}% (coverage pending)" if isinstance(thresh, (int, float)) else "Coverage pending"
        elif rtype == "material_filing":
            latest = _latest_filing(sym)
            if latest:
                filing_date = str(latest.get("date") or "")[:16]
                filing_headline = latest.get("headline") or latest.get("category") or ""
                link = latest.get("url") or link
                triggered = filing_date[:10] >= cutoff if len(filing_date) >= 10 else False
                summary = f"[{latest.get('tag', 'Filing')}] {filing_headline}"
                if filing_date:
                    summary += f" ({filing_date[:10]})"
            else:
                summary = "Watching for new non-routine filings"

        results.append({
            "id": rule.get("id", ""),
            "symbol": sym,
            "name": name,
            "type": rtype,
            "threshold": thresh,
            "triggered": triggered,
            "stale": stale,
            "currentPrice": price,
            "priceDate": price_date,
            "arthaFv": fv,
            "arthaUpside": upside,
            "summary": summary,
            "link": link,
            "filingDate": filing_date,
            "filingHeadline": filing_headline,
        })
    return results


def format_digest_email(user_name: str, triggered: list[dict], site_url: str) -> tuple[str, str]:
    today = datetime.now(IST).strftime("%d %b %Y")
    subject = f"Artha Watchlist Alerts ({len(triggered)} triggered · {today})"
    lines = [
        f"Hello {user_name or 'Investor'},",
        "",
        f"Here are your triggered Artha alerts as of market close ({today}):",
        "",
    ]
    for it in triggered:
        url = it.get("link") or ""
        if url.startswith("/"):
            url = site_url.rstrip("/") + url
        lines.append(f"• {it['symbol']} ({it.get('name', '')}): {it['summary']}")
        if url:
            lines.append(f"  Open: {url}")
    lines.extend([
        "",
        f"Manage your watchlist and alert rules: {site_url.rstrip('/')}/watchlist",
        "",
        "— Artha Research",
    ])
    return subject, "\n".join(lines)
