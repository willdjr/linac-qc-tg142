"""TG-142 tolerances and the comparison of one measured value against them.

The tolerances themselves live in tolerances.csv, so they can be reviewed
(or changed to match a local QA program) without touching the code.

Reference: Klein EE et al. Task Group 142 report: Quality assurance of
medical accelerators. Med Phys. 2009;36(9):4197-4212.
"""
import csv
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

TOLERANCE_FILE = Path(__file__).with_name("tolerances.csv")
MACHINE_TYPES = ("non_imrt", "imrt", "srs")

# Fraction of the tolerance above which a result is flagged for a closer look.
# This is NOT a TG-142 number: the report leaves "inspection" thresholds to each
# clinic, to be set from its own QA history. 80% is only a starting point.
DEFAULT_WARN_FRACTION = 0.8


@dataclass
class QCTest:
    test_id: str
    frequency: str      # "daily" or "monthly"
    category: str       # dosimetry, mechanical or safety
    description: str
    unit: str           # %, mm or deg ("" for functional tests)
    kind: str           # "numeric" or "functional"
    tolerance: dict     # machine type -> tolerance (numeric tests only)
    pattern: re.Pattern # matches the column header in a spreadsheet
    reference: str      # table of TG-142 the tolerance comes from


def normalize(text):
    """Lower case, no accents, single spaces. Used to compare headers and words."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text.lower()).strip()


def load_tests(frequency, path=TOLERANCE_FILE):
    """Read the tests of one frequency from the tolerance table, in file order."""
    tests = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["frequency"] != frequency:
                continue
            tolerance = {m: float(row[m]) for m in MACHINE_TYPES if row[m]}
            tests.append(QCTest(
                test_id=row["test_id"],
                frequency=row["frequency"],
                category=row["category"],
                description=row["description"],
                unit=row["unit"],
                kind=row["kind"],
                tolerance=tolerance,
                pattern=re.compile(row["header_pattern"]),
                reference=row["tg142_ref"],
            ))
    if not tests:
        raise ValueError(f"no tests with frequency '{frequency}' in {path}")
    return tests


def match_test(header, tests):
    """Return the first test whose pattern matches the column header, or None.

    Order matters: 'Laser guard interlock' must be checked before 'laser',
    which is why the more specific rows come first in tolerances.csv.
    """
    if header is None:
        return None
    h = normalize(header)
    for test in tests:
        if test.pattern.search(h):
            return test
    return None


def evaluate(value, test, machine, warn_fraction=DEFAULT_WARN_FRACTION):
    """Compare one parsed value with the test tolerance.

    Numeric values are deviations from baseline (output, %) or from the
    nominal value (mm, degrees), so the sign does not matter.
    Functional values are True (works) or False (does not work).
    Returns (status, tolerance) with status OK, WARNING or FAIL.
    """
    if test.kind == "functional":
        return ("OK" if value else "FAIL"), None

    tolerance = test.tolerance[machine]
    deviation = round(abs(value), 6)  # avoid 3.0000000001 > 3.0
    if deviation > tolerance:
        return "FAIL", tolerance
    if deviation > warn_fraction * tolerance:
        return "WARNING", tolerance
    return "OK", tolerance
