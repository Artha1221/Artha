"""Public IPO directory and issuer research, rendered from the saved export."""
from datetime import date
from html import escape
from urllib.parse import quote, urlsplit

import site_pages as pages

STATUS = {"open": "Open Now", "upcoming": "Upcoming", "closed": "Closed", "listed": "Listed"}
INVESTORS = (("preIpoInvestors", "Pre-IPO"), ("anchorInvestors", "Anchor"))
STYLE = """<style>
.ipos-page main { overflow-wrap:anywhere }
.ipos-page main :is(h1,h2) { max-width:none; font-family:var(--font-display,"Host Grotesk",sans-serif) }
.ipos-page .breadcrumbs { background:none; border:0; font-size:14px }
.ipos-page .ipo-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:20px; margin-top:22px }
.ipos-page .ipo-row { display:flex; align-items:center; flex-wrap:wrap; gap:8px }
.ipos-page .ipo-title { display:flex; justify-content:space-between; align-items:start; gap:12px }
.ipos-page .ipo-title .api-pill { flex:none }
.ipos-page .api-pill.ipo-open { color:var(--ac-good); background:var(--ac-good-bg); border-color:var(--ac-good-border) }
.ipos-page .ipo-row .api-pill { font:500 13px/1.4 var(--font-ui); max-width:100% }
.ipos-page .ipo-filters { padding:0; border:none; margin:24px 0 0; min-width:0 }
.ipos-page .ipo-filters .btn:has(:checked) { background:var(--ac-accent); color:var(--ac-accent-ink) }
.ipos-page .ipo-filters .btn:has(:disabled) { color:var(--ac-muted); cursor:default }
.ipos-page .ipo-filters label:has(:focus-visible) { outline:2px solid var(--ac-accent); outline-offset:3px }
.ipos-page .ipo-filters:has([value=open]:checked) + .ipo-grid > :not([data-status=open]),
.ipos-page .ipo-filters:has([value=upcoming]:checked) + .ipo-grid > :not([data-status=upcoming]),
.ipos-page .ipo-filters:has([value=closed]:checked) + .ipo-grid > :not([data-status=closed]),
.ipos-page .ipo-filters:has([value=listed]:checked) + .ipo-grid > :not([data-status=listed]) { display:none }
.ipos-page article, .ipos-page .ac-card, .ipos-page .table-wrap { min-width:0; max-width:100% }
.ipos-page article { display:flex; flex-direction:column; align-items:stretch }
.ipos-page .ipo-facts { display:flex; flex-wrap:wrap; gap:12px 32px; margin:4px 0 16px; padding:14px 0; border-block:1px solid var(--ac-border) }
.ipos-page .ipo-facts dd { margin:3px 0 0; font:500 17px/1.4 var(--font-mono,"IBM Plex Mono",monospace) }
.ipos-page .ipo-tags { margin-bottom:14px }
.ipos-page .ipo-action { margin-top:auto; align-self:start }
.ipos-page .api-table :is(th, td), .ipos-page .api-table td:nth-child(2):last-child { min-width:0; white-space:normal }
.ipos-page .api-table th { text-align:left }
.ipos-page .api-table td { text-align:right }
.ipos-page .api-table tr:last-child th { border-bottom:0 }
.ipos-page .ipo-source { margin-top:20px }
@media (max-width: 860px) {
  .ipos-page .ipo-grid { grid-template-columns:minmax(0,1fr) }
  .ipos-page main .btn { min-height:44px; font-size:16px }
}
@media (max-width: 480px) {
  .ipos-page .ipo-title { flex-direction:column; gap:2px; margin-bottom:12px }
  .ipos-page .ipo-filters { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)) }
  .ipos-page .api-table :is(th, td) { padding:10px 10px; font-size:13px }
}
</style>"""


def _data(loader):
    data = (loader or pages.load)("ipos.json") or {}
    as_of = data.get("updatedAt")
    rows = []
    for row in data.get("ipos", []):
        # Keep unmatched research accessible without advertising an expired offer after a partial refresh.
        status = row.get("status")
        if as_of and status in ("open", "upcoming") and row.get("closeDate") and row["closeDate"] < as_of:
            row = dict(row, status="closed")
        elif as_of and status == "upcoming" and row.get("openDate") and row["openDate"] <= as_of:
            row = dict(row, status="unconfirmed")
        elif as_of and status == "listed" and row.get("listingDate") and row["listingDate"] > as_of:
            row = dict(row, status="closed")
        rows.append(row)
    return {**data, "ipos": rows}


def _text(value):
    return escape(str(value)) if value not in (None, "") else "—"


def _date(value):
    try:
        return date.fromisoformat(value).strftime("%d %b %Y").lstrip("0")
    except (TypeError, ValueError):
        return _text(value)


def _size(row):
    amount = row.get("issueSizeCr")
    if isinstance(amount, (int, float)):
        return f"₹{amount:,} cr"
    return _text(amount)


def _note(data):
    parts = ["As of " + _date(data["updatedAt"])] if data.get("updatedAt") else []
    parts.extend(_text(v) for v in (data.get("source"), data.get("dataNote")) if v)
    return '<p class="ac-muted">' + " · ".join(parts) + '</p>' if parts else ""


def _path(row):
    return "/ipos/" + quote(row["slug"], safe="")


def _heading(row, tag):
    status = row["status"]
    label = STATUS.get(status, "Bidding closed" if status == "closed" else "Status unconfirmed")
    return (f'<div class="ipo-title"><{tag}>{_text(row["name"])}</{tag}>'
            f'<span class="api-pill ipo-{escape(status)}">{label}</span></div>')


def _pills(values):
    return "".join(f'<span class="api-pill">{_text(v)}</span>' for v in values)


