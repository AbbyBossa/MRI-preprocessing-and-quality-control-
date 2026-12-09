"""
Delete one subject's fMRIPrep work folder, with safeguards.

Replaces the manual `rm -rf <work>` step from the original protocol (SOP v1.0). Called by the
`clean_work` rule (workflow/rules/preproc.smk); only runs when you ask for the
`clean_work_all` target.

Inputs (from the snakemake object):
    params.work_dir   the folder to delete: <work_root>/sub-<ID>
    params.work_root  the configured work_root
    params.report     that subject's fMRIPrep HTML report (must exist)
    params.bids_dir   the BIDS root (used to refuse anything that could be raw data)
    wildcards.subject subject label without "sub-"

Outputs:
    output.marker     empty file recording that cleanup happened
    log[0]            what was checked, what was deleted, and space freed

The folder is deleted only if ALL of these hold; otherwise the job fails and
nothing is deleted:
    1. The subject's HTML report exists (fMRIPrep finished).
    2. The folder is not a symbolic link.
    3. Its real location is directly inside work_root and is named exactly sub-<ID>.
    4. It is not a raw subject folder of the BIDS dataset.
"""

import os
import shutil
from pathlib import Path


def folder_size_bytes(folder: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(folder):
        for name in files:
            try:
                total += (Path(root) / name).lstat().st_size
            except OSError:
                pass  # file vanished or unreadable; size is informational only
    return total


def check_safe_to_delete(work_dir: Path, work_root: Path, report: Path, bids_dir: Path, subject: str) -> list[str]:
    """Return reasons NOT to delete (empty list means safe)."""
    reasons = []
    if not report.is_file():
        reasons.append(f"fMRIPrep report not found: {report}. The subject may not have finished; keeping its work files.")
    if work_dir.is_symlink():
        reasons.append(f"{work_dir} is a symbolic link; refusing to follow it.")
    real_dir = work_dir.resolve()
    real_root = work_root.resolve()
    real_bids = bids_dir.resolve()
    if real_dir.parent != real_root or real_dir.name != f"sub-{subject}":
        reasons.append(f"{real_dir} is not exactly <work_root>/sub-{subject} (work_root = {real_root}).")
    if real_root == real_bids:
        reasons.append(f"work_root is the BIDS dataset folder itself ({real_bids}); its sub-* folders are raw data.")
    if real_dir == real_bids / f"sub-{subject}":
        reasons.append(f"{real_dir} is the raw BIDS folder for sub-{subject}; refusing to delete raw data.")
    return reasons


def main() -> None:
    subject = snakemake.wildcards.subject
    work_dir = Path(snakemake.params.work_dir)
    marker = Path(snakemake.output.marker)
    log_path = Path(snakemake.log[0])
    log_path.parent.mkdir(parents=True, exist_ok=True)

    with log_path.open("w") as log:
        if not work_dir.exists() and not work_dir.is_symlink():
            log.write(f"Nothing to delete: {work_dir} does not exist.\n")
        else:
            reasons = check_safe_to_delete(
                work_dir,
                Path(snakemake.params.work_root),
                Path(snakemake.params.report),
                Path(snakemake.params.bids_dir),
                subject,
            )
            if reasons:
                message = "Work folder NOT deleted:\n  - " + "\n  - ".join(reasons)
                log.write(message + "\n")
                raise SystemExit(message)

            size_gb = folder_size_bytes(work_dir) / 1e9
            log.write(f"Deleting {work_dir} ({size_gb:.2f} GB)\n")
            shutil.rmtree(work_dir)
            log.write(f"Deleted. Freed about {size_gb:.2f} GB.\n")

    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()


main()
