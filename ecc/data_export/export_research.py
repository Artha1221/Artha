"""Export the prototype research views and the company registry as JSON for the website.

Run from repo root with a Python that has openpyxl: $PY ecc/data_export/export_research.py
The sections come from the same code that builds the Excel views, so the site and the workbooks always agree.
"""

import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
OUT = HERE.parent / "web" / "data"
sys.path[:0] = [str(ROOT / "test"), str(ROOT / "test_bank")]
from md_to_xlsx import parse, sections  # noqa: E402
from build_hdfc_bank_view import run, run_tests, sheets, research_lines  # noqa: E402
sys.path.insert(0, str(HERE.parent / 'web'))
from research_forward import sections as forward_sections  # noqa: E402

LOCAL_LINK = re.compile(r"\[([^\]]+)\]\((?!https?:)[^)]*\)")  # links to repo files the site doesn't serve
IT = {"BSOFT": "Birlasoft", "ZENSARTECH": "Zensar", "ECLERX": "eClerx"}
MEANINGS = json.loads((HERE.parent / "content" / "ratio_meanings.json").read_text(encoding="utf-8"))
# Internal build-progress notes stay in the workbooks but not on the public site.
INTERNAL_ROWS = ("| Pilot status |", "| Gate / Sources |")
PILOT = re.compile(r"\s*\b(for|in) (the|this) pilot\b| pilot(?=:)")


SEP = re.compile(r"^\|[\s|:-]+\|$")
EXPLAINED = ("what it means", "read it as", "meaning")


def split_tables(lines):
    """Insert a blank line where a new table's header follows another table directly, so each is its own table."""
    out = []
    for i, line in enumerate(lines):
        if out and out[-1].startswith("|") and line.startswith("|") and i + 1 < len(lines) and SEP.match(lines[i + 1].strip()) \
                and not SEP.match(line.strip()):
            out.append("")
        out.append(line)
    return out


def with_meanings(lines):
    """Add a 'What it means' column after the first column of a table whose rows are mostly known ratios,
    unless the table already explains its rows. Every row of such a table gets a meaning (a test checks)."""
    lines, out, i = split_tables(lines), [], 0
    while i < len(lines):
        j = i
        while j < len(lines) and lines[j].startswith("|"):
            j += 1
        block = lines[i:j] or [lines[i]]
        rows = [r.split("|")[1].strip() for r in block[2:]]
        explained = any(h.strip().lower() in EXPLAINED for h in block[0].split("|")) if block[0].startswith("|") else True
        if len(block) > 2 and not explained and sum(r in MEANINGS for r in rows) * 2 >= len(rows):
            def add(row, text):
                cells = row.split("|")
                return "|".join(cells[:2] + [f" {text} "] + cells[2:])
            block = [add(block[0], "What it means"), add(block[1], "---")] + \
                    [add(r, MEANINGS.get(r.split("|")[1].strip(), "")) for r in block[2:]]
        out += block
        if len(block) > 1 and j < len(lines) and lines[j].strip():
            out.append("")  # without a blank line markdown swallows the note below a table as an extra row
        i = max(j, i + 1)
    return out


RUPEE = re.compile(r"\bRs\.? ?(?=\d)")
RUPEE_UNIT = re.compile(r"\bRs\.? (?=(crore|billion|lakh|million|thousand)\b)")


def rupees(line):
    """Rs 692.80 -> ₹692.80 and Rs crore -> ₹ crore in the text, never inside a link target."""
    parts = re.split(r"(\]\([^)]*\))", line)
    return "".join(x if x.startswith("](") else RUPEE_UNIT.sub("₹ ", RUPEE.sub("₹", x)) for x in parts)


def section(name, title, lines):
    lines = "\n".join(lines).splitlines()  # sheets() returns whole tables as single multi-line strings
    # one currency style on the site: ₹692.80 and ₹ crore, not Rs; link targets are left alone
    lines = [rupees(l) for l in lines]
    lines = with_meanings([PILOT.sub("", l) for l in lines if not l.startswith(INTERNAL_ROWS)])
    return {"name": name, "title": PILOT.sub("", title),
            "markdown": LOCAL_LINK.sub(r"\1", "\n".join(lines)).strip()}


