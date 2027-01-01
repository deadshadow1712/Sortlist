"""Read-only inventory reports. Only use the selected snapshot, never fetch photos."""

import re
from collections import defaultdict
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, NamedStyle, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

# Use fonts shipped in the ReportLab wheel, also on the slim HA image.
_fonts = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(_fonts / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("Vera-Bold", str(_fonts / "VeraBd.ttf")))
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _title(test):
    stamp = datetime.now(timezone.utc).strftime("%d.%m.%Y · %H:%M UTC")
    return f"{'Testbestand' if test else 'Hauptbestand'}  ·  {stamp}"


def _places(inventory):
    by_place = defaultdict(list)
    for box in inventory["boxes"]:
        by_place[box["loc"]].append(box)
    for place in sorted(inventory["places"], key=lambda p: p["name"].casefold()):
        boxes = by_place[place["id"]]
        boxes.sort(key=lambda box: (len(box["code"]), box["code"]))
        yield place, boxes


def _counts(items):
    entries = units = unknown = missing = 0
    for item in items:
        entries += 1
        missing += item["missing"]
        if item["n"] is None:
            unknown += 1
        else:
            units += item["n"]
    return entries, None if entries and entries == unknown else units, unknown, missing


def _sheet(book, title, labels, widths):
    sheet = book.create_sheet(title)
    sheet.sheet_view.showGridLines = False
    sheet.freeze_panes = "B3"
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = Worksheet.PAPERSIZE_A4
    sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
    sheet.print_title_rows = "1:2"
    sheet.oddFooter.right.text = "Seite &P / &N"
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.merged_cells.add(f"A1:{get_column_letter(len(labels))}1")
    sheet.row_dimensions[1].height = 30
    sheet.row_dimensions[2].height = 24
    banner = WriteOnlyCell(sheet, value=f"Sortlist    /    {title}    ·    {book.properties.title}")
    banner.style = "title"
    sheet.append([banner])
    header = [WriteOnlyCell(sheet, value=label) for label in labels]
    for cell in header:
        cell.style = "heading"
    sheet.append(header)
    return sheet


def _append(sheet, values, index):
    row = []
    for value in values:
        cell = WriteOnlyCell(sheet)
        if isinstance(value, str):
            # Literal strings even for names starting with '=' or error tokens like '#REF!'.
            cell.value = _INVALID_XML.sub(" ", value)
            cell.data_type = "s"
        else:
            cell.value = value
        cell.style = "odd" if index % 2 else "even"
        row.append(cell)
    sheet.append(row)


def xlsx(inventory, *, test=False):
    """Filterable workbook. A blank amount is uncounted, a numeric zero stays zero."""
    book = Workbook(write_only=True)
    book.properties.creator = "Sortlist"
    book.properties.title = _title(test)
    for name, foreground, background in (("title", "FFFFFF", "182641"), ("heading", "FFFFFF", "315CE7"),
                                         ("odd", "182641", "FFFFFF"), ("even", "182641", "F0F5FF")):
        book.add_named_style(NamedStyle(
            name=name, font=Font(name="Calibri", color=foreground, size=14 if name == "title" else 11,
                                 bold=name in ("title", "heading")),
            fill=PatternFill("solid", fgColor=background),
            alignment=Alignment(vertical="center", wrap_text=True, indent=1)))
    counts = ("Einträge", "Stück", "Ohne Menge", "Vermisst")
    items = _sheet(book, "Gegenstände",
                   ("Bezeichnung", "Menge", "Kategorie", "Lagerort", "Kiste", "Kistenname", "Notiz",
                    "Vermisst", "Favorit", "Anschluss A", "Anschluss B", "Länge (cm)"),
                   (33, 14, 23, 24, 14, 26, 44, 16, 15, 20, 20, 18))
    boxes = _sheet(book, "Kisten", ("Kiste", "Kistenname", "Lagerort", "Stapel", "Position", *counts),
                   (16, 32, 27, 24, 16, 16, 14, 19, 16))
    places = _sheet(book, "Lagerorte", ("Lagerort", "Kürzel", "Kisten", *counts),
                    (38, 17, 15, 16, 15, 20, 16))
    item_count = box_count = 0
    for place_count, (place, group) in enumerate(_places(inventory), 1):
        contents = (i for box in group for i in box["items"])
        _append(places, (place["name"], place["prefix"], len(group), *_counts(contents)), place_count)
        for box in group:
            box_count += 1
            _append(boxes, (box["code"], box["name"], place["name"], box["stack"], box["position"],
                            *_counts(box["items"])), box_count)
            for i in box["items"]:
                item_count += 1
                _append(items, (i["name"], i["n"], i["category"], place["name"], box["code"], box["name"],
                                i["note"], "Ja" if i["missing"] else "Nein", "Ja" if i["favorite"] else "Nein",
                                i["connector_a"], i["connector_b"], i["length_cm"]), item_count)
    for sheet, count, last in ((items, item_count, "L"), (boxes, box_count, "I"),
                               (places, len(inventory["places"]), "G")):
        sheet.auto_filter.ref = f"A2:{last}{count + 2}"
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def _text(value):
    # Escape *before* adding our own formatting. Never interpret a note as ReportLab markup.
    return escape(" ".join(_INVALID_XML.sub(" ", value).split()))


