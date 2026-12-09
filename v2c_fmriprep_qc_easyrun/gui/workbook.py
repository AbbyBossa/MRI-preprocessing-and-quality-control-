"""
gui/workbook.py — read and check the clinical workbook, and merge it with the brain measures.

No statistics and no screen code here, so it can be tested alone. The workbook is only read.
Workbook (template: resources/templates/clinical_workbook.xlsx), two tabs:
  Clinical Data          one row per subject. Required columns: subject_id, age, sex, race, ethnicity,
                         years_of_education (age and years_of_education are numbers; sex, race and
                         ethnicity any wording). Then one column per assessment score (named exactly like
                         the assessment) and any other variables (e.g. learner / non-learner).
  Clinical Assessments   one row per assessment: assessment, min_score, max_score, domain.
QC: the include/exclude decisions made in the wizard's review step (gui/qc_decisions.py).
Output of merge(): one row per subject that has clinical data, brain measures and an 'include'
decision; <assessment>_severity = (score - min) / (max - min), a 0-1 proportion.
"""

import re
from dataclasses import dataclass, field

import pandas as pd

REQUIRED = ["subject_id", "age", "sex", "race", "ethnicity", "years_of_education"]
NUMERIC_REQUIRED = ["age", "years_of_education"]
ASSESSMENT_COLUMNS = ["assessment", "min_score", "max_score", "domain"]


def normalize_id(value) -> str:
    """'sub-013', 'SUB-13', ' 13 ', 13, 13.0 -> '13'; 'sub-ZVR012' -> 'ZVR012'.
    Leading zeros are dropped only for purely numeric IDs, so BIDS 'sub-013' matches '13'."""
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if re.fullmatch(r"\d+\.0+", text):          # Excel turned 13 into 13.0
        text = text.split(".")[0]
    text = re.sub(r"^sub-", "", text, flags=re.IGNORECASE)
    return str(int(text)) if text.isdigit() else text.upper()


def _key(name) -> str:
    """Column names compared loosely: 'Years of Education' == 'years_of_education'."""
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def find_columns(df: pd.DataFrame, wanted: list[str]) -> dict[str, str | None]:
    lookup = {_key(c): c for c in df.columns}
    return {w: lookup.get(_key(w)) for w in wanted}


def find_sheets(sheet_names: list[str]) -> dict[str, str | None]:
    def find(*words):
        return next((s for s in sheet_names if any(w in s.lower() for w in words)), None)
    return {"clinical": find("clinical data", "data"), "assessments": find("assessment", "scale")}


@dataclass
class WorkbookCheck:
    sheets: dict
    problems: list[str] = field(default_factory=list)     # must be fixed before continuing
    warnings: list[str] = field(default_factory=list)     # worth a look; doesn't block
    clinical: pd.DataFrame | None = None                  # Clinical Data, with column 'subject'
    assessments: pd.DataFrame | None = None


