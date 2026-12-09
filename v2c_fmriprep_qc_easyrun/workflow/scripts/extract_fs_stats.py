"""
workflow/scripts/extract_fs_stats.py — FreeSurfer brain measures into tables (one row per subject).

Called by rule brain_stats (workflow/rules/brain_stats.smk); also runs on its own:
    python extract_fs_stats.py --subjects-dir <freesurfer folder> --out-dir <folder> \
        --subjects sub-13 sub-25 [--parcellations aparc]

Input:  <subjects_dir>/sub-<ID>/stats/aseg.stats and ?h.<parcellation>.stats (FreeSurfer output
        made by fMRIPrep). Read-only.
Output (in --out-dir):
  aseg_volumes.csv                   subcortical volumes + global measures incl. ICV
                                     (EstimatedTotalIntraCranialVol); same table as the lab's
                                     protocol: asegstats2table --meas volume --delimiter comma
  {lh,rh}_<parc>_<measure>.csv       one per hemisphere and measure (area, volume, thickness,
                                     thicknessstd, meancurv, gauscurv, foldind, curvind); same as
                                     aparcstats2table --hemi <h> --meas <measure> --parc <parc>
  brain_stats_wide.csv               all of the above on one row per subject (column subject_id);
                                     what the clinical statistics step reads
  extraction_report.csv              per subject: which stats files were found
How: reads the .stats text files directly (no FreeSurfer needed), following FreeSurfer 7's own
     table rules (fsbindings/legacy.py): which global measures are kept, column names, order, and
     values written exactly as stored. Checked against asegstats2table/aparcstats2table.
Unlike `--skip`, a missing stats file stops the step and names the subject and file.
"""

import csv
import sys
from pathlib import Path

# Global "# Measure" lines asegstats2table puts in the volume table, and their column names
# (FreeSurfer 7, fsbindings/legacy.py). Others (e.g. VentricleChoroidVol) are left out, as there.
ASEG_MEASURES = {
    "lhCortex, lhCortexVol": "lhCortexVol", "rhCortex, rhCortexVol": "rhCortexVol",
    "Cortex, CortexVol": "CortexVol",
    "lhCorticalWhiteMatter, lhCorticalWhiteMatterVol": "lhCorticalWhiteMatterVol",
    "rhCorticalWhiteMatter, rhCorticalWhiteMatterVol": "rhCorticalWhiteMatterVol",
    "CorticalWhiteMatter, CorticalWhiteMatterVol": "CorticalWhiteMatterVol",
    "lhCerebralWhiteMatter, lhCerebralWhiteMatterVol": "lhCerebralWhiteMatterVol",
    "rhCerebralWhiteMatter, rhCerebralWhiteMatterVol": "rhCerebralWhiteMatterVol",
    "CerebralWhiteMatter, CerebralWhiteMatterVol": "CerebralWhiteMatterVol",
    "SubCortGray, SubCortGrayVol": "SubCortGrayVol", "TotalGray, TotalGrayVol": "TotalGrayVol",
    "SuperTentorial, SuperTentorialVol": "SuperTentorialVol",
    "SupraTentorial, SupraTentorialVol": "SupraTentorialVol",
    "SupraTentorialNotVent, SupraTentorialVolNotVent": "SupraTentorialVolNotVent",
    "SupraTentorialNotVentVox, SupraTentorialVolNotVentVox": "SupraTentorialVolNotVentVox",
    "IntraCranialVol, ICV": "IntraCranialVol",
    "EstimatedTotalIntraCranialVol, eTIV": "EstimatedTotalIntraCranialVol",
    "Mask, MaskVol": "MaskVol", "BrainVol-to-eTIV, BrainVol-to-eTIV": "BrainVol-to-eTIV",
    "BrainSegVol-to-eTIV, BrainSegVol-to-eTIV": "BrainSegVol-to-eTIV",
    "MaskVol-to-eTIV, MaskVol-to-eTIV": "MaskVol-to-eTIV",
    "lhSurfaceHoles, lhSurfaceHoles": "lhSurfaceHoles", "rhSurfaceHoles, rhSurfaceHoles": "rhSurfaceHoles",
    "SurfaceHoles, SurfaceHoles": "SurfaceHoles", "BrainSeg, BrainSegVol": "BrainSegVol",
    "BrainSegNotVent, BrainSegVolNotVent": "BrainSegVolNotVent",
    "BrainSegNotVentSurf, BrainSegVolNotVentSurf": "BrainSegVolNotVentSurf",
}

# aparcstats2table --meas name -> column in the ?h.<parc>.stats table (FreeSurfer 7).
APARC_MEASURES = {"area": "SurfArea", "volume": "GrayVol", "thickness": "ThickAvg", "thicknessstd": "ThickStd",
                  "meancurv": "MeanCurv", "gauscurv": "GausCurv", "foldind": "FoldInd", "curvind": "CurvInd"}
# Hemisphere totals aparcstats2table adds to some measures' tables.
APARC_EXTRAS = {"area": ("Cortex, WhiteSurfArea", "WhiteSurfArea"),
                "thickness": ("Cortex, MeanThickness", "MeanThickness")}


def number(text: str) -> str:
    """A value as FreeSurfer's tables write it: Python's float text (7561.8, 2.391, 0.0)."""
    return str(float(text))


