"""
gui/run_analysis.py — repeat a saved GUI analysis exactly, without the GUI.

Usage (LOCAL, from the pipeline folder):
    .envs/clinical_gui/bin/python gui/run_analysis.py <results folder>/spec.json [--out <folder>]
Input:  spec.json and the analysis_dataset.csv saved next to it.
Output: the result tables again, in <results folder>/rerun/ (or --out); with --check, also compares
        them with the saved tables and says whether they are identical.
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats_engine as se  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true", help="compare with the tables saved next to spec.json")
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    data = pd.read_csv(args.spec.parent / "analysis_dataset.csv", dtype={"subject": str})
    out = args.out or args.spec.parent / "rerun"
    out.mkdir(parents=True, exist_ok=True)
    same = True
    for name, table in se.run_spec(data, spec).items():
        table.to_csv(out / f"{name}.csv", index=False)
        line = f"{name}.csv: {len(table)} rows"
        if args.check:
            saved = pd.read_csv(args.spec.parent / f"{name}.csv")
            again = pd.read_csv(out / f"{name}.csv")
            identical = saved.equals(again)
            same &= identical
            line += " — identical to the saved table" if identical else " — DIFFERENT from the saved table"
        print(line)
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