HDFC_SHARED = ("Profile and quote", "Peer screen", "Deposits and funding", "Capital", "Subsidiaries", "Regulation and policy")


def hdfc():
    """HDFC Bank's own workbook view, plus the tabs every other bank page has (from bank_view.py and the banking-wide sections),
    in the bank page order. Its workbook-only Fields tab goes just before Sources."""
    out = [section(*s) for s in sheets(run(), run_tests()) if s[0] != "Gate"]
    out += [section(*s) for s in parse(HERE.parent / "content" / "HDFCBANK_observations.md")[1:]]
    shared = {s["name"]: s for p in (BANKS / "generated" / "HDFCBANK.md", BANKS / "_sector.md") for s in (section(*x) for x in parse(p)[1:])}
    out += [shared[name] for name in HDFC_SHARED]
    order = [name or "Subsidiaries" for name in BANK_ORDER]
    return sorted(out, key=lambda s: order.index(s["name"]) if s["name"] in order else order.index("Sources") - 0.5)


def it_view(symbol, all_sections):
    """One company's page: shared peer sections plus its own, without subsections about the other two."""
    others = [s for c, s in IT.items() if c != symbol]
    out = []
    for name, title, lines in all_sections:
        if name == "Charts" or any(o in title for o in others):  # the site draws its own interactive chart
            continue
        keep, kept = True, []
        for line in lines:
            if line.startswith("### "):
                keep = not any(o in line for o in others)
            if name == 'Forecast' and any(re.match(r'\|\s*' + other + r'\s*\|', line) for other in IT if other != symbol):
                continue
            # one-line banners about another company (e.g. "**Input reconciliation — Zensar:** ...") stay on that company's page
            if keep and not (line.startswith("**") and any(o in line.split(":**")[0] for o in others)):
                kept.append(line)
        out.append(section(name, title, kept))
    return out


METALS = HERE.parent / "content" / "metals"


# Hand-written research (Summary, Observations, subsector tabs, Prospects and risks, Sources) interleaved with the
# analysis built from NSE filings by metals_view.py, in the same order as the bank and IT pages.
METALS_ORDER = ["Summary", "Profile and quote", "Observations", None, "Peer screen", "Quarterly", "Annual", "Balance sheet",
                "Cash flow", "Ratios", "Forecast", "Valuation", "Scenarios", "Reconciliation", "Research",
                "Prospects and risks", "Policy and trade", "Sources"]


def sector_view(path, folder=METALS, order=METALS_ORDER):
    """A Metals & Mining or Healthcare page; None in the order marks where the company's own subsector tabs go."""
    generated = folder / "generated" / path.name
    secs = [section(*s) for p in (path, generated, folder / "_sector.md") if p.exists() for s in parse(p)[1:]]
    by_name = {s["name"]: s for s in secs}
    own = [s for s in secs if s["name"] not in order]
    return [x for name in order for x in (own if name is None else [by_name[name]] if name in by_name else [])]


HEALTHCARE = HERE.parent / "content" / "healthcare"
# The metals order, with the healthcare policy tab in the place of metals' policy and trade.
HEALTHCARE_ORDER = [x if x != "Policy and trade" else "Regulation and policy" for x in METALS_ORDER]
CONSTRUCTION = HERE.parent / "content" / "construction"
IT_SERVICES = HERE.parent / 'content' / 'it-services'
FINANCIAL_SERVICES = HERE.parent / 'content' / 'financial-services'
IT_ORDER = ['Summary', 'Profile and quote', 'Observations', None, 'Peer screen', 'Quarterly', 'Annual',
            'Balance sheet', 'Cash flow', 'Ratios', 'Forecast', 'Valuation', 'Scenarios', 'Reconciliation',
            'Research', 'Prospects and risks', 'Regulation and policy', 'Sources']


