import io
import xml.etree.ElementTree as ET
from datetime import date

from docx import Document
from docx.shared import RGBColor
from openpyxl import Workbook
from openpyxl.styles import Font


def stock_status(item):
    qty = item.get("quantity", 0) or 0
    try:
        threshold = max(0, int(str(item.get("low_stock", 0)).strip()))
    except (TypeError, ValueError):
        threshold = 0
    if qty <= 0:
        return "Out of Stock"
    if threshold > 0 and qty <= threshold:
        return "Low Stock"
    return "In Stock"


def _norm(item):
    return {
        "id": item.get("id"),
        "name": str(item.get("name", "")).strip(),
        "quantity": item.get("quantity", 0) or 0,
        "price": item.get("price", 0) or 0,
        "category": str(item.get("category", "") or "Other").strip() or "Other",
        "low_stock": item.get("low_stock", 0),
        "status": stock_status(item),
    }


def make_extra(name, quantity=1, category="Other"):
    return {
        "id": None,
        "name": str(name).strip(),
        "quantity": quantity,
        "price": 0,
        "category": str(category or "Other").strip() or "Other",
        "low_stock": 0,
        "status": "Added",
        "extra": True,
    }


def sort_rows(rows):
    return sorted(rows, key=lambda r: (r["category"].lower(), r["name"].lower()))


def select_items(items, mode):
    rows = [_norm(i) for i in items]
    if mode == "shopping":
        rows = [r for r in rows if r["status"] != "In Stock"]
    return sort_rows(rows)


def _group(rows):
    groups = {}
    for r in sort_rows(rows):
        groups.setdefault(r["category"], []).append(r)
    return groups


def row_label(row, mode):
    if row.get("extra"):
        return f'{row["name"]} x{row["quantity"]}'
    if mode == "shopping":
        if row["status"] == "Out of Stock":
            return f'{row["name"]} - out of stock'
        return f'{row["name"]} - {row["quantity"]} left'
    return f'{row["name"]} - {row["quantity"]} in stock, ${float(row["price"]):.2f} each'


def _title(mode):
    return "Shopping List" if mode == "shopping" else "Inventory"


BLACK = RGBColor(0, 0, 0)

def render_docx(rows, mode="shopping"):
    doc = Document()
    for style_name in ("Normal", "Heading 1", "Heading 2"):   
        doc.styles[style_name].font.color.rgb = BLACK
    doc.add_heading(_title(mode), level=1)
    doc.add_paragraph(date.today().isoformat())
    if not rows:
        doc.add_paragraph("Nothing to show.")
    for category, group in _group(rows).items():
        doc.add_heading(category, level=2)
        for r in group:
            bullet = "\u2610  " if mode == "shopping" else "\u2022  "   
            doc.add_paragraph(bullet + row_label(r, mode))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


XLSX_COLUMNS = ["Category", "Item", "Quantity", "Price", "Status"]
XLSX_WIDTHS = [18, 34, 11, 10, 16]


def render_xlsx(rows, mode="shopping"):
    wb = Workbook()
    ws = wb.active
    ws.title = _title(mode)

    ws.append(XLSX_COLUMNS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="000000")

    for r in sort_rows(rows):
        ws.append([
            r["category"],
            r["name"],
            int(r["quantity"]),
            None if r.get("extra") else float(r["price"]),
            r["status"],
        ])
        ws.cell(row=ws.max_row, column=4).number_format = "0.00"

    for i, width in enumerate(XLSX_WIDTHS):
        ws.column_dimensions["ABCDE"[i]].width = width
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def render_xml(rows, mode="shopping"):
    root = ET.Element("shopping_list" if mode == "shopping" else "inventory",
                      date=date.today().isoformat(), count=str(len(rows)))
    for category, group in _group(rows).items():
        cat_el = ET.SubElement(root, "category", name=category)
        for r in group:
            item = ET.SubElement(cat_el, "item")
            ET.SubElement(item, "name").text = r["name"]
            ET.SubElement(item, "quantity").text = str(r["quantity"])
            if r.get("extra"):
                ET.SubElement(item, "added_manually").text = "true"
            else:
                ET.SubElement(item, "price").text = f'{float(r["price"]):.2f}'
                ET.SubElement(item, "low_stock_limit").text = str(r.get("low_stock") or 0)
                ET.SubElement(item, "status").text = r["status"]
                ET.SubElement(item, "added_manually").text = "false"
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=False).join(
        ['<?xml version="1.0" encoding="UTF-8"?>\n', "\n"])


def save_bytes(path, data):
    with open(path, "wb") as f:
        f.write(data)
    return path


def save(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path