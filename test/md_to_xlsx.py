"""Convert it_services_research_view.md into a formatted Excel workbook (one sheet per section).

Run: python test/md_to_xlsx.py
"""

import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HERE = Path(__file__).parent
SRC = HERE / "it_services_research_view.md"
QUAL = HERE / "it_services_qualitative.md"
OUT = HERE / "it_services_research_view.xlsx"

LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
NUM = re.compile(r"^[+\-−]?[\d,]+(\.\d+)?$")
PCT = re.compile(r"^[+\-−]?\d+(\.\d+)?\s?%$")
SHORT = {"Birlasoft Ltd": "Birlasoft", "Zensar Technologies Ltd": "Zensar", "eClerx Services Ltd": "eClerx",
         "Automated observations and research checks": "Observations",
         "Three-company peer screen": "Peer screen", "Forecast and price requirements": "Forecast"}

FONT = "Arial"
TITLE = Font(name=FONT, bold=True, size=14, color="1F3864")
H3 = Font(name=FONT, bold=True, size=11, color="1F3864")
HEAD = Font(name=FONT, bold=True, color="FFFFFF")
HEAD_FILL = PatternFill("solid", fgColor="1F3864")
BAND = PatternFill("solid", fgColor="EEF2F8")
BODY = Font(name=FONT, size=10)
NOTE = Font(name=FONT, size=9, italic=True, color="595959")
LINK_FONT = Font(name=FONT, size=10, color="0563C1", underline="single")
THIN = Border(bottom=Side(style="thin", color="D0D7E5"))
ALERT = Font(name=FONT, size=10, bold=True, color="C00000")
ALERT_FILL = PatternFill("solid", fgColor="FDE2E2")


def plain(text):
    return LINK.sub(r"\1", text).replace("**", "").replace("`", "")


def value(text):
    t = plain(text).strip()
    if NUM.match(t):
        fmt = "#,##0.00;(#,##0.00)" if "." in t else "#,##0;(#,##0)"
        return float(t.replace(",", "").replace("−", "-")), fmt
    if PCT.match(t):
        return float(t.replace("%", "").replace("−", "-").strip()) / 100, "0.0%;(0.0%)"
    return t, None


def sheet_name(heading):
    name = heading.split(":")[0]
    return SHORT.get(name, name)[:31]


def write_sheet(ws, title, lines):
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A1"].font = title, TITLE
    row, widths = 3, {}
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|"):
            table = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in re.split(r"(?<!\\)\|", lines[i].strip())[1:-1]]
                if not all(set(c) <= set("-:") for c in cells):
                    table.append(cells)
                i += 1
            for r, cells in enumerate(table):
                for c, raw in enumerate(cells, 1):
                    v, fmt = (plain(raw), None) if r == 0 or c == 1 else value(raw)
                    cell = ws.cell(row=row, column=c, value=v)
                    link = LINK.search(raw)
                    if r == 0:
                        cell.font, cell.fill = HEAD, HEAD_FILL
                        cell.alignment = Alignment(wrap_text=True, vertical="center")
                    else:
                        cell.font = LINK_FONT if link else (Font(name=FONT, size=10, bold=True) if c == 1 else BODY)
                        if link:
                            cell.hyperlink = link.group(2)
                        if r % 2 == 0:
                            cell.fill = BAND
                        cell.border = THIN
                        cell.alignment = Alignment(wrap_text=True, vertical="top",
                                                   horizontal="right" if fmt else "left")
                        if fmt:
                            cell.number_format = fmt
                        if "MISMATCH" in raw:
                            cell.font, cell.fill = ALERT, ALERT_FILL
                    widths[c] = max(widths.get(c, 0), min(len(str(v)), 45 if c == 1 else 50))
                row += 1
            row += 1
            continue
        if line.startswith("### "):
            ws.cell(row=row, column=1, value=line[4:]).font = H3
            row += 1
        elif line.startswith("!["):
            img = HERE / LINK.search(line[1:]).group(2)
            pic = Image(img)
            pic.width, pic.height = pic.width * 0.6, pic.height * 0.6
            ws.add_image(pic, f"A{row}")
            row += int(pic.height / 20) + 2
        elif line:
            cell = ws.cell(row=row, column=1, value=plain(line))
            cell.font = ALERT if "MISMATCH" in line else NOTE
            if "MISMATCH" in line:
                cell.fill = ALERT_FILL
            if link := LINK.search(line):  # first link in the note becomes clickable
                cell.hyperlink = link.group(2)
            row += 2
        i += 1
    for c, w in widths.items():
        ws.column_dimensions[ws.cell(row=1, column=c).column_letter].width = max(w + 2, 10)
    if not widths:
        ws.column_dimensions["A"].width = 120


def parse(path):
    text = path.read_text(encoding="utf-8").splitlines()
    sections, current = [], ["Summary", text[0].lstrip("# "), []]
    for line in text[1:]:
        if line.startswith("## "):
            sections.append(current)
            current = [sheet_name(line[3:]), line[3:], []]
        else:
            current[2].append(line)
    sections.append(current)
    return sections


def sections():
    sections = parse(SRC)
    # Summary sheet only holds the capture note; merge it into the first real sheet.
    first = sections.pop(0)
    sections[0][2] = first[2] + sections[0][2]
    sections[0][1] = first[1]
    # Hand-written research replaces same-named sheets (e.g. Observations) and appends the rest.
    by_name = {s[0]: s for s in sections}
    for name, title, lines in parse(QUAL)[1:]:
        if name in by_name:
            by_name[name][1:] = [title, lines]
        else:
            sections.append([name, title, lines])
    return sections


def main():
    wb = Workbook()
    wb.remove(wb.active)
    for name, title, lines in sections():
        write_sheet(wb.create_sheet(name), title, lines)
    wb.save(OUT)
    print(f"Wrote {OUT}: {', '.join(wb.sheetnames)}")


if __name__ == "__main__":
    main()