def _card(row):
    tags = [f"{label} · {v}" for key, label in INVESTORS for v in (row.get(key) or [])[:1]]
    if isinstance(row.get("subscriptionTimes"), (int, float)) and row["subscriptionTimes"] > 0:
        tags.insert(0, f"{row['subscriptionTimes']}× subscribed")
    if row.get("exchange") == "NSE SME":
        tags.append("SME")
    listing = "Listed" if row["status"] == "listed" else "Expected listing"
    summary = f"<p>{_text(row['summary'])}</p>" if row.get("summary") else ""
    tags_html = f'<div class="ipo-row ipo-tags">{_pills(tags)}</div>' if tags else ""
    return f"""<article class="ac-card" data-status="{escape(row['status'])}">
{_heading(row, 'h2')}
{summary}
<dl class="ipo-facts">
<div><dt class="ac-muted">Price band</dt><dd>{_text(row.get('priceBand'))}</dd></div>
<div><dt class="ac-muted">Issue size</dt><dd>{_size(row)}</dd></div>
</dl>
<p>Offer window <span class="mono">{_date(row.get('openDate'))} – {_date(row.get('closeDate'))}</span><br>
{listing} <span class="mono">{_date(row.get('listingDate'))}</span></p>
{tags_html}
<a class="btn ipo-action" href="{_path(row)}">View IPO<span class="visually-hidden"> for {_text(row['name'])}</span></a>
</article>"""


def ipos_index_page(data_loader=None):
    data = _data(data_loader)
    rows = data.get("ipos", [])
    filters = []
    for key, label in {"all": "All", **STATUS}.items():
        count = len(rows) if key == "all" else sum(r["status"] == key for r in rows)
        state = " checked" if key == "all" else " disabled" if not count else ""
        filters.append(f'<label class="btn"><input class="visually-hidden" type="radio" name="ipo-status" '
                       f'value="{key}"{state}>{label} <span class="mono">{count}</span></label>')
    title = "Indian IPOs"
    cards = "".join(_card(r) for r in rows) or "<p>No IPOs in current export.</p>"
    body = f"""{STYLE}<h1>{escape(title)}</h1>
<fieldset class="ipo-row ipo-filters"><legend class="visually-hidden">Filter by IPO status</legend>
{''.join(filters)}</fieldset><div class="ipo-grid">{cards}</div>"""
    return pages.simple(f"{title} | Artha", "Indian Mainboard & SME IPO terms, dates, business summaries, investors, and peers.", "/ipos", body, page="artha-chrome ipos-page")


def _terms(row):
    listing = "Listing date" if row["status"] == "listed" else "Expected listing"
    values = [("Price band", _text(row.get("priceBand"))), ("Issue size", _size(row)),
              ("Lot size", _text(row.get("lotSize"))), ("Opens", _date(row.get("openDate"))),
              ("Closes", _date(row.get("closeDate"))), (listing, _date(row.get("listingDate")))]
    if row.get("subscriptionTimes") is not None:
        values.append(("Subscription", _text(row["subscriptionTimes"]) + "×"))
    return "".join(f'<tr><th scope="row">{label}</th><td class="mono">{value}</td></tr>'
                   for label, value in values)


def _source(url):
    if not url:
        return ""
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return ""
    except ValueError:
        return ""
    return f'<p class="ipo-source"><a href="{escape(url)}">View offer document</a></p>'


def ipo_detail_page(slug, data_loader=None):
    data = _data(data_loader)
    row = next((r for r in data.get("ipos", []) if r["slug"] == slug), None)
    if row is None:
        return None

    name, path = row["name"], _path(row)
    crumbs = pages.breadcrumbs([("Home", "/"), ("IPOs", "/ipos"), (name, path)])
    identity = " · ".join(_text(row[k]) for k in ("symbol", "exchange", "issueType", "sector") if row.get(k))
    identity_html = f'<p class="mono">{identity}</p>' if identity else ""
    investors = ""
    for key, label in INVESTORS:
        if row.get(key):
            investors += f'<h3>{label} investors</h3><div class="ipo-row ipo-tags">{_pills(row[key])}</div>'
    names = {r[0]: r[1] for r in pages.registry()}
    peers = "".join(f'<a href="{pages.company_url(s)}">{_text(names[s])} ({_text(s)})</a>'
                    for s in row.get("peerSymbols") or [] if s in names)
    about_text = row.get("whatTheyBuild") or row.get("summary")
    about_products = f'<div class="ipo-row">{_pills(row["products"])}</div>' if row.get("products") else ""
    about_card = (f'<section class="ac-card"><h2>What the company builds &amp; sells</h2>'
                  f'{"<p>" + _text(about_text) + "</p>" if about_text else ""}{about_products}</section>'
                  if (about_text or about_products) else "")
    inv_card = f'<section class="ac-card"><h2>Pre-IPO &amp; Anchor Investors</h2>{investors}</section>' if investors else ""
    peer_card = f'<section class="ac-card"><h2>Artha Peer Comparisons</h2><div class="api-console">{peers}</div></section>' if peers else ""
    description = row.get("summary") or f"Offer terms and dates for {name}."
    body = f"""{STYLE}{crumbs}{_heading(row, 'h1')}{identity_html}
<div class="ipo-grid">
<section class="ac-card"><h2>Issue details</h2>
<div class="table-wrap"><table class="api-table" aria-label="Issue details"><tbody>{_terms(row)}</tbody></table></div>
{_source(row.get('drhpUrl'))}</section>
{about_card}{inv_card}{peer_card}
</div>"""
    return pages.simple(f"{name} IPO | Artha", description, path, body, page="artha-chrome ipos-page")
