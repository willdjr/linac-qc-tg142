"""Write the outputs: a marked copy of the spreadsheet, a findings table,
a text summary and a trend plot of the output constancy tests."""
import csv
from collections import Counter, defaultdict

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import PatternFill

FILLS = {
    "FAIL": PatternFill("solid", fgColor="F4B6B6"),     # red
    "WARNING": PatternFill("solid", fgColor="FBE7A1"),  # yellow
    "INVALID": PatternFill("solid", fgColor="D9D9D9"),  # grey
}


def tolerance_text(r):
    return "must work" if r.tolerance is None else f"±{r.tolerance:g} {r.unit}"


def write_marked_workbook(src, dst, results):
    """Copy of the input with every cell that is not OK colored and commented."""
    wb = load_workbook(src)
    for r in results:
        if r.status == "OK":
            continue
        cell = wb[r.sheet].cell(row=r.row, column=r.column)
        cell.fill = FILLS[r.status]
        note = f"{r.status}: {r.test}, TG-142 tolerance {tolerance_text(r)}"
        if r.note:
            note += f" ({r.note})"
        cell.comment = Comment(note, "linac-qc-tg142")
    wb.save(dst)


def write_findings(path, results):
    """One line per result that is not OK, worst first."""
    order = {"FAIL": 0, "INVALID": 1, "WARNING": 2}
    rows = sorted((r for r in results if r.status != "OK"),
                  key=lambda r: (order[r.status], r.test_id, r.row))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["status", "date", "sheet", "cell", "test", "column", "value", "tolerance", "note"])
        for r in rows:
            w.writerow([r.status, r.date or "", r.sheet, r.cell, r.test, r.header,
                        r.value, tolerance_text(r), r.note])
    return len(rows)


def write_summary(path, source, frequency, machine, sheets, results, issues):
    """Plain-text summary: what was read, what was wrong, per test counts."""
    lines = [f"QC check of {source}",
             f"frequency: {frequency}   machine type: {machine}", ""]
    for s in sheets:
        lines.append(f"sheet '{s.name}': header on row {s.header_row}, {len(s.rows)} data rows")
        lines += [f"  - {n}" for n in s.notes]
    lines.append("")

    errors = [m for level, m in issues if level == "ERROR"]
    infos = [m for level, m in issues if level == "INFO"]
    lines.append(f"Structure and data problems: {len(errors)}")
    lines += [f"  ! {m}" for m in errors]
    lines.append("")

    totals = Counter(r.status for r in results)
    lines.append("Results: " + ", ".join(f"{k} {totals.get(k, 0)}"
                                         for k in ("OK", "WARNING", "FAIL", "INVALID")))
    lines.append("")
    by_test = defaultdict(Counter)
    for r in results:
        by_test[r.test][r.status] += 1
    lines.append(f"{'test':45} {'OK':>4} {'WARN':>5} {'FAIL':>5} {'INV':>4}")
    for test, c in by_test.items():
        lines.append(f"{test:45} {c['OK']:4} {c['WARNING']:5} {c['FAIL']:5} {c['INVALID']:4}")
    lines.append("")

    fails = [r for r in results if r.status == "FAIL"]
    if fails:
        lines.append("Out of tolerance:")
        for r in fails:
            value = "not functional" if r.value is False else f"{r.value:+g} {r.unit}"
            lines.append(f"  {r.date}  {r.header:30} {value:>14}  (tolerance {tolerance_text(r)}, cell {r.cell})")
        lines.append("")
    if infos:
        lines.append("Notes:")
        lines += [f"  - {m}" for m in infos]

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def plot_output_trend(path, results):
    """Output constancy over time, one line per energy, with the tolerance band.

    Returns False if there is nothing to plot.
    """
    series = defaultdict(list)
    tolerance = None
    for r in results:
        if r.test_id in ("photon_output", "electron_output") and r.status != "INVALID" and r.date:
            series[r.header].append((r.date, r.value))
            tolerance = r.tolerance
    if not series:
        return False

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.5))
    for header, points in series.items():
        points.sort()
        ax.plot([d for d, _ in points], [v for _, v in points], marker="o", ms=3, lw=1, label=header)
    ax.axhline(tolerance, color="red", ls="--", lw=1, label=f"TG-142 tolerance ±{tolerance:g}%")
    ax.axhline(-tolerance, color="red", ls="--", lw=1)
    ax.axhline(0, color="grey", lw=0.5)
    ax.set_ylabel("deviation from baseline (%)")
    ax.set_title("Output constancy")
    ax.legend(fontsize=8, ncol=2)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True