def _details(item):
    parts = [item["connector_a"], item["connector_b"]]
    if item["length_cm"]:
        parts.append(f"{item['length_cm']} cm")
    return "<br/>".join(filter(None, (_text(" · ".join(filter(None, parts))), _text(item["note"]))))


def pdf(inventory, *, test=False):
    """A4 inventory. Keep each entry together and repeat its box after page breaks."""
    stream = BytesIO()
    doc = Canvas(stream, pagesize=A4, pageCompression=1)
    title = _title(test)
    doc.setTitle("Inventar · " + title)
    doc.setAuthor("Sortlist")
    width, height = A4
    left, right = 34, width - 34
    columns = (left + 8, 205, 264, 382, right)
    body = ParagraphStyle("body", fontName="Vera", fontSize=9, leading=12, textColor="#31405C")
    bold = ParagraphStyle("bold", parent=body, fontName="Vera-Bold", textColor="#182641")
    label = ParagraphStyle("label", parent=bold, textColor="#234DBD")
    quantity = ParagraphStyle("quantity", parent=bold, alignment=2)
    entries, units, unknown, missing = _counts(i for b in inventory["boxes"] for i in b["items"])
    if units is None:
        units = "—"

    def page():
        doc.setFillColor("#315CE7")
        doc.setFont("Vera-Bold", 17)
        doc.drawString(left, height - 46, "Sortlist")
        doc.setFillColor("#182641")
        doc.drawString(left + 86, height - 46, "Inventar")
        doc.setFont("Vera", 9)
        doc.drawRightString(right, height - 45, title)
        doc.drawString(left, height - 68, f"Lagerorte  {len(inventory['places'])}     Kisten  {len(inventory['boxes'])}"
                       f"     Einträge  {entries}     Stück  {units}     Ohne Menge  {unknown}     Vermisst  {missing}")
        doc.setFillColor("#182641")
        doc.roundRect(left, height - 106, right - left, 24, 4, fill=1, stroke=0)
        doc.setFillColor("#FFFFFF")
        doc.setFont("Vera-Bold", 9)
        doc.drawString(columns[0], height - 97, "Bezeichnung")
        doc.drawRightString(columns[2] - 12, height - 97, "Menge")
        doc.drawString(columns[2], height - 97, "Kategorie")
        doc.drawString(columns[3], height - 97, "Anschlüsse und Notiz")
        doc.setFillColor("#596984")
        doc.setFont("Vera", 8)
        doc.drawString(left, 29, "—  Ohne Mengenangabe     ·     Vermisste Gegenstände sind mitgezählt.")
        doc.drawRightString(right, 29, f"Seite {doc.getPageNumber()}")
        return height - 111

    y = page()
    for place, group in _places(inventory):
        for box in group or [None]:
            heading = [place["name"]]
            if box:
                heading += [box["code"], box["name"]]
                if box["stack"]:
                    heading.append(f"{box['stack']} · Position {box['position']}")
                if not box["items"]:
                    heading.append("Leer")
            else:
                heading.append("Keine Kisten")
            banner = Paragraph("   /   ".join(_text(part) for part in heading if part), label)
            banner_height = banner.wrap(right - left - 16, height)[1] + 13
            rows = box["items"] if box else []
            for index, item in enumerate(rows or [None]):
                cells, row_height = [], 0
                if item:
                    name = _text(item["name"])
                    flags = []
                    if item["favorite"]:
                        flags.append('<font color="#315CE7" size="8">Favorit</font>')
                    if item["missing"]:
                        flags.append('<font color="#B14122" size="8">Vermisst</font>')
                    if flags:
                        name += "<br/>" + " · ".join(flags)
                    values = (name, str(item["n"]) if item["n"] is not None else "—",
                              _text(item["category"]), _details(item))
                    for col, (text, style) in enumerate(zip(values, (bold, quantity, body, body))):
                        paragraph = Paragraph(text, style)
                        cell_height = paragraph.wrap(columns[col+1] - columns[col] - 12, height)[1]
                        cells.append((paragraph, columns[col], cell_height))
                        row_height = max(row_height, cell_height + 13)
                first = index == 0
                if y - row_height - (banner_height if first else 0) < 52:
                    doc.showPage()
                    y = page()
                    first = True
                if first:
                    y -= banner_height
                    doc.setFillColor("#EAF0FF")
                    doc.rect(left, y + 3, right - left, banner_height - 3, stroke=0, fill=1)
                    banner.drawOn(doc, left + 8, y + 8)
                for paragraph, x, cell_height in cells:
                    paragraph.drawOn(doc, x, y - cell_height - 6)
                y -= row_height
                doc.setStrokeColor("#DCDFE7")
                doc.line(left, y, right, y)
            y -= 5
    doc.save()
    return stream.getvalue()
