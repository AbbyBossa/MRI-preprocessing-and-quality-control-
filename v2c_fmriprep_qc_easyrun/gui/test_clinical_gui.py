"""
Tests for the clinical GUI's data handling and statistics (no screen needed).
Run (LOCAL, from the pipeline folder):  .envs/clinical_gui/bin/python -m pytest -q clinical_gui
Statistics are checked against scipy / statsmodels / a precision-matrix partial correlation
(adapted from the clinical-stats-gui skill's reference tests).
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import results as res  # noqa: E402
import stats_engine as se  # noqa: E402
import workbook as wb  # noqa: E402


@pytest.fixture
def df():
    rng = np.random.default_rng(0)
    n = 90
    g = np.repeat(["Control", "Trauma", "PTSD"], n // 3)
    icv = rng.normal(1.5e6, 1e5, n)
    return pd.DataFrame({
        "subject": [str(i) for i in range(n)], "Group": g, "Age": rng.normal(35, 8, n),
        "Sex": rng.choice(["F", "M"], n), "ICV": icv,
        "Left-Hippocampus": 4000 + 0.002 * icv + (g == "PTSD") * -200 + rng.normal(0, 150, n),
        "CAPS": rng.normal(30, 10, n) + (g == "PTSD") * 25, "PTSD": (g == "PTSD").astype(int)})


# ---- workbook rules ------------------------------------------------------------------------

def test_normalize_id_with_or_without_sub():
    assert wb.normalize_id("sub-013") == wb.normalize_id(13) == wb.normalize_id("13.0") == wb.normalize_id(" SUB-13 ") == "13"
    assert wb.normalize_id("sub-zvr012") == "ZVR012" and wb.normalize_id(None) == ""


def make_book(**changes):
    clinical = pd.DataFrame({"subject_id": ["13", "sub-25", "33", "40"], "age": [30, 41, 25, 52], "sex": ["F", "M", "F", "M"],
                             "race": ["White", "Asian", "White", "Black"], "ethnicity": ["NH", "NH", "H", "NH"],
                             "Years of Education": [16, 12, 18, 14], "group": ["A", "B", "A", "B"],
                             "HAMD": [0, 52, 26, 60], "HAMA": [56, 0, 7, 3]})
    assess = pd.DataFrame({"assessment": ["HAMD", "HAMA"], "min_score": [0, 0], "max_score": [52, 56],
                           "domain": ["depression", "anxiety"]})
    # Workbooks are read with dtype=object (cells as written), as the wizard does.
    book = {"Clinical Data": clinical.astype(object), "Clinical Assessments": assess.astype(object)}
    for key, value in changes.items():
        book[key] = value
    return book


def brain():
    return pd.DataFrame({"subject_id": ["sub-13", "sub-25", "sub-33", "sub-99"], "Left-Hippocampus": [4000.0, 4100.0, 3900.0, 4200.0]})


def test_check_and_merge_with_review_decisions():
    check = wb.check_workbook(make_book(), ["13", "25", "33", "99"])
    assert check.problems == []
    warnings = " ".join(check.warnings)
    assert "outside 0–52" in warnings and "sub-40" in warnings and "sub-99" in warnings   # range; not in BIDS; no clinical
    decisions = {"13": {"decision": "include"}, "25": {"decision": "include"}, "33": {"decision": "exclude"}}
    m = wb.merge(check, brain(), decisions)
    r = m.report
    assert r["excluded_by_review"] == ["33"] and r["not_reviewed"] == ["40"] and r["final_subjects"] == ["13", "25"]
    d = m.data.set_index("subject")
    assert d.loc["13", "HAMD_severity"] == 0.0 and d.loc["25", "HAMD_severity"] == 1.0   # (score-min)/(max-min), 0-1
    assert d.loc["13", "HAMA_severity"] == 1.0 and m.domains == {"HAMD": "depression", "HAMA": "anxiety"}
    assert "years_of_education" in m.data.columns          # 'Years of Education' accepted and renamed


def test_unreviewed_can_be_included_and_out_of_range_is_empty():
    check = wb.check_workbook(make_book())
    b = pd.concat([brain(), pd.DataFrame({"subject_id": ["sub-40"], "Left-Hippocampus": [4050.0]})])
    m = wb.merge(check, b, {}, include_unreviewed=True)
    assert "40" in m.report["final_subjects"] and pd.isna(m.data.set_index("subject").loc["40", "HAMD_severity"])


def test_workbook_problems_are_specific():
    book = make_book()
    book["Clinical Data"] = book["Clinical Data"].drop(columns=["race"])
    assert "race" in wb.check_workbook(book).problems[0]
    book = make_book()
    book["Clinical Data"].loc[3, "subject_id"] = "sub-13"
    book["Clinical Data"].loc[1, "age"] = "forty"
    problems = " ".join(wb.check_workbook(book).problems)
    assert "more than once" in problems and "row 3" in problems           # Excel row of 'forty'
    book = make_book()
    book["Clinical Assessments"].loc[0, "assessment"] = "HAM-D"
    assert "exactly that name" in " ".join(wb.check_workbook(book).problems)
    with pytest.raises(ValueError):
        wb.merge(wb.check_workbook(book), brain(), {})


def test_template_workbook_passes():
    book = pd.read_excel(Path(__file__).resolve().parent.parent / "resources/templates/clinical_workbook.xlsx",
                         sheet_name=None, dtype=object)
    check = wb.check_workbook(book)
    assert check.problems == [] and check.sheets == {"clinical": "Clinical Data", "assessments": "Clinical Assessments"}
    assert wb.add_severity(check.clinical, check.assessments)[2] == ["HAMA_severity", "HAMD_severity"]


# ---- statistics ----------------------------------------------------------------------------

def test_ttest_matches_scipy_and_refuses_three_groups(df):
    d = df[df.Group != "Trauma"]
    r = se.ttest_ind(d, ["Left-Hippocampus"], "Group")
    ref = stats.ttest_ind(d[d.Group == "Control"]["Left-Hippocampus"], d[d.Group == "PTSD"]["Left-Hippocampus"], equal_var=False)
    assert r.loc[0, "p"] == pytest.approx(ref.pvalue)
    with pytest.raises(se.AnalysisError, match="exactly 2"):
        se.ttest_ind(df, ["CAPS"], "Group")


def test_text_column_refused(df):
    with pytest.raises(se.AnalysisError, match="contains text"):
        se.correlation(df, ["Sex"], ["CAPS"])


def test_anova(df):
    om, ph = se.anova_oneway(df, ["CAPS", "Left-Hippocampus"], "Group")
    assert len(om) == 2 and "p_fdr" in om and len(ph) == 6
    ref = stats.f_oneway(*[df[df.Group == g]["CAPS"] for g in sorted(df.Group.unique())])
    assert om.loc[om.dv == "CAPS", "p"].iloc[0] == pytest.approx(ref.pvalue)


def test_partial_correlation_matches_precision_matrix(df):
    r = se.correlation(df, ["Left-Hippocampus"], ["CAPS"], covariates=["Age", "ICV"]).loc[0, "r"]
    P = np.linalg.inv(np.cov(df[["Left-Hippocampus", "CAPS", "Age", "ICV"]].values.T))
    assert r == pytest.approx(-P[0, 1] / np.sqrt(P[0, 0] * P[1, 1]))


def test_spearman(df):
    r = se.correlation(df, ["Age"], ["CAPS"], method="spearman").loc[0, "r"]
    assert r == pytest.approx(stats.spearmanr(df.Age, df.CAPS).statistic)


def test_glm_ols_and_logistic(df):
    coef, fit = se.glm(df, ["Left-Hippocampus"], ["Group"], ["Age", "Sex", "ICV"], categorical=["Group", "Sex"])
    assert fit.loc[0, "n"] == len(df) and coef.term.str.contains("PTSD").any()
    import statsmodels.formula.api as smf
    ref = smf.ols('Q("Left-Hippocampus") ~ C(Group) + Age + C(Sex) + ICV', data=df).fit()
    assert fit.loc[0, "r2"] == pytest.approx(ref.rsquared)
    coef, _ = se.glm(df, ["PTSD"], ["Left-Hippocampus"], ["ICV"], family="binomial")
    assert "odds_ratio" in coef
    with pytest.raises(se.AnalysisError, match="0/1"):
        se.glm(df, ["CAPS"], ["Age"], family="binomial")


def test_icv_proportion(df):
    d = se.icv_adjust(df, ["Left-Hippocampus"], "ICV")
    assert d["Left-Hippocampus_icvadj"].iloc[0] == pytest.approx(df["Left-Hippocampus"].iloc[0] / df["ICV"].iloc[0])


# ---- saved analyses repeat exactly ---------------------------------------------------------

@pytest.mark.parametrize("spec", [
    {"analysis": "descriptives", "variables": ["Age", "Sex"], "group": "Group"},
    {"analysis": "ttest", "dvs": ["Left-Hippocampus", "CAPS"], "group": "Sex"},
    {"analysis": "anova", "dvs": ["CAPS"], "group": "Group"},
    {"analysis": "correlation", "xs": ["Left-Hippocampus"], "ys": ["CAPS", "Age"], "method": "pearson", "covariates": ["ICV"]},
    {"analysis": "glm", "dvs": ["Left-Hippocampus"], "predictors": ["Group"], "covariates": ["Age", "ICV"],
     "categorical": ["Group"], "family": "gaussian",
     "icv_adjust": {"cols": ["Left-Hippocampus"], "icv": "ICV", "method": "proportion"}},
])
def test_saved_run_repeats_identically(df, spec, tmp_path):
    folder, tables, figs = res.run_and_save(tmp_path, spec, df, ["test"])
    assert set(tables) and (spec["analysis"] == "descriptives" or figs or spec["analysis"] == "anova")
    assert (folder / "spec.json").is_file() and (folder / "results.xlsx").is_file()
    done = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "run_analysis.py"),
                           str(folder / "spec.json"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "DIFFERENT" not in done.stdout