def check_workbook(book: dict[str, pd.DataFrame], bids_subjects: list[str] | None = None) -> WorkbookCheck:
    """Check the workbook's layout and contents; say exactly what to fix (tab, row, column)."""
    sheets = find_sheets(list(book))
    result = WorkbookCheck(sheets)
    if not sheets["clinical"]:
        result.problems.append(f"No 'Clinical Data' tab found (tabs: {', '.join(book)}). Use the template's tab names.")
        return result
    clinical = book[sheets["clinical"]].dropna(how="all").copy()
    cols = find_columns(clinical, REQUIRED)
    missing = [w for w, c in cols.items() if c is None]
    if missing:
        result.problems.append(f"Tab '{sheets['clinical']}' is missing required column(s): {', '.join(missing)}.")
        return result
    clinical = clinical.rename(columns={c: w for w, c in cols.items()})
    clinical.insert(0, "subject", clinical["subject_id"].map(normalize_id))
    blank = [i + 2 for i in clinical.index[clinical["subject"] == ""]]       # +2: Excel row (header is row 1)
    if blank:
        result.problems.append(f"'{sheets['clinical']}': empty subject_id in row(s) {', '.join(map(str, blank))}.")
    dups = sorted(clinical.loc[clinical["subject"].duplicated() & (clinical["subject"] != ""), "subject"].unique())
    if dups:
        result.problems.append("These subjects appear more than once in '" + sheets["clinical"] + "': "
                               + ", ".join(f"sub-{d}" for d in dups) + ". Each subject needs exactly one row.")
    for col in NUMERIC_REQUIRED:
        values = pd.to_numeric(clinical[col], errors="coerce")
        bad = [f"row {i + 2} ('{clinical.at[i, col]}')" for i in clinical.index if clinical.at[i, col] is not None
               and pd.notna(clinical.at[i, col]) and pd.isna(values[i])]
        if bad:
            result.problems.append(f"'{col}' must be a number; not a number in {', '.join(bad[:8])}.")
        clinical[col] = values
    for col in REQUIRED[1:]:
        empty = int(clinical[col].isna().sum())
        if empty:
            result.warnings.append(f"'{col}' is empty for {empty} subject(s); they'll be left out of analyses using it.")
    if bids_subjects is not None:
        ids = set(clinical["subject"]) - {""}
        not_in_bids = sorted(ids - set(bids_subjects), key=lambda s: (len(s), s))
        no_clinical = sorted(set(bids_subjects) - ids, key=lambda s: (len(s), s))
        if not_in_bids:
            result.warnings.append("In the workbook but not in the BIDS dataset (check the IDs): "
                                   + ", ".join(f"sub-{s}" for s in not_in_bids))
        if no_clinical:
            result.warnings.append("In the BIDS dataset but not in the workbook: " + ", ".join(f"sub-{s}" for s in no_clinical))
    result.clinical = clinical

    if not sheets["assessments"]:
        result.warnings.append("No 'Clinical Assessments' tab: no severity scores will be calculated.")
        return result
    assess = book[sheets["assessments"]].dropna(how="all").copy()
    acols = find_columns(assess, ASSESSMENT_COLUMNS)
    amissing = [w for w, c in acols.items() if c is None]
    if amissing:
        result.problems.append(f"Tab '{sheets['assessments']}' is missing column(s): {', '.join(amissing)}.")
        return result
    assess = assess.rename(columns={c: w for w, c in acols.items()})
    for i, row in assess.iterrows():
        name, where = str(row["assessment"]).strip(), f"'{sheets['assessments']}' row {i + 2}"
        if name not in clinical.columns:
            result.problems.append(f"{where}: assessment '{name}' has no column with exactly that name in "
                                   f"'{sheets['clinical']}' (names must match, including capitals and spaces).")
            continue
        try:
            low, high = float(row["min_score"]), float(row["max_score"])
        except (TypeError, ValueError):
            result.problems.append(f"{where}: min_score and max_score of '{name}' must be numbers.")
            continue
        if not high > low:
            result.problems.append(f"{where}: max_score ({high:g}) of '{name}' must be larger than min_score ({low:g}).")
            continue
        if pd.isna(row["domain"]) or not str(row["domain"]).strip():
            result.warnings.append(f"{where}: '{name}' has no domain (e.g. depression, anxiety).")
        scores = pd.to_numeric(clinical[name], errors="coerce")
        text = [clinical.at[j, "subject"] for j in clinical.index if pd.notna(clinical.at[j, name]) and pd.isna(scores[j])]
        if text:
            result.warnings.append(f"'{name}' is not a number for " + ", ".join(f"sub-{s}" for s in text) + ".")
        outside = clinical.loc[scores.notna() & ((scores < low) | (scores > high)), "subject"]
        if len(outside):
            result.warnings.append(f"'{name}' is outside {low:g}–{high:g} for " + ", ".join(f"sub-{s}" for s in outside)
                                   + "; their severity is left empty (check the values).")
    result.assessments = assess
    return result


