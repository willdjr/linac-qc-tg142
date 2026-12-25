import sys
from datetime import date
from pathlib import Path

import pytest
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import qc_check  # noqa: E402
from checks import check_sheet, check_structure  # noqa: E402
from reader import parse_date, parse_functional, parse_numeric, read_workbook  # noqa: E402
from tg142 import evaluate, load_tests, match_test  # noqa: E402

DAILY = load_tests("daily")
MONTHLY = load_tests("monthly")


def by_id(tests, test_id):
    return next(t for t in tests if t.test_id == test_id)


# --- tolerances --------------------------------------------------------------

def test_tg142_values():
    assert by_id(DAILY, "photon_output").tolerance["non_imrt"] == 3
    assert by_id(MONTHLY, "photon_output").tolerance["non_imrt"] == 2
    assert by_id(DAILY, "laser").tolerance == {"non_imrt": 2, "imrt": 1.5, "srs": 1}
    assert by_id(MONTHLY, "localizing_lasers").tolerance == {"non_imrt": 2, "imrt": 1, "srs": 1}


@pytest.mark.parametrize("value, status", [
    (0.0, "OK"), (2.4, "OK"), (2.5, "WARNING"), (3.0, "WARNING"), (3.01, "FAIL"), (-3.4, "FAIL"),
])
def test_output_limits(value, status):
    assert evaluate(value, by_id(DAILY, "photon_output"), "non_imrt")[0] == status


def test_machine_type_changes_laser_result():
    laser = by_id(DAILY, "laser")
    assert evaluate(1.8, laser, "non_imrt")[0] == "WARNING"
    assert evaluate(1.8, laser, "imrt")[0] == "FAIL"


def test_functional():
    door = by_id(DAILY, "door_interlock")
    assert evaluate(True, door, "non_imrt")[0] == "OK"
    assert evaluate(False, door, "non_imrt")[0] == "FAIL"


# --- column names --------------------------------------------------------------

@pytest.mark.parametrize("header, test_id", [
    ("6X output (%)", "photon_output"),
    ("Output 10 MV [%]", "photon_output"),
    ("9e output", "electron_output"),
    ("Output 6 MeV [%]", "electron_output"),
    ("Field size 10x10 (mm)", "collimator_size"),
    ("Initials", None),
])
def test_daily_headers(header, test_id):
    t = match_test(header, DAILY)
    assert (t.test_id if t else None) == test_id


def test_laser_guard_is_not_a_laser_position():
    assert match_test("Laser guard interlock", MONTHLY).test_id == "laser_guard"
    assert match_test("Localizing lasers [mm]", MONTHLY).test_id == "localizing_lasers"


# --- cell values ---------------------------------------------------------------

def test_parse_values():
    assert parse_numeric("1,2") == 1.2
    assert parse_numeric("+0.8 %") == 0.8
    assert parse_numeric("1.4 mm") == 1.4
    assert parse_functional("Pass") is True
    assert parse_functional("FAIL") is False
    assert parse_date("05/03/2026") == date(2026, 3, 5)
    for bad in ("n/a", "1.2.3", "about 1"):
        with pytest.raises(ValueError):
            parse_numeric(bad)
    with pytest.raises(ValueError):
        parse_functional("maybe")


# --- reading a sheet -----------------------------------------------------------

def make_sheet(tmp_path, rows, hidden=()):
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    for r in hidden:
        ws.row_dimensions[r].hidden = True
    path = tmp_path / "qc.xlsx"
    wb.save(path)
    return path


def test_header_found_below_title_and_extra_rows_skipped(tmp_path):
    header = ["Date", "6X output (%)", "Laser (mm)", "Notes"]
    path = make_sheet(tmp_path, [
        ["Some title"],
        [],
        header,                                   # row 3
        [date(2026, 1, 5), 0.5, 0.2, ""],
        [date(2026, 1, 6), 9.9, 9.9, "typo"],     # row 5, hidden
        [],
        header,                                   # repeated header
        [date(2026, 1, 7), -0.4, 0.1, ""],
    ], hidden=[5])
    sheets, _ = read_workbook(path, DAILY)
    sheet = sheets[0]
    assert sheet.header_row == 3
    assert [r for r, _ in sheet.rows] == [4, 8]


def test_missing_required_column_is_an_error(tmp_path):
    path = make_sheet(tmp_path, [
        ["Date", "6X output (%)", "ODI (mm)"],
        [date(2026, 1, 5), 0.5, 0.2],
    ])
    sheet = read_workbook(path, DAILY)[0][0]
    issues = check_structure(sheet, DAILY, "daily")
    assert ("ERROR", "required test missing: laser") in issues


def test_bad_values_and_dates_are_reported(tmp_path):
    path = make_sheet(tmp_path, [
        ["Date", "6X output (%)", "Laser (mm)"],
        ["not a date", "n/a", 0.1],
    ])
    sheet = read_workbook(path, DAILY)[0][0]
    results, issues = check_sheet(sheet, "non_imrt")
    assert any(level == "ERROR" and "date not readable" in m for level, m in issues)
    assert [r.status for r in results] == ["INVALID", "OK"]


# --- example files, end to end --------------------------------------------------

def test_example_daily_file(tmp_path):
    results, issues = qc_check.run(ROOT / "data" / "daily_qc_example.xlsx", "daily", "imrt", tmp_path)
    fails = {(r.cell, r.test_id) for r in results if r.status == "FAIL"}
    assert fails == {("D16", "photon_output"), ("G25", "laser"), ("J34", "door_interlock")}
    assert [r.cell for r in results if r.status == "INVALID"] == ["E38"]
    assert not [m for level, m in issues if level == "ERROR"]
    for suffix in ("_checked.xlsx", "_findings.csv", "_summary.txt", "_output_trend.png"):
        assert (tmp_path / f"daily_qc_example{suffix}").exists()


def test_example_monthly_file_non_imrt(tmp_path):
    results, _ = qc_check.run(ROOT / "data" / "monthly_qc_example.xlsx", "monthly", "non_imrt", tmp_path)
    fails = {r.test_id for r in results if r.status == "FAIL"}
    # the 1.4 mm laser fails for IMRT (1 mm) but not for a non-IMRT machine (2 mm)
    assert fails == {"gantry_angle", "laser_guard"}
