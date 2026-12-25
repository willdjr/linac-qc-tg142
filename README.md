# linac-qc-tg142

A small Python tool that checks daily and monthly linear accelerator (linac)
quality-control spreadsheets against the tolerances of the AAPM TG-142 report,
and points out every result that is out of tolerance.

All data in this repository is synthetic.

## Why

Linac QC results are often kept in spreadsheets, and each clinic (sometimes
each physicist) lays them out differently: a title block on top, columns in
another order or with other names, the header repeated after a page break,
hidden rows with old entries. The goal here was to read those files without
forcing one fixed template, compare each value with its TG-142 tolerance and
produce something a physicist can review quickly.

## What it does

1. **Finds the header row** in each visible sheet (the row with a date column
   and the most recognizable test names) and maps each column to a TG-142 test
   by matching its name, e.g. `6X output (%)` and `Output 6 MV [%]` both map to
   photon output constancy.
2. **Checks the structure**: required tests missing, columns that are not QC
   tests, dates that cannot be read, repeated dates.
3. **Parses values** written in different ways (`1.2`, `1,2`, `+1.2 %`,
   `1.2 mm`; `OK`/`Pass`/`Fail` for functional tests) and flags anything it
   cannot read instead of guessing.
4. **Compares each value with its tolerance** for the selected machine class
   (non-IMRT, IMRT or SRS/SBRT), and classifies it as `OK`, `WARNING`
   (above 80% of the tolerance, configurable), `FAIL` or `INVALID`.
5. **Writes four outputs** to the output folder:
   - `<file>_checked.xlsx`: a copy of the input with failing cells in red,
     warnings in yellow and unreadable values in grey, each with a comment
     giving the test and its tolerance;
   - `<file>_findings.csv`: one line per result that is not OK, worst first;
   - `<file>_summary.txt`: what was read, structure problems, counts per test
     and the list of out-of-tolerance results;
   - `<file>_output_trend.png`: output constancy over time with the tolerance band.

## Tests covered

Values are entered as deviations: output tests as % difference from baseline,
mechanical tests as the difference from the nominal value in mm or degrees.

| Frequency | Test | Non-IMRT | IMRT | SRS/SBRT |
|---|---|---|---|---|
| Daily | Photon output constancy | 3% | 3% | 3% |
| Daily | Electron output constancy* | 3% | 3% | 3% |
| Daily | Laser localization | 2 mm | 1.5 mm | 1 mm |
| Daily | Optical distance indicator at isocenter | 2 mm | 2 mm | 2 mm |
| Daily | Collimator size indicator | 2 mm | 2 mm | 1 mm |
| Daily | Door interlock, beam-on indicator, audiovisual monitors | functional | functional | functional |
| Monthly | Photon / electron output constancy | 2% | 2% | 2% |
| Monthly | Backup monitor chamber constancy | 2% | 2% | 2% |
| Monthly | Photon beam profile constancy | 1% | 1% | 1% |
| Monthly | Light/radiation field coincidence (symmetric) | 2 mm | 2 mm | 2 mm |
| Monthly | Jaw position indicators (symmetric) | 2 mm | 2 mm | 2 mm |
| Monthly | Gantry / collimator angle indicators | 1° | 1° | 1° |
| Monthly | Cross-hair centering (walkout) | 1 mm | 1 mm | 1 mm |
| Monthly | Couch position indicators | 2 mm | 2 mm | 1 mm |
| Monthly | Localizing lasers | 2 mm | 1 mm | 1 mm |
| Monthly | Laser guard interlock | functional | functional | functional |

\* TG-142 lists electron output constancy as weekly (daily only for machines
with unique electron monitoring); it is accepted in the daily sheet here.

The tolerances are in [`tolerances.csv`](tolerances.csv), together with the
regular expression used to recognize each column name, so they can be
reviewed or adapted to a local QA program without changing the code.

## Usage

```bash
pip install -r requirements.txt
python make_sample_data.py          # recreates the two example files in data/
python qc_check.py data/daily_qc_example.xlsx --frequency daily --machine imrt --out results/daily
python qc_check.py data/monthly_qc_example.xlsx --frequency monthly --out results/monthly
pytest
```

Options: `--machine non_imrt|imrt|srs` (default `non_imrt`), `--warn 0.8`
(fraction of the tolerance above which a value is flagged), `--out` (folder).

## Example

The daily example file has a title block, the header on row 4, the header
repeated in April, a hidden row with a wrong entry, a decimal comma and a few
planted problems. Checked as an IMRT machine:

```
sheet 'Daily QA': header on row 4, 45 data rows
  - row 28: repeated header skipped
  - 1 hidden row(s) skipped

Results: OK 445, WARNING 1, FAIL 3, INVALID 1

Out of tolerance:
  2026-03-17  10X output (%)                         +3.4 %  (tolerance ±3 %, cell D16)
  2026-03-27  Laser (mm)                            +1.8 mm  (tolerance ±1.5 mm, cell G25)
  2026-04-07  Door interlock                 not functional  (tolerance must work, cell J34)
```

The 1.8 mm laser result fails for an IMRT machine (1.5 mm) but would pass for
a non-IMRT machine (2 mm). The 6X output drifts slowly upward over two months;
no single day fails, but the last value crosses 80% of the tolerance and the
trend is clear in the plot:

![Output constancy trend](docs/output_trend_example.png)

## Code layout

| File | What it does |
|---|---|
| `tolerances.csv` | TG-142 tests, tolerances per machine class, column-name patterns |
| `tg142.py` | loads the tolerance table, matches a column name to a test, compares a value with its tolerance |
| `reader.py` | finds the header row, reads the data rows, parses numbers, pass/fail words and dates |
| `checks.py` | structure checks and the per-value check |
| `report.py` | marked spreadsheet, findings CSV, summary, trend plot |
| `qc_check.py` | command line entry point |
| `make_sample_data.py` | creates the synthetic example spreadsheets |
| `tests/` | pytest tests |

## Limitations

- Only daily and monthly tests, and only part of them; annual tests, imaging,
  MLC and respiratory gating tests from TG-142 are not included.
- The tool checks results that were already measured. It does not perform or
  analyze the measurements themselves (how to do them is described in TG-198).
- Light/radiation coincidence is checked as 2 mm only; TG-142 says
  "2 mm or 1% on a side". Couch position is checked in mm only, not rotation.
- The `WARNING` level at 80% of the tolerance is not from TG-142. The report
  leaves inspection thresholds to each clinic, based on its own QA history.
- Trend analysis is visual only (the plot); there is no statistical process
  control.
- Dates written as text are read as `YYYY-MM-DD` or `DD/MM/YYYY`.
- Not validated with real clinical data. Not a medical device and not meant
  for clinical decisions.

## References

1. Klein EE, Hanley J, Bayouth J, et al. Task Group 142 report: Quality
   assurance of medical accelerators. *Med Phys.* 2009;36(9):4197-4212.
   doi:10.1118/1.3190392
2. Hanley J, Dresser S, Simon W, et al. AAPM Task Group 198 Report: An
   implementation guide for TG 142 quality assurance of medical accelerators.
   *Med Phys.* 2021;48(10):e830-e885.

## License

MIT
