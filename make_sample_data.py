"""Create two synthetic QC spreadsheets in data/.

All values are invented. The two files use different layouts on purpose,
so the reader has to find the header and the columns by name:

- daily_qc_example.xlsx: title block, header on row 4, header repeated at the
  start of April, one hidden row, one empty row, a decimal comma.
- monthly_qc_example.xlsx: other column names, units in brackets, Portuguese
  'Data' as the date header, dates typed as text.

A few results are pushed out of tolerance so the report has something to show.
"""
import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

OUT = Path(__file__).with_name("data")


def working_days(start, n):
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def daily(rng):
    wb = Workbook()
    ws = wb.active
    ws.title = "Daily QA"
    ws["A1"] = "Linac A - daily QA log (synthetic data)"
    ws["A2"] = "Machine type: IMRT"
    header = ["Date", "Initials", "6X output (%)", "10X output (%)", "6e output (%)",
              "9e output (%)", "Laser (mm)", "ODI (mm)", "Field size 10x10 (mm)",
              "Door interlock", "Beam-on indicator", "AV monitors", "Comments"]
    ws.append([])
    ws.append(header)  # row 4

    days = working_days(date(2026, 3, 2), 45)
    for i, d in enumerate(days):
        if d.month == 4 and days[i - 1].month == 3:
            ws.append(header)          # header repeated after a "page break"
        row = [
            d, "WG",
            round(0.055 * i + rng.gauss(0, 0.3), 1),  # slow upward drift of 6X output
            round(rng.gauss(0, 0.6), 1),
            round(rng.gauss(0, 0.7), 1),
            round(rng.gauss(0, 0.7), 1),
            round(rng.gauss(0, 0.4), 1),
            round(rng.gauss(0, 0.5), 1),
            round(rng.gauss(0, 0.5), 1),
            "OK", "OK", "OK", None,
        ]
        if i == 7:
            row[8] = "1,2"                          # decimal comma, typed as text
        if i == 11:
            row[3], row[12] = 3.4, "10X high, repeated: +3.3%"
        if i == 19:
            row[6] = 1.8                            # fails IMRT (1.5 mm), passes non-IMRT (2 mm)
        if i == 26:
            row[9], row[12] = "FAIL", "door interlock did not stop beam, service called"
        if i == 30:
            row[4] = "n/a"                          # not a number
        ws.append(row)
        if i == 14:
            ws.append([d, "WG", 9.9, 9.9, 9.9, 9.9, 9.9, 9.9, 9.9, "OK", "OK", "OK", "wrong entry"])
            ws.row_dimensions[ws.max_row].hidden = True
        if i == 22:
            ws.append([])
    for row in ws.iter_rows(min_row=5, max_col=1):
        row[0].number_format = "yyyy-mm-dd"
    wb.save(OUT / "daily_qc_example.xlsx")


def monthly(rng):
    wb = Workbook()
    ws = wb.active
    ws.title = "Monthly QA"
    ws["A1"] = "Linac A - monthly QA (synthetic data)"
    ws.append(["Data", "Output 6 MV [%]", "Output 10 MV [%]", "Output 6 MeV [%]",
               "Backup monitor chamber [%]", "Profile constancy 6 MV [%]",
               "Light/radiation coincidence [mm]", "Jaw symmetric 10x10 [mm]",
               "Gantry angle [deg]", "Collimator angle [deg]", "Crosshair walkout [mm]",
               "Couch position [mm]", "Localizing lasers [mm]", "Laser guard interlock"])
    for month in range(1, 13):
        row = [
            f"05/{month:02d}/2026",
            round(rng.gauss(0, 0.5), 1), round(rng.gauss(0, 0.5), 1),
            round(rng.gauss(0, 0.6), 1), round(rng.gauss(0, 0.5), 1),
            round(rng.gauss(0, 0.25), 1), round(rng.gauss(0, 0.5), 1),
            round(rng.gauss(0, 0.5), 1), round(rng.gauss(0, 0.2), 1),
            round(rng.gauss(0, 0.2), 1), round(rng.gauss(0, 0.25), 1),
            round(rng.gauss(0, 0.5), 1), round(rng.gauss(0, 0.3), 1), "Pass",
        ]
        if month == 5:
            row[5] = 0.9                 # close to the 1% tolerance
        if month == 7:
            row[8] = 1.3                 # gantry angle out of tolerance
        if month == 9:
            row[12] = "1.4 mm"           # fails IMRT (1 mm), passes non-IMRT (2 mm)
        if month == 11:
            row[13] = "Fail"
        ws.append(row)
    wb.save(OUT / "monthly_qc_example.xlsx")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    rng = random.Random(142)   # fixed seed: same files every run
    daily(rng)
    monthly(rng)
    print(f"written to {OUT}/")
