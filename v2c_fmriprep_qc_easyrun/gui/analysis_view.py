"""
gui/analysis_view.py — the wizard's last step: choose an analysis and variables, run, show, save.

Only collects choices and shows results; statistics are in stats_engine.py, saving/figures in
results.py. (To be redesigned later, per the lab's plan.)
"""

import re

import pandas as pd
import streamlit as st

import results as res
import stats_engine as se

ICV = "EstimatedTotalIntraCranialVol"
APARC = re.compile(r"^(lh|rh)_(.+)_(area|volume|thickness|thicknessstd|meancurv|gauscurv|foldind|curvind)$")
MEASURE_NAMES = {"area": "surface area", "volume": "gray-matter volume", "thickness": "average thickness",
                 "thicknessstd": "thickness SD", "meancurv": "mean curvature", "gauscurv": "Gaussian curvature",
                 "foldind": "folding index", "curvind": "curvature index"}


def render(merged, report: list[str], results_dir, source_name: str) -> None:
    data = merged.data
    clinical_vars = [c for c in merged.clinical_columns if c in data.columns] + merged.severity_columns
    numeric_like = [c for c in data.columns if c != "subject" and pd.to_numeric(data[c], errors="coerce").notna().any()]
    aseg_vars = [c for c in merged.brain_columns if not APARC.match(c)]
    aparc = {c: APARC.match(c).groups() for c in merged.brain_columns if APARC.match(c)}

    with st.expander("Variable types (which columns are groups/categories)"):
        default_cat = [c for c in clinical_vars if c not in numeric_like or data[c].dropna().nunique() <= 2]
        categorical = st.multiselect("Treat as groups/categories", clinical_vars, default=default_cat,
                                     help="E.g. a group coded 0/1 should be a category in models.")
    by_domain = {}
    for name, domain in merged.domains.items():
        by_domain.setdefault(domain or "other", []).extend([v for v in (name, f"{name}_severity") if v in data.columns])

    def clinical_picker(label, key, numeric_only=True):
        choices = [c for c in clinical_vars if (c in numeric_like) or not numeric_only]
        cols = st.columns([3, 2])
        picked = cols[0].multiselect(label, choices, key=key)
        domain = cols[1].selectbox("…or add a whole domain", ["(none)"] + sorted(by_domain), key=key + "_dom")
        return list(dict.fromkeys(picked + (by_domain.get(domain, []) if domain != "(none)" else [])))

    def brain_picker(label, key):
        if not merged.brain_columns:
            return []
        st.markdown(f"**{label}**")
        family = st.radio("Brain measures", ["none", "subcortical volumes (aseg)", "cortical (aparc)"],
                          horizontal=True, key=key + "_fam")
        if family.startswith("subcortical"):
            return st.multiselect("Structures / global measures", aseg_vars, key=key + "_aseg")
        if family.startswith("cortical"):
            measures = sorted({m for _, _, m in aparc.values()})
            cols = st.columns(3)
            measure = cols[0].selectbox("Measure", measures, format_func=lambda m: MEASURE_NAMES.get(m, m), key=key + "_m")
            hemis = cols[1].multiselect("Hemisphere", ["lh", "rh"], default=["lh", "rh"], key=key + "_h")
            regions = sorted({r for h, r, m in aparc.values() if m == measure})
            chosen = cols[2].multiselect("Regions (empty = all)", regions, key=key + "_r")
            return [c for c, (h, r, m) in aparc.items() if m == measure and h in hemis and (not chosen or r in chosen)]
        return []

    def group_picker(label, key):
        options = [c for c in clinical_vars if c in categorical]
        if not options:
            st.warning("No group/category columns: mark one under 'Variable types' above.")
            return None
        return st.selectbox(label, options, key=key)

    analysis = st.radio("Choose an analysis", ["descriptives", "ttest", "paired_ttest", "anova", "correlation", "glm"],
                        format_func={"descriptives": "Descriptives", "ttest": "t-test (2 groups)",
                                     "paired_ttest": "Paired t-test", "anova": "One-way ANOVA",
                                     "correlation": "Correlation", "glm": "GLM / regression"}.get, horizontal=True)
    spec: dict = {"analysis": analysis}
    if analysis == "descriptives":
        spec["variables"] = clinical_picker("Clinical variables", "d_vars", numeric_only=False) + brain_picker("Brain variables", "d_brain")
        group = st.selectbox("Split by group (optional)", ["(none)"] + [c for c in clinical_vars if c in categorical])
        spec["group"] = None if group == "(none)" else group
    elif analysis in ("ttest", "anova"):
        spec["group"] = group_picker("Group", "g")
        spec["dvs"] = clinical_picker("Outcomes (clinical)", "o_clin") + brain_picker("Outcomes (brain)", "o_brain")
        if analysis == "ttest":
            spec["equal_var"] = st.checkbox("Assume equal variances (Student's t; default is Welch's)", value=False)
    elif analysis == "paired_ttest":
        cols = st.columns(2)
        spec["pairs"] = [[cols[0].selectbox("Time 1 / condition 1", numeric_like), cols[1].selectbox("Time 2 / condition 2", numeric_like)]]
    elif analysis == "correlation":
        spec["xs"] = clinical_picker("X variables (clinical)", "x_clin") + brain_picker("X variables (brain)", "x_brain")
        spec["ys"] = clinical_picker("Y variables (clinical)", "y_clin") + brain_picker("Y variables (brain)", "y_brain")
        spec["method"] = st.radio("Method", ["pearson", "spearman"], horizontal=True)
        spec["covariates"] = st.multiselect("Covariates (partial correlation; optional)",
                                            [c for c in numeric_like if c in clinical_vars] + ([ICV] if ICV in data else []))
    elif analysis == "glm":
        spec["dvs"] = clinical_picker("Outcome(s) (clinical)", "dv_clin") + brain_picker("Outcome(s) (brain)", "dv_brain")
        spec["predictors"] = st.multiselect("Predictors", clinical_vars + aseg_vars)
        suggested = [ICV] if ICV in data and any(v in merged.brain_columns for v in spec["dvs"]) else []
        spec["covariates"] = st.multiselect("Covariates (e.g. age, sex, ICV)", clinical_vars + ([ICV] if ICV in data else []),
                                            default=[c for c in suggested if c not in spec["predictors"]])
        spec["family"] = st.selectbox("Model", ["gaussian", "binomial", "poisson"],
                                      format_func={"gaussian": "linear regression / ANCOVA", "binomial": "logistic (0/1 outcome)",
                                                   "poisson": "Poisson (counts)"}.get)
        spec["categorical"] = [c for c in spec["predictors"] + spec["covariates"] if c in categorical]

    outcomes = spec.get("dvs") or spec.get("xs", []) + spec.get("ys", [])
    volumes = [v for v in outcomes if (v in aseg_vars and v != ICV) or (APARC.match(v) and APARC.match(v).group(3) == "volume")]
    if volumes and ICV in data:
        how = st.radio("Head size (ICV) for brain volumes", ["no adjustment", "volume ÷ ICV (proportion)", "residual method"],
                       horizontal=True, help="In a GLM, adding ICV as a covariate is usually preferred. Thickness is normally not adjusted.")
        if how != "no adjustment":
            spec["icv_adjust"] = {"cols": volumes, "icv": ICV, "method": "proportion" if "proportion" in how else "residual"}
            for key in ("dvs", "xs", "ys"):
                if key in spec:
                    spec[key] = [f"{v}_icvadj" if v in volumes else v for v in spec[key]]
    spec["workbook"] = source_name

    if st.button("Run analysis", type="primary"):
        try:
            folder, tables, figs = res.run_and_save(results_dir, spec, data, report)
        except (se.AnalysisError, KeyError) as problem:
            st.error(f"Can't run this analysis: {problem}")
            return
        except Exception as problem:  # unexpected: say what happened, no traceback
            st.error(f"Something went wrong ({type(problem).__name__}: {problem}). Please report it with the choices you made.")
            return
        for name, table in tables.items():
            st.subheader(name.replace("_", " "))
            st.dataframe(table, width="stretch")
        for fig in figs.values():
            st.pyplot(fig, width="content")
        st.success(f"Saved to {folder}  (repeat it exactly: gui/run_analysis.py {folder / 'spec.json'})")