def it_services_page(path, previous):
    by_name = {}
    for item in previous:
        if item['name'] == 'Forecast' or 'input reconciliation' in item['name'] or 'valuation sensitivity' in item['name']:
            by_name[item['name']] = {**item, 'markdown': 'Saved model reference: original FY26 inputs and original model price date; not updated to the latest operating quarter.\n\n' + item['markdown']}
    for source in (path, IT_SERVICES/'generated'/path.name, IT_SERVICES/'_sector.md'):
        for item in (section(*s) for s in parse(source)[1:]):
            if item['name'] in by_name and item['name'] in ('Sources', 'Forecast', 'Reconciliation'):
                by_name[item['name']]['markdown'] += '\n\n' + item['markdown']
            else:
                by_name[item['name']] = item
    if 'Summary' in by_name and 'Observations' in by_name:
        intro = by_name['Summary']['markdown'].split('\n\n', 1)[0]
        by_name['Observations']['markdown'] = intro + '\n\n' + by_name['Observations']['markdown']
    own = [s for name,s in by_name.items() if name not in IT_ORDER]
    return [item for name in IT_ORDER for item in (own if name is None else [by_name[name]] if name in by_name else [])]


BANKS = HERE.parent / "content" / "banks"
# Same order as the HDFC Bank page, plus the sections every bank page adds; None marks the bank's own subsector tabs.
BANK_ORDER = ["Summary", "Profile and quote", "Observations", "Peer screen", "Deposits and funding", "Loan mix", "Asset quality", "Capital", None,
              "Quarterly", "Annual", "Ratios", "Forecast", "Valuation", "Scenarios", "Reconciliation", "Research", "Prospects and risks",
              "Regulation and policy", "Sources"]


def bank_page(path, folder=BANKS, order=BANK_ORDER):
    """A bank page: hand-written research, the analysis built by bank_view.py and the shared banking sections. A section in both
    the hand-written and generated files (Summary, Sources) shows the hand-written text first."""
    by_name, own = {}, []
    # Reviewed PDF statements supersede the older automated extraction placeholders for these sections.
    reviewed = {'Balance sheet', 'Reconciliation'} if folder == FINANCIAL_SERVICES and path.stem == 'MCX' else set()
    for p in (path, folder / "generated" / path.name, folder / "_sector.md"):
        for s in (section(*x) for x in parse(p)[1:]):
            if s["name"] in by_name:
                if p != path and s['name'] in reviewed:
                    continue
                by_name[s["name"]]["markdown"] += "\n\n" + s["markdown"]
            else:
                by_name[s["name"]] = s
                own += [s] if s["name"] not in order else []
    if folder == FINANCIAL_SERVICES and 'Summary' in by_name and 'Observations' in by_name:
        by_name['Observations']['markdown'] = by_name['Summary']['markdown'].split('\n\n',1)[0] + '\n\n' + by_name['Observations']['markdown']
    return [x for name in order for x in (own if name is None else [by_name[name]] if name in by_name else [])]


def views():
    it = sections()
    previous_it = {symbol: it_view(symbol, it) for symbol in IT}
    services = {p.stem: it_services_page(p, previous_it.get(p.stem, [])) for p in sorted(IT_SERVICES.glob('[A-Z]*.md'))}
    metals = {p.stem: sector_view(p) for p in sorted(METALS.glob("[A-Z]*.md"))}
    healthcare = {p.stem: sector_view(p, HEALTHCARE, HEALTHCARE_ORDER) for p in sorted(HEALTHCARE.glob("[A-Z]*.md"))}
    banks = {p.stem: bank_page(p) for p in sorted(BANKS.glob("[A-Z]*.md"))}
    construction = {p.stem: sector_view(p, CONSTRUCTION, HEALTHCARE_ORDER) for p in sorted(CONSTRUCTION.glob("[A-Z]*.md"))}
    financial = {p.stem: bank_page(p, FINANCIAL_SERVICES, IT_ORDER) for p in sorted(FINANCIAL_SERVICES.glob('[A-Z0-9]*.md'))}
    result = {"HDFCBANK": hdfc(), **previous_it, **metals, **banks, **healthcare, **construction, **services, **financial}
    library = json.loads((HERE.parent/'content/research_papers.json').read_text(encoding='utf-8'))
    for symbol,secs in result.items():
        if symbol not in library['companies']:
            continue
        position = next(i for i,s in enumerate(secs) if s['name']=='Research')
        for item in secs:
            if item['name'] == 'Research':
                title = 'Reading guide' if symbol in services or symbol in financial else 'Company documents'
                item['name'] = item['title'] = title
        entries = [library['papers'][key] for key in library['companies'][symbol]]
        research = section('Research','Research papers and summaries',[
            'Published research with summaries and links to the original publisher. Scope distinguishes company reports, sector research and historical methodology papers. Dates and access terms apply to each source.',
            '',*research_lines(entries)])
        secs.insert(position+1,research)
    forward = json.loads((HERE.parent/'content/forward_research.json').read_text(encoding='utf-8'))
    return {symbol: forward_sections(symbol, secs, forward) for symbol, secs in result.items()}


