"""Structure checks and TG-142 checks for sheets returned by reader.py."""
from dataclasses import dataclass

from openpyxl.utils import get_column_letter

from reader import parse_date, parse_functional, parse_numeric
from tg142 import DEFAULT_WARN_FRACTION, evaluate

# A sheet without these tests is probably not a QC log of this frequency.
REQUIRED = {
    "daily": {"photon_output", "laser"},
    "monthly": {"photon_output", "localizing_lasers"},
}


@dataclass
class Result:
    sheet: str
    cell: str           # e.g. "D15"
    row: int
    column: int
    date: object        # datetime.date, or None if the date could not be read
    test_id: str
    test: str           # description of the TG-142 test
    header: str         # column header as written in the spreadsheet
    value: object       # parsed value (float or bool), or the raw text if invalid
    tolerance: object   # float, or None for functional tests
    unit: str
    status: str         # OK, WARNING, FAIL or INVALID
    note: str = ""


def check_structure(sheet, tests, frequency):
    """Compare the columns found with what a QC log of this frequency should have.

    Returns a list of (level, message) where level is ERROR or INFO.
    ERROR means the file should be fixed before its results are trusted.
    """
    issues = []
    found = {c.test.test_id for c in sheet.columns if c.test}
    for test_id in sorted(REQUIRED[frequency] - found):
        issues.append(("ERROR", f"required test missing: {test_id}"))
    for test in tests:
        if test.test_id not in found and test.test_id not in REQUIRED[frequency]:
            issues.append(("INFO", f"test not in sheet: {test.description}"))
    for c in sheet.columns:
        if c.test is None:
            issues.append(("INFO", f"column '{c.header}' is not a TG-142 test, ignored"))
    return issues


def check_sheet(sheet, machine, warn_fraction=DEFAULT_WARN_FRACTION):
    """Check every value of every QC column. Returns (results, issues)."""
    results, issues = [], []
    seen_dates = {}
    for row, values in sheet.rows:
        try:
            day = parse_date(values.get(sheet.date_column))
        except (ValueError, TypeError):
            day = None
            issues.append(("ERROR", f"row {row}: date not readable: {values.get(sheet.date_column)!r}"))
        if day in seen_dates:
            issues.append(("INFO", f"row {row}: same date as row {seen_dates[day]} ({day})"))
        elif day:
            seen_dates[day] = row

        for col in sheet.columns:
            if col.test is None:
                continue
            raw = values.get(col.index)
            if raw is None:
                continue   # empty cell: test not done that day, not an error by itself
            base = dict(sheet=sheet.name, cell=f"{get_column_letter(col.index)}{row}",
                        row=row, column=col.index, date=day, test_id=col.test.test_id,
                        test=col.test.description, header=col.header, unit=col.test.unit)
            try:
                if col.test.kind == "functional":
                    value = parse_functional(raw)
                else:
                    value = parse_numeric(raw)
            except ValueError:
                tolerance = col.test.tolerance.get(machine)  # None for functional tests
                results.append(Result(**base, value=raw, tolerance=tolerance, status="INVALID",
                                      note="value could not be read"))
                continue
            status, tolerance = evaluate(value, col.test, machine, warn_fraction)
            results.append(Result(**base, value=value, tolerance=tolerance, status=status))
    return results, issues
