"""Read a QC spreadsheet whose layout is not fixed.

Different clinics (and different physicists in the same clinic) keep QC logs
with a title block on top, columns in another order or with other names, the
header repeated after a page break, hidden rows, and so on. Instead of
expecting one exact template, the reader looks for the header row and maps
each column to a TG-142 test by its name.
"""
import re
from dataclasses import dataclass, field
from datetime import date, datetime

from openpyxl import load_workbook

from tg142 import match_test, normalize

DATE_HEADER = re.compile(r"^(date|data|day)\b")
MAX_HEADER_SCAN = 30   # the header is expected in the first rows of a sheet
MIN_TEST_COLUMNS = 2   # a header row must name at least this many tests

PASS_WORDS = {"ok", "pass", "passed", "yes", "y", "functional", "sim"}
FAIL_WORDS = {"fail", "failed", "no", "n", "not ok", "nok", "nao", "not functional"}
NUMBER = re.compile(r"^([+-]?\d+(?:[.,]\d+)?)\s*(%|mm|deg|°)?$")


@dataclass
class Column:
    index: int          # 1-based, as in openpyxl
    header: str
    test: object        # QCTest, or None for columns that are not QC tests


@dataclass
class QCSheet:
    name: str
    header_row: int
    date_column: int
    columns: list
    rows: list = field(default_factory=list)   # (row number, {column index: raw value})
    notes: list = field(default_factory=list)  # things the reader skipped or could not use


def find_header(ws, tests):
    """Return (row, date column) of the most likely header row, or None.

    A header row has a date column and names at least MIN_TEST_COLUMNS tests.
    If several rows qualify, the one that names the most tests wins.
    """
    best = None
    for r in range(1, min(ws.max_row, MAX_HEADER_SCAN) + 1):
        if ws.row_dimensions[r].hidden:
            continue
        cells = [(c.column, c.value) for c in ws[r] if c.value is not None]
        date_cols = [col for col, v in cells if DATE_HEADER.search(normalize(v))]
        n_tests = sum(1 for _, v in cells if match_test(v, tests))
        if date_cols and n_tests >= MIN_TEST_COLUMNS:
            if best is None or n_tests > best[2]:
                best = (r, date_cols[0], n_tests)
    return (best[0], best[1]) if best else None


def read_sheet(ws, tests):
    """Read one worksheet. Returns a QCSheet, or None if no header is found."""
    header = find_header(ws, tests)
    if header is None:
        return None
    header_row, date_col = header

    columns = []
    for cell in ws[header_row]:
        if cell.value is None or cell.column == date_col:
            continue
        columns.append(Column(cell.column, str(cell.value).strip(), match_test(cell.value, tests)))
    sheet = QCSheet(ws.title, header_row, date_col, columns)

    hidden = 0
    for r in range(header_row + 1, ws.max_row + 1):
        values = {c.column: c.value for c in ws[r] if c.value not in (None, "")}
        if not values:
            continue                      # empty line
        if ws.row_dimensions[r].hidden:
            hidden += 1                   # hidden rows are usually old or wrong entries
            continue
        first = values.get(date_col)
        if first is not None and DATE_HEADER.search(normalize(first)):
            sheet.notes.append(f"row {r}: repeated header skipped")
            continue
        sheet.rows.append((r, values))
    if hidden:
        sheet.notes.append(f"{hidden} hidden row(s) skipped")
    return sheet


def read_workbook(path, tests):
    """Read every visible sheet that has a QC header. Returns (sheets, notes)."""
    wb = load_workbook(path, data_only=True)  # formulas come in as their last saved value
    sheets, notes = [], []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            notes.append(f"sheet '{ws.title}' is hidden and was not read")
            continue
        sheet = read_sheet(ws, tests)
        if sheet is None:
            notes.append(f"sheet '{ws.title}': no QC header found, not read")
        else:
            sheets.append(sheet)
    return sheets, notes


# --- cell values -----------------------------------------------------------

def parse_numeric(raw):
    """'1,2', '+0.8 %', '1.5mm' or 1.5 -> float. Anything else raises ValueError."""
    if isinstance(raw, bool):
        raise ValueError(raw)
    if isinstance(raw, (int, float)):
        return float(raw)
    m = NUMBER.match(str(raw).strip())
    if not m:
        raise ValueError(raw)
    return float(m.group(1).replace(",", "."))


def parse_functional(raw):
    """'OK', 'Pass', 'Fail', ... -> True / False. Anything else raises ValueError."""
    word = normalize(raw)
    if word in PASS_WORDS:
        return True
    if word in FAIL_WORDS:
        return False
    raise ValueError(raw)


def parse_date(raw):
    """datetime, date, 'YYYY-MM-DD' or 'DD/MM/YYYY' -> date. Else ValueError."""
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError(raw)
