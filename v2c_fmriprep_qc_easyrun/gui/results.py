"""
gui/results.py — save one analysis so it can be read later and repeated exactly; make figures.

Each run goes to <output_root>/results/clinical/<YYYYmmdd_HHMMSS>_<analysis>/:
  spec.json               what was chosen (analysis, variables, filters, ICV option, workbook, ...)
  analysis_dataset.csv    the merged data the analysis used (only the columns it needs + subject)
  merge_report.txt        who was in the analysis and who was left out, and why
  <table>.csv             each result table (e.g. ttest.csv, glm_coefficients.csv)
  results.xlsx            all result tables, one tab each
  figure_*.png            the figures shown in the app
Repeat it without the GUI:  python gui/run_analysis.py <folder>/spec.json
"""

import json
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files; no screen needed
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


def columns_used(spec: dict) -> list[str]:
    """Every data column the spec refers to (for the saved analysis dataset)."""
    keys = ("variables", "dvs", "xs", "ys", "predictors", "covariates", "categorical")
    cols = [c for k in keys for c in (spec.get(k) or [])]
    cols += [spec[k] for k in ("group",) if spec.get(k)]
    cols += [c for pair in spec.get("pairs") or [] for c in pair]
    cols += [c for pair in spec.get("interactions") or [] for c in pair]
    cols += list((spec.get("filters") or {}).keys())
    if spec.get("icv_adjust"):
        cols += spec["icv_adjust"]["cols"] + [spec["icv_adjust"]["icv"]]
    return list(dict.fromkeys(["subject"] + cols))


def figures(data: pd.DataFrame, spec: dict, tables: dict[str, pd.DataFrame]) -> dict[str, plt.Figure]:
    """Simple, readable figures for each analysis type (at most 6 per run)."""
    figs = {}
    a = spec["analysis"]
    if a in ("ttest", "anova"):
        group = spec["group"]
        for dv in spec["dvs"][:6]:
            d = data[[dv, group]].dropna()
            d[dv] = pd.to_numeric(d[dv], errors="coerce")
            labels = sorted(d[group].unique(), key=str)
            fig, ax = plt.subplots(figsize=(4.5, 3.5))
            values = [d.loc[d[group] == g, dv].dropna() for g in labels]
            ax.boxplot(values, tick_labels=[str(g) for g in labels], showfliers=False)
            for i, v in enumerate(values, start=1):
                ax.scatter(np.full(len(v), i) + np.random.default_rng(0).uniform(-0.08, 0.08, len(v)), v, s=14, alpha=0.7)
            ax.set_title(dv, fontsize=9); ax.set_xlabel(group); fig.tight_layout()
            figs[f"box_{dv}"] = fig
    elif a == "correlation":
        res = tables["correlation"].head(6)
        for _, row in res.iterrows():
            d = data[[row["x"], row["y"]]].apply(pd.to_numeric, errors="coerce").dropna()
            fig, ax = plt.subplots(figsize=(4.5, 3.5))
            ax.scatter(d[row["x"]], d[row["y"]], s=16)
            if len(d) >= 2:
                slope, intercept = np.polyfit(d[row["x"]], d[row["y"]], 1)
                xs = np.linspace(d[row["x"]].min(), d[row["x"]].max(), 50)
                ax.plot(xs, slope * xs + intercept)
            ax.set_xlabel(row["x"]); ax.set_ylabel(row["y"])
            ax.set_title(f"r = {row['r']:.2f}, p = {row['p']:.3g} (n = {row['n']})", fontsize=9); fig.tight_layout()
            figs[f"scatter_{row['x']}_vs_{row['y']}"] = fig
    elif a == "glm":
        coef = tables["glm_coefficients"]
        coef = coef[coef["term"] != "Intercept"]
        for dv, c in list(coef.groupby("dv"))[:6]:
            fig, ax = plt.subplots(figsize=(5, 0.5 + 0.4 * len(c)))
            y = np.arange(len(c))
            ax.errorbar(c["estimate"], y, xerr=[c["estimate"] - c["ci_low"], c["ci_high"] - c["estimate"]], fmt="o")
            ax.axvline(0, color="grey", lw=0.8); ax.set_yticks(y, c["term"]); ax.set_title(f"{dv}: estimate ± 95% CI", fontsize=9)
            fig.tight_layout()
            figs[f"coefficients_{dv}"] = fig
    return figs


def safe_name(text: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in text)[:80]


def run_and_save(results_root: Path, spec: dict, data: pd.DataFrame, report_lines: list[str]):
    """Save the analysis dataset, read it back, run the analysis on exactly that, and save everything.

    Running on the re-read file (not the in-memory table) makes the saved results and any later
    rerun (run_analysis.py) start from the very same numbers: CSV storage rounds the 16th-17th
    digit, which would otherwise make reruns differ in the last decimal place.
    Returns (folder, result tables, figures)."""
    import stats_engine as se

    folder = Path(results_root) / f"{datetime.now():%Y%m%d_%H%M%S}_{spec['analysis']}"
    suffix = 1
    while folder.exists():                 # two runs in the same second
        suffix += 1
        folder = folder.with_name(f"{folder.name.split('-')[0]}-{suffix}")
    folder.mkdir(parents=True)
    (folder / "spec.json").write_text(json.dumps(spec, indent=2, default=str) + "\n")
    data[[c for c in columns_used(spec) if c in data.columns]].to_csv(folder / "analysis_dataset.csv", index=False)
    saved = pd.read_csv(folder / "analysis_dataset.csv", dtype={"subject": str})
    tables = se.run_spec(saved, spec)
    figs = figures(se.prepare(saved, spec), spec, tables)
    (folder / "merge_report.txt").write_text("\n".join(report_lines) + "\n")
    with pd.ExcelWriter(folder / "results.xlsx") as writer:
        for name, table in tables.items():
            table.to_csv(folder / f"{name}.csv", index=False)
            table.to_excel(writer, sheet_name=name[:31], index=False)
    for name, fig in figs.items():
        fig.savefig(folder / f"figure_{safe_name(name)}.png", dpi=150)
    return folder, tables, figs
