"""Signal cleaning, deduplication, tagging, and noise classification for NSE filings & news."""

from __future__ import annotations

import html
import re
from urllib.parse import urlsplit

MOJIBAKE_MAP = (
    ("Â®", "®"),
    ("Â©", "©"),
    ("Â°", "°"),
    ("Â ", " "),
    ("Â", ""),
    ("â€™", "’"),
    ("â€˜", "‘"),
    ("â€œ", "“"),
    ("â€\x9d", "”"),
    ("â€”", "—"),
    ("â€“", "–"),
    ("â‚¹", "₹"),
)

_LEAD_RE = re.compile(
    r"^.+?\bhas\s+(?:informed\s+the\s+Exchange(?:\s+(?:regarding|about|that))?|submitted\s+to\s+the\s+Exchange(?:,\s*)?)\s*",
    re.I,
)
_TITLED_RE = re.compile(r'\btitled\s*["“\'](.{6,160}?)["”\']', re.I)
_SENTENCE_SPLIT_RE = re.compile(
    r"(?<!\bLtd\.)(?<!\bPvt\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bMrs\.)(?<!\bDr\.)(?<!\bRs\.)(?<!\bNo\.)(?<!\bw\.e\.f\.)(?<=[.!?])\s+(?=[A-Z₹\"“])"
)
_SENIOR_ROLE_RE = re.compile(
    r"\b(?:md|managing director|ceo|chief executive|cfo|chief financial|chairman|chairperson|whole-?time director|president)\b",
    re.I,
)
_NOISE_TEXT_RE = re.compile(
    r"trading window|loss of share certificate|duplicate share certificate|postal ballot|"
    r"scrutinizer|reconciliation of share capital|certificate under regulation|"
    r"compliance certificate|investor grievance|statement of deviation|newspaper publication|"
    r"clarification.*price movement|spurt in volume|increase in volume",
    re.I,
)
_NOISE_CATEGORY_RE = re.compile(
    r"news verification|trading window|loss of share|certificate under reg|board meeting intimation",
    re.I,
)


def fix_text(text: str) -> str:
    s = html.unescape(" ".join(str(text or "").split()))
    for bad, good in MOJIBAKE_MAP:
        if bad in s:
            s = s.replace(bad, good)
    # Fix missing space after trademark symbol or 'inIndia' artifacts in source filings.
    s = re.sub(r"®(?=[A-Za-z])", "® ", s)
    return " ".join(s.split())


def canonical_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    u = re.sub(r"^https?://nsearchives\.nseindia\.in/", "https://nsearchives.nseindia.com/", u, flags=re.I)
    return u.split("#", 1)[0]


def valid_http_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return parsed.scheme in ("https", "http") and bool(parsed.netloc)
    except ValueError:
        return False


def classify_item(category: str, group: str, text: str, source_type: str = "filing") -> tuple[str, str, bool]:
    """Return (tag, signal_level, is_noise)."""
    if source_type == "news":
        return "Market News", "high", False

    cat_l = (category or "").lower()
    grp_l = (group or "").lower()
    txt_l = (text or "").lower()

    if _NOISE_CATEGORY_RE.search(cat_l) or _NOISE_TEXT_RE.search(txt_l):
        return "Ratings & Regulatory" if "verification" in cat_l or "rating" in cat_l else "Corporate Actions", "noise", True

    if "financial result" in txt_l or "outcome of board meeting" in cat_l or grp_l == "results":
        if "board meeting intimation" in cat_l and "result" not in txt_l and "dividend" not in txt_l:
            return "Earnings", "noise", True
        return "Earnings", "high", False

    if (
        "acquisition" in cat_l
        or "scheme of arrangement" in cat_l
        or "merger" in cat_l
        or "demerger" in cat_l
        or "bagging/receiving" in cat_l
        or "order" in cat_l and "contracts" in cat_l
        or "fund raising" in cat_l
        or "qip" in txt_l
        or grp_l == "deals"
    ):
        return "Deals & Orders", "high", False

    if any(w in cat_l for w in ("dividend", "bonus", "split", "buyback", "buy back", "rights issue")) or grp_l == "corporate actions":
        if "record date" in cat_l and not any(w in txt_l for w in ("dividend", "bonus", "split", "buyback", "re.", "rs.", "₹")):
            return "Corporate Actions", "noise", True
        return "Corporate Actions", "high", False

    if "investor presentation" in cat_l or "press release" in cat_l or grp_l == "press and presentations":
        has_titled = bool(_TITLED_RE.search(text))
        return "Presentations & Releases", "high" if has_titled or "investor presentation" in cat_l else "medium", False

    if any(w in cat_l for w in ("credit rating", "litigation", "action(s)", "order", "penalt")) or grp_l in ("ratings", "legal"):
        is_high = any(w in cat_l for w in ("revision", "action(s)", "litigation", "penalt"))
        return "Ratings & Regulatory", "high" if is_high else "medium", False

    if any(w in cat_l for w in ("appointment", "resignation", "cessation", "director", "management")) or grp_l == "leadership":
        if _SENIOR_ROLE_RE.search(text):
            return "Ratings & Regulatory", "high", False
        return "Ratings & Regulatory", "noise", True

    return "Ratings & Regulatory", "medium", False


