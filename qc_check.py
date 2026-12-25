"""Check a linac QC spreadsheet against AAPM TG-142 tolerances.

Usage:
    python qc_check.py data/daily_qc_example.xlsx --frequency daily --machine imrt
    python qc_check.py data/monthly_qc_example.xlsx --frequency monthly --out results/monthly
"""
import argparse
from pathlib import Path

from checks import check_sheet, check_structure
from reader import read_workbook
from report import plot_output_trend, write_findings, write_marked_workbook, write_summary
from tg142 import DEFAULT_WARN_FRACTION, MACHINE_TYPES, load_tests


def run(path, frequency, machine, out_dir, warn_fraction=DEFAULT_WARN_FRACTION):
    path, out_dir = Path(path), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tests = load_tests(frequency)

    sheets, notes = read_workbook(path, tests)
    issues = [("INFO", n) for n in notes]
    if not sheets:
        issues.append(("ERROR", "no QC sheet found in the file"))

    results = []
    for sheet in sheets:
        issues += check_structure(sheet, tests, frequency)
        sheet_results, sheet_issues = check_sheet(sheet, machine, warn_fraction)
        results += sheet_results
        issues += sheet_issues

    stem = path.stem
    write_marked_workbook(path, out_dir / f"{stem}_checked.xlsx", results)
    write_findings(out_dir / f"{stem}_findings.csv", results)
    write_summary(out_dir / f"{stem}_summary.txt", path.name, frequency, machine,
                  sheets, results, issues)
    plot_output_trend(out_dir / f"{stem}_output_trend.png", results)
    return results, issues


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("file", help="QC spreadsheet (.xlsx)")
    p.add_argument("--frequency", choices=("daily", "monthly"), required=True)
    p.add_argument("--machine", choices=MACHINE_TYPES, default="non_imrt",
                   help="TG-142 machine class; changes some mechanical tolerances")
    p.add_argument("--warn", type=float, default=DEFAULT_WARN_FRACTION,
                   help="flag values above this fraction of the tolerance (default 0.8)")
    p.add_argument("--out", default="results", help="output folder")
    args = p.parse_args()

    results, issues = run(args.file, args.frequency, args.machine, args.out, args.warn)
    fails = sum(r.status == "FAIL" for r in results)
    errors = sum(level == "ERROR" for level, _ in issues)
    print(f"{len(results)} values checked, {fails} out of tolerance, {errors} structure/data errors")
    print(f"outputs in {args.out}/")


if __name__ == "__main__":
    main()
