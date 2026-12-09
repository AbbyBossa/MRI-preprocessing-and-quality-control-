"""
gui/qc_decisions.py — the include/exclude decision for each subject, made in the wizard's review step.

Stored per project in <output_root>/qc/qc_decisions.tsv (tab-separated, readable in Excel):
    subject   decision (include/exclude)   reviewer   date   note
Changing a decision rewrites that subject's row (the file always holds the latest decision); the
pipeline's data and results are never changed. The statistics step leaves out 'exclude' subjects.
"""

import csv
from datetime import datetime
from pathlib import Path

COLUMNS = ["subject", "decision", "reviewer", "date", "note"]


def read(path: Path) -> dict[str, dict]:
    """subject -> {decision, reviewer, date, note}; empty if nothing decided yet."""
    if not path.is_file():
        return {}
    with path.open(newline="") as handle:
        return {row["subject"]: row for row in csv.DictReader(handle, delimiter="\t")}


def save(path: Path, subject: str, decision: str, reviewer: str = "", note: str = "") -> None:
    if decision not in ("include", "exclude"):
        raise ValueError("decision must be 'include' or 'exclude'")
    rows = read(path)
    rows[subject] = {"subject": subject, "decision": decision, "reviewer": reviewer.strip(),
                     "date": datetime.now().strftime("%Y-%m-%d %H:%M"), "note": note.strip()}
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with temp.open("w", newline="") as handle:          # write fully, then replace: never half a file
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows[s] for s in sorted(rows, key=lambda s: (len(s), s)))
    temp.replace(path)