def read_stats(path: Path) -> tuple[list[dict], dict[str, str]]:
    """Rows of the table (by '# ColHeaders' names) and the '# Measure' lines (prefix -> value)."""
    rows, measures, headers = [], {}, None
    for line in path.read_text().splitlines():
        if line.startswith("# Measure "):
            parts = [p.strip() for p in line[len("# Measure "):].split(",")]
            measures[f"{parts[0]}, {parts[1]}"] = parts[3]
        elif line.startswith("# ColHeaders"):
            headers = line.split()[2:]
        elif line.strip() and not line.startswith("#") and headers:
            rows.append(dict(zip(headers, line.split())))
    if headers is None:
        raise ValueError(f"{path} has no '# ColHeaders' line; is it a FreeSurfer stats file?")
    return rows, measures


def aseg_row(path: Path) -> dict[str, str]:
    rows, measures = read_stats(path)
    values = {r["StructName"]: number(r["Volume_mm3"]) for r in rows}
    # Global measures in the order they appear in the file, as asegstats2table does.
    values.update({ASEG_MEASURES[key]: number(v) for key, v in measures.items() if key in ASEG_MEASURES})
    return values


def aparc_rows(path: Path, hemi: str) -> dict[str, dict[str, str]]:
    """measure -> {column name: value} for one hemisphere's parcellation file."""
    rows, measures = read_stats(path)
    tables = {}
    for meas, column in APARC_MEASURES.items():
        values = {f"{hemi}_{r['StructName']}_{meas}": number(r[column]) for r in rows}
        if meas in APARC_EXTRAS and APARC_EXTRAS[meas][0] in measures:
            key, name = APARC_EXTRAS[meas]
            values[f"{hemi}_{name}_{meas}"] = number(measures[key])
        # eTIV / BrainSegVolNotVent, when the file has them, are added unprefixed (as FreeSurfer does).
        for key, name in (("EstimatedTotalIntraCranialVol, eTIV", "eTIV"),
                          ("BrainSegNotVent, BrainSegVolNotVent", "BrainSegVolNotVent")):
            if key in measures:
                values[name] = number(measures[key])
        tables[meas] = values
    return tables


def write_table(path: Path, first_header: str, rows: dict[str, dict[str, str]]) -> None:
    """Subjects as rows; columns in the order of the first subject (all subjects must match)."""
    columns = list(next(iter(rows.values())))
    for subject, values in rows.items():
        if list(values) != columns:
            raise ValueError(f"{subject}'s {path.name} has different regions/structures than the other subjects; "
                             "were they processed with different FreeSurfer versions or atlases?")
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow([first_header] + columns)
        for subject, values in rows.items():
            writer.writerow([subject] + [values[c] for c in columns])


def extract(subjects_dir: Path, out_dir: Path, subjects: list[str], parcellations: list[str], log) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    found, missing = [], []
    for subject in subjects:
        files = [subjects_dir / subject / "stats" / "aseg.stats"] + [
            subjects_dir / subject / "stats" / f"{h}.{p}.stats" for p in parcellations for h in ("lh", "rh")]
        absent = [f for f in files if not f.is_file()]
        found.append({"subject_id": subject, "files_found": len(files) - len(absent), "files_expected": len(files),
                      "missing": "; ".join(str(f.relative_to(subjects_dir)) for f in absent)})
        missing += absent
    with (out_dir / "extraction_report.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(found[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(found)
    if missing:
        sys.exit("FreeSurfer stats files are missing, so no tables were made (nothing is skipped silently):\n  "
                 + "\n  ".join(str(f) for f in missing)
                 + f"\nThese subjects' FreeSurfer step may have failed: check their fMRIPrep report and log. "
                 f"Details: {out_dir / 'extraction_report.csv'}")

    aseg = {s: aseg_row(subjects_dir / s / "stats" / "aseg.stats") for s in subjects}
    write_table(out_dir / "aseg_volumes.csv", "Measure:volume", aseg)
    wide = {s: dict(aseg[s]) for s in subjects}
    for parc in parcellations:
        for hemi in ("lh", "rh"):
            per_subject = {s: aparc_rows(subjects_dir / s / "stats" / f"{hemi}.{parc}.stats", hemi) for s in subjects}
            for meas in APARC_MEASURES:
                table = {s: per_subject[s][meas] for s in subjects}
                write_table(out_dir / f"{hemi}_{parc}_{meas}.csv", f"{hemi}.{parc}.{meas}", table)
                for s in subjects:
                    for column, value in table[s].items():
                        # Other parcellations get their name in the column so nothing clashes.
                        name = column if parc == "aparc" or column in ("eTIV", "BrainSegVolNotVent") \
                            else column.replace(f"{hemi}_", f"{hemi}_{parc.replace('.', '_')}_", 1)
                        wide[s].setdefault(name, value)
    write_table(out_dir / "brain_stats_wide.csv", "subject_id", wide)
    log.write(f"{len(subjects)} subject(s): {', '.join(subjects)}\n"
              f"aseg: {len(aseg[subjects[0]])} columns; brain_stats_wide.csv: {len(wide[subjects[0]])} columns\n"
              f"parcellations: {', '.join(parcellations)}; tables in {out_dir}\n")


if "snakemake" in globals():
    with open(snakemake.log[0], "w") as log_file:
        extract(Path(snakemake.params.freesurfer_dir), Path(snakemake.params.out_dir),
                [f"sub-{s}" for s in snakemake.params.subjects], list(snakemake.params.parcellations), log_file)
elif __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--subjects-dir", required=True, type=Path)
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--subjects", nargs="+", required=True)
    parser.add_argument("--parcellations", nargs="+", default=["aparc"])
    args = parser.parse_args()
    extract(args.subjects_dir, args.out_dir, args.subjects, args.parcellations, sys.stdout)