def export_reviewed_sources(out=OUT):
    """Publish reviewed facts verbatim, retaining per-fact basis, units and unresolved nulls."""
    payload = {}
    for source in sorted((HERE/'reviewed_sources').glob('*.json')):
        fixture = json.loads(source.read_text(encoding='utf-8'))
        symbol = fixture['symbol']
        if not re.fullmatch(r'[A-Z0-9&.-]+',symbol) or symbol in payload:
            raise ValueError('Invalid or duplicate reviewed-source symbol')
        if fixture.get('schema_version') != 1 or not isinstance(fixture.get('facts'),list):
            raise ValueError('Unsupported reviewed-source schema')
        payload[symbol] = fixture
    encoded = json.dumps(payload,ensure_ascii=False,allow_nan=False)
    out.mkdir(parents=True,exist_ok=True)
    (out/'reviewed_source_facts.json').write_text(encoded+'\n',encoding='utf-8')
    return payload


def main():
    rows = list(csv.DictReader((ROOT / "companies" / "registry.csv").open(encoding="utf-8")))
    by_symbol = {r["ticker"].removesuffix(".NS"): r for r in rows}
    research = views()
    export_reviewed_sources()
    (OUT / 'forward_research.json').write_text((HERE.parent/'content/forward_research.json').read_text(encoding='utf-8'), encoding='utf-8')
    (OUT / "research").mkdir(parents=True, exist_ok=True)
    for symbol, secs in research.items():
        assert any(s["name"] == "Observations" for s in secs), f"{symbol} has no Observations section"
        r = by_symbol[symbol]
        (OUT / "research" / f"{symbol}.json").write_text(json.dumps(
            {"symbol": symbol, "name": r["name"], "sector": r["sector"], "subtype": r["subtype"], "sections": secs},
            ensure_ascii=False), encoding="utf-8")
    registry = [[s, r["name"], r["sector"], r["subtype"], s in research] for s, r in by_symbol.items()]
    (OUT / "registry.json").write_text(json.dumps(registry, ensure_ascii=False), encoding="utf-8")
    # Readable business-type names for the home page's sector sections.
    sys.path.insert(0, str(ROOT / "companies"))
    from taxonomy import SUBTYPES
    (OUT / "subtypes.json").write_text(json.dumps({k: v["label"] for k, v in SUBTYPES.items()}, ensure_ascii=False), encoding="utf-8")
    if (CONSTRUCTION / 'notes.json').exists():
        notes = json.loads((CONSTRUCTION / 'notes.json').read_text(encoding='utf-8'))
        (OUT / 'construction_profiles.json').write_text(json.dumps({s: n['model'] for s,n in notes.items()}, ensure_ascii=False), encoding='utf-8')
        (OUT / 'construction_execution.json').write_text((CONSTRUCTION/'execution_inputs.json').read_text(encoding='utf-8'),encoding='utf-8')
    print(f"Wrote {OUT}: registry of {len(registry)} companies; research views for {', '.join(research)}")


if __name__ == "__main__":
    main()