def add_severity(clinical: pd.DataFrame, assessments: pd.DataFrame | None) -> tuple[pd.DataFrame, dict, list[str]]:
    """<assessment>_severity = (score - min) / (max - min); outside min..max -> empty.
    Returns (table, {assessment: domain}, new columns)."""
    out, domains, new = clinical.copy(), {}, []
    if assessments is None:
        return out, domains, new
    for _, row in assessments.iterrows():
        name = str(row["assessment"]).strip()
        if name not in out.columns:
            continue
        low, high = float(row["min_score"]), float(row["max_score"])
        scores = pd.to_numeric(out[name], errors="coerce")
        inside = scores.between(low, high)
        out[f"{name}_severity"] = ((scores - low) / (high - low)).where(inside)
        domains[name] = "" if pd.isna(row["domain"]) else str(row["domain"]).strip()
        new.append(f"{name}_severity")
    return out, domains, new


@dataclass
class MergeResult:
    data: pd.DataFrame                      # column "subject" = normalized ID, then clinical, severity, brain
    report: dict = field(default_factory=dict)
    domains: dict[str, str] = field(default_factory=dict)       # assessment -> domain
    severity_columns: list[str] = field(default_factory=list)
    clinical_columns: list[str] = field(default_factory=list)
    brain_columns: list[str] = field(default_factory=list)


def merge(check: WorkbookCheck, brain: pd.DataFrame | None, decisions: dict[str, dict] | None,
          include_unreviewed: bool = False) -> MergeResult:
    """Merge a checked workbook with the brain measures and the review decisions."""
    if check.problems or check.clinical is None:
        raise ValueError("Fix the workbook problems first: " + " ".join(check.problems))
    clin, domains, severity = add_severity(check.clinical, check.assessments)
    clinical_columns = [c for c in clin.columns if c not in ("subject", "subject_id") and not c.endswith("_severity")]
    decisions = decisions or {}
    excluded = sorted(s for s in clin["subject"] if decisions.get(s, {}).get("decision") == "exclude")
    unreviewed = sorted(s for s in clin["subject"] if s not in decisions)
    drop = set(excluded) | (set() if include_unreviewed else set(unreviewed))
    report = {"excluded_by_review": excluded, "not_reviewed": unreviewed, "unreviewed_included": include_unreviewed}
    all_ids = set(clin["subject"])
    clin = clin[~clin["subject"].isin(drop)]
    brain_columns = []
    if brain is not None:
        b = brain.copy()
        b.insert(0, "subject", b["subject_id"].map(normalize_id))
        b = b.drop(columns=["subject_id"])
        brain_columns = [c for c in b.columns if c != "subject"]
        report["clinical_only"] = sorted(set(clin["subject"]) - set(b["subject"]))
        report["mri_only"] = sorted(set(b["subject"]) - all_ids)
        clin = clin.merge(b, on="subject", how="inner", suffixes=("", "_brain"))
    report["final_n"] = len(clin)
    report["final_subjects"] = sorted(clin["subject"], key=lambda s: (len(s), s))
    report["warnings"] = list(check.warnings)
    return MergeResult(clin.reset_index(drop=True), report, domains, severity, clinical_columns, brain_columns)


def report_lines(report: dict) -> list[str]:
    """The merge report as plain sentences (shown in the screen and saved with each analysis)."""
    def names(ids):
        return ", ".join(f"sub-{i}" for i in ids) if ids else "none"
    lines = [f"Subjects in the analysis: {report['final_n']} ({names(report.get('final_subjects', []))})",
             f"Excluded in the review step: {names(report['excluded_by_review'])}"]
    if report["not_reviewed"]:
        verb = "included anyway" if report["unreviewed_included"] else "left out"
        lines.append(f"Not reviewed yet ({verb}): {names(report['not_reviewed'])}")
    if "clinical_only" in report:
        lines.append(f"Clinical data but no brain measures (left out): {names(report['clinical_only'])}")
        lines.append(f"Brain measures but no clinical data (left out): {names(report['mri_only'])}")
    lines += [f"Check: {w}" for w in report.get("warnings", [])]
    return lines