def build_headline(category: str, text: str, explicit_title: str = "") -> str:
    if explicit_title and explicit_title.strip():
        return fix_text(explicit_title)[:150]

    titled = _TITLED_RE.search(text)
    if titled:
        return fix_text(titled.group(1)).rstrip(".,;:")[:150]

    stripped = _LEAD_RE.sub("", text).strip()
    stripped = re.sub(r"^(?:a|an|the)\s+", "", stripped, flags=re.I)
    if stripped and len(stripped) > 12 and stripped.lower() != (category or "").lower():
        first_clause = _SENTENCE_SPLIT_RE.split(stripped, maxsplit=1)[0].strip()
        first_clause = re.split(r"\s+-\s+|;\s+", first_clause, maxsplit=1)[0].strip().rstrip(".,;:")
        if len(first_clause) >= 14:
            first_clause = first_clause[0].upper() + first_clause[1:]
            return first_clause[:140] + ("…" if len(first_clause) > 140 else "")

    return fix_text(category) or "Exchange Disclosure"


def build_summary(raw_summary: str, text: str, category: str) -> str:
    explicit = fix_text(raw_summary)
    if explicit:
        sentences = _SENTENCE_SPLIT_RE.split(explicit)
        return " ".join(sentences[:3]).strip()

    cleaned = fix_text(text)
    cleaned = re.sub(r"\bhas informed the Exchange (?:regarding|about)\b", "announced", cleaned)
    cleaned = re.sub(r"\bhas informed the Exchange that\b", "reported that", cleaned)
    if cleaned:
        sentences = _SENTENCE_SPLIT_RE.split(cleaned)
        joined = " ".join(sentences[:3]).strip()
        return joined[:320] + ("…" if len(joined) > 320 else "")
    return fix_text(category) or "Corporate exchange disclosure."


def clean_filings(raw_items: list[dict], symbol: str = "", name: str = "", sector: str = "") -> list[dict]:
    """Deduplicate, normalize text/URLs, classify materiality, and tag filings/news."""
    deduped: dict[str, dict] = {}
    seen_text: dict[tuple[str, str], str] = {}

    for raw in raw_items or []:
        url_raw = raw.get("url") or raw.get("pdf") or ""
        url = canonical_url(url_raw)
        if not valid_http_url(url):
            continue

        raw_sum = (raw.get("summary") or "").strip()
        raw_txt = (raw.get("text") or "").strip()
        summary = build_summary(raw_sum, raw_txt, raw.get("category") or "")
        if not summary:
            continue

        date_str = str(raw.get("date") or "").strip()
        category = fix_text(raw.get("category") or "")
        group = fix_text(raw.get("group") or "")
        source_type = raw.get("sourceType") or "filing"
        publisher = fix_text(raw.get("publisher") or ("NSE Filing" if source_type == "filing" else "Market News"))
        clean_txt = fix_text(raw_txt or raw_sum)

        tag, signal, is_noise = classify_item(category, group, clean_txt, source_type=source_type)
        headline = build_headline(category, clean_txt, raw.get("headline") or raw.get("title") or "")

        text_sig = (date_str[:16], clean_txt.lower()[:72])
        dedupe_key = seen_text.get(text_sig) or url
        seen_text[text_sig] = dedupe_key

        candidate = {
            **raw,
            **({"symbol": symbol} if symbol else {}),
            **({"name": name} if name else {}),
            **({"sector": sector} if sector else {}),
            "date": date_str,
            "group": group,
            "category": category or tag,
            "tag": raw.get("tag") or tag,
            "signal": raw.get("signal") or signal,
            "isNoise": bool(raw["isNoise"]) if "isNoise" in raw else is_noise,
            "sourceType": source_type,
            "publisher": publisher,
            "headline": headline,
            "summary": summary,
            "url": url,
        }
        if raw.get("pdf"):
            candidate["pdf"] = url

        existing = deduped.get(dedupe_key)
        if existing:
            if candidate["category"] and candidate["category"] not in existing["category"]:
                existing["category"] = f"{existing['category']} · {candidate['category']}"
            # Prefer explicit curated summary or .com archive link when merging duplicates.
            if raw_sum and not existing.get("_had_explicit_summary"):
                existing.update(candidate)
                existing["_had_explicit_summary"] = True
            elif ".nseindia.com/" in url and ".nseindia.com/" not in existing["url"]:
                existing["url"] = url
                if "pdf" in existing:
                    existing["pdf"] = url
        else:
            candidate["_had_explicit_summary"] = bool(raw_sum)
            deduped[dedupe_key] = candidate

    result = []
    for item in deduped.values():
        item.pop("_had_explicit_summary", None)
        result.append(item)
    result.sort(key=lambda x: x.get("date") or "", reverse=True)
    return result
