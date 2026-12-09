"""
gui/stats_engine.py — all statistics for the clinical + brain GUI. No screen code.

Adapted from the clinical-stats-gui skill's tested reference. Each analysis takes the merged
table (gui/workbook.py) plus column names and returns result tables (pandas DataFrames).
run_spec() runs a saved analysis description (spec.json) so every GUI analysis can be repeated
exactly without the GUI (gui/run_analysis.py).

Rules: missing values are dropped per analysis (listwise) and the N actually used is reported;
FDR (Benjamini-Hochberg) is added whenever several outcomes are tested; inputs that don't fit an
analysis raise AnalysisError with a plain-language message (shown in the app, never a traceback).
Dependencies: numpy, pandas, scipy (>=1.11), statsmodels (GLM).
"""

from typing import Iterable

import numpy as np
import pandas as pd
from scipy import stats


class AnalysisError(ValueError):
    """Inputs don't fit the analysis; the message says why in plain language."""


# ---- checks and helpers -------------------------------------------------------------------

def _require(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise AnalysisError(f"These columns aren't in the data: {', '.join(missing)}.")


def _numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    """Columns as numbers; refuse (plainly) if a column has no numbers at all."""
    d = df.copy()
    for c in columns:
        converted = pd.to_numeric(d[c], errors="coerce")
        if converted.notna().sum() == 0 and d[c].notna().any():
            raise AnalysisError(f"'{c}' contains text, not numbers; it can't be used as a numeric variable "
                                "(use it as a group/categorical variable instead).")
        d[c] = converted
    return d


def fdr(p: Iterable[float]) -> np.ndarray:
    """Benjamini-Hochberg false discovery rate; NaNs stay NaN."""
    p = np.asarray(list(p), dtype=float)
    out = np.full_like(p, np.nan)
    ok = ~np.isnan(p)
    if ok.any():
        out[ok] = stats.false_discovery_control(p[ok], method="bh")
    return out


def _add_fdr(res: pd.DataFrame, pcol: str = "p") -> pd.DataFrame:
    if len(res) > 1 and pcol in res:
        res[f"{pcol}_fdr"] = fdr(res[pcol])
    return res


def icv_adjust(df: pd.DataFrame, cols: list[str], icv: str, method: str = "proportion") -> pd.DataFrame:
    """Adds <col>_icvadj. 'proportion': volume / ICV. 'residual': volume - b*(ICV - mean ICV)."""
    _require(df, cols + [icv])
    d = _numeric(df, cols + [icv])
    for c in cols:
        if method == "proportion":
            d[f"{c}_icvadj"] = d[c] / d[icv]
        else:
            m = d[[c, icv]].dropna()
            b = np.polyfit(m[icv], m[c], 1)[0]
            d[f"{c}_icvadj"] = d[c] - b * (d[icv] - d[icv].mean())
    return d


# ---- analyses ------------------------------------------------------------------------------

def descriptives(df: pd.DataFrame, variables: list[str], group: str | None = None) -> pd.DataFrame:
    """Numbers: n, mean, SD, median, range, missing, Shapiro-Wilk p. Categories: counts and %."""
    _require(df, variables + ([group] if group else []))
    rows = []
    groups = [(None, df)] if not group else list(df.groupby(group, dropna=True))
    for g, d in groups:
        for v in variables:
            values = pd.to_numeric(d[v], errors="coerce")
            row = {"variable": v} | ({group: g} if group else {})
            if values.notna().sum() > 0 and values.notna().sum() == d[v].notna().sum():
                s = values.dropna()
                row.update(n=len(s), mean=s.mean(), sd=s.std(), median=s.median(), min=s.min(), max=s.max(),
                           missing=int(d[v].isna().sum()))
                if len(s) >= 3:
                    row["shapiro_p"] = stats.shapiro(s).pvalue
            else:
                counts = d[v].value_counts(dropna=False)
                row.update(n=int(d[v].notna().sum()),
                           levels="; ".join(f"{k}: {n} ({n / len(d):.0%})" for k, n in counts.items()))
            rows.append(row)
    return pd.DataFrame(rows)


def ttest_ind(df: pd.DataFrame, dvs: list[str], group: str, equal_var: bool = False) -> pd.DataFrame:
    """Independent-samples t-test per outcome; Welch (unequal variances) unless equal_var."""
    _require(df, dvs + [group])
    levels = sorted(df[group].dropna().unique(), key=str)
    if len(levels) != 2:
        raise AnalysisError(f"'{group}' has {len(levels)} groups ({', '.join(map(str, levels))}); a t-test compares "
                            "exactly 2. Use ANOVA for more groups, or filter the data to two groups.")
    d0 = _numeric(df, dvs)
    a_lab, b_lab = levels
    rows = []
    for dv in dvs:
        a = d0.loc[d0[group] == a_lab, dv].dropna()
        b = d0.loc[d0[group] == b_lab, dv].dropna()
        if len(a) < 2 or len(b) < 2:
            raise AnalysisError(f"'{dv}': each group needs at least 2 subjects with a value "
                                f"({a_lab}: {len(a)}, {b_lab}: {len(b)}).")
        t = stats.ttest_ind(a, b, equal_var=equal_var)
        sp = np.sqrt(((len(a) - 1) * a.var() + (len(b) - 1) * b.var()) / (len(a) + len(b) - 2))
        rows.append({"dv": dv, f"n_{a_lab}": len(a), f"mean_{a_lab}": a.mean(), f"sd_{a_lab}": a.std(),
                     f"n_{b_lab}": len(b), f"mean_{b_lab}": b.mean(), f"sd_{b_lab}": b.std(),
                     "t": t.statistic, "df": t.df, "p": t.pvalue,
                     "cohens_d": (a.mean() - b.mean()) / sp if sp > 0 else np.nan,
                     "levene_p": stats.levene(a, b).pvalue, "test": "Student" if equal_var else "Welch"})
    return _add_fdr(pd.DataFrame(rows))


def ttest_paired(df: pd.DataFrame, pairs: list[tuple[str, str]]) -> pd.DataFrame:
    """Paired t-test per pair of columns (e.g. time 1 vs time 2), with Cohen's d_z."""
    _require(df, [c for p in pairs for c in p])
    d0 = _numeric(df, [c for p in pairs for c in p])
    rows = []
    for x, y in pairs:
        d = d0[[x, y]].dropna()
        if len(d) < 2:
            raise AnalysisError(f"'{x}' vs '{y}': fewer than 2 subjects have both values.")
        t = stats.ttest_rel(d[x], d[y])
        diff = d[x] - d[y]
        rows.append({"pair": f"{x} vs {y}", "n": len(d), "mean_diff": diff.mean(), "t": t.statistic,
                     "df": len(d) - 1, "p": t.pvalue, "cohens_dz": diff.mean() / diff.std()})
    return _add_fdr(pd.DataFrame(rows))


def anova_oneway(df: pd.DataFrame, dvs: list[str], group: str, posthoc: bool = True):
    """One-way ANOVA per outcome (+ eta squared, Levene, Kruskal-Wallis); Tukey HSD post hoc.
    Returns (omnibus table, post hoc table)."""
    _require(df, dvs + [group])
    d0 = _numeric(df, dvs)
    rows, ph = [], []
    for dv in dvs:
        d = d0[[dv, group]].dropna()
        labs = sorted(d[group].unique(), key=str)
        samples = [d.loc[d[group] == lab, dv].values for lab in labs]
        if len(labs) < 2 or min(len(s) for s in samples) < 2:
            raise AnalysisError(f"'{dv}': ANOVA needs at least 2 groups with at least 2 subjects each "
                                f"(found: {', '.join(f'{l}: {len(s)}' for l, s in zip(labs, samples))}).")
        f = stats.f_oneway(*samples)
        grand = d[dv].mean()
        ss_b = sum(len(s) * (s.mean() - grand) ** 2 for s in samples)
        ss_t = ((d[dv] - grand) ** 2).sum()
        rows.append({"dv": dv, "groups": len(labs), "n": len(d), "F": f.statistic,
                     "df_between": len(labs) - 1, "df_within": len(d) - len(labs), "p": f.pvalue,
                     "eta_sq": ss_b / ss_t if ss_t else np.nan,
                     "levene_p": stats.levene(*samples).pvalue, "kruskal_p": stats.kruskal(*samples).pvalue})
        if posthoc and len(labs) > 2:
            tk = stats.tukey_hsd(*samples)
            for i in range(len(labs)):
                for j in range(i + 1, len(labs)):
                    ph.append({"dv": dv, "group_a": labs[i], "group_b": labs[j],
                               "mean_diff": samples[i].mean() - samples[j].mean(), "p_tukey": tk.pvalue[i, j]})
    return _add_fdr(pd.DataFrame(rows)), pd.DataFrame(ph)


def _residualize(y: np.ndarray, Z: np.ndarray) -> np.ndarray:
    Z1 = np.column_stack([np.ones(len(y)), Z])
    beta, *_ = np.linalg.lstsq(Z1, y, rcond=None)
    return y - Z1 @ beta


def correlation(df: pd.DataFrame, xs: list[str], ys: list[str], method: str = "pearson",
                covariates: list[str] | None = None) -> pd.DataFrame:
    """Pearson or Spearman for every x-y pair; partial correlation when covariates are given
    (Spearman partial = rank everything first). FDR across the whole grid."""
    covariates = covariates or []
    _require(df, xs + ys + covariates)
    d0 = _numeric(df, list(dict.fromkeys(xs + ys)))
    rows = []
    for x in xs:
        for y in ys:
            if x == y:
                continue
            d = d0[[x, y] + covariates].dropna()
            if len(d) < 3 + len(covariates):
                raise AnalysisError(f"'{x}' vs '{y}': only {len(d)} subjects have all the values; too few.")
            if method == "spearman":
                d = d.apply(lambda col: col.rank() if pd.api.types.is_numeric_dtype(col) else col)
            if covariates:
                Z = pd.get_dummies(d[covariates], drop_first=True).astype(float).values
                rx, ry = _residualize(d[x].values.astype(float), Z), _residualize(d[y].values.astype(float), Z)
                r = np.corrcoef(rx, ry)[0, 1]
                dof = len(d) - 2 - Z.shape[1]
                t = r * np.sqrt(dof / max(1e-12, 1 - r ** 2))
                p = 2 * stats.t.sf(abs(t), dof)
            else:
                res = stats.pearsonr(d[x], d[y])     # on ranks this is Spearman
                r, p, dof = res.statistic, res.pvalue, len(d) - 2
            rows.append({"x": x, "y": y, "method": method + (" (partial)" if covariates else ""),
                         "covariates": ", ".join(covariates), "n": len(d), "r": r, "df": dof, "p": p})
    return _add_fdr(pd.DataFrame(rows))


def _q(c: str) -> str:
    return f'Q("{c}")'


def glm(df: pd.DataFrame, dvs: list[str], predictors: list[str], covariates: list[str] | None = None,
        family: str = "gaussian", interactions: list[tuple[str, str]] | None = None,
        categorical: list[str] | None = None, standardize: bool = False):
    """One model per outcome: dv ~ predictors + covariates (+ interactions).
    family: gaussian (linear regression / ANCOVA), binomial (logistic; 0/1 outcome), poisson (counts).
    Returns (coefficients, model fit). FDR per term across outcomes."""
    import statsmodels.api as sm
    import statsmodels.formula.api as smf

    covariates, interactions, categorical = covariates or [], interactions or [], categorical or []
    if not predictors:
        raise AnalysisError("Choose at least one predictor.")
    _require(df, dvs + predictors + covariates)
    families = {"gaussian": sm.families.Gaussian(), "binomial": sm.families.Binomial(), "poisson": sm.families.Poisson()}
    if family not in families:
        raise AnalysisError(f"Unknown model family '{family}'; use gaussian, binomial or poisson.")
    term = lambda c: f"C({_q(c)})" if c in categorical else _q(c)
    numeric_cols = [c for c in dict.fromkeys(dvs + predictors + covariates) if c not in categorical]
    d0 = _numeric(df, numeric_cols)
    coefs, fits = [], []
    for dv in dvs:
        cols = list(dict.fromkeys([dv] + predictors + covariates + [v for p in interactions for v in p]))
        d = d0[cols].dropna().copy()
        if family == "binomial" and not set(d[dv].unique()) <= {0, 1}:
            raise AnalysisError(f"Logistic regression needs '{dv}' coded 0/1 (found: {sorted(d[dv].unique())[:6]}).")
        n_terms = 1 + len(predictors) + len(covariates) + len(interactions)
        if len(d) <= n_terms:
            raise AnalysisError(f"'{dv}': only {len(d)} subjects have all values, too few for {n_terms} model terms.")
        if standardize:
            for c in cols:
                if c not in categorical:
                    d[c] = (d[c] - d[c].mean()) / d[c].std()
        rhs = [term(c) for c in predictors + covariates] + [f"{term(a)}:{term(b)}" for a, b in interactions]
        formula = f"{_q(dv)} ~ " + " + ".join(rhs)
        if family == "gaussian":
            m = smf.ols(formula, data=d).fit()
            fits.append({"dv": dv, "n": int(m.nobs), "r2": m.rsquared, "adj_r2": m.rsquared_adj,
                         "F": m.fvalue, "p_model": m.f_pvalue, "aic": m.aic, "formula": formula})
        else:
            m = smf.glm(formula, data=d, family=families[family]).fit()
            fits.append({"dv": dv, "n": int(m.nobs), "aic": m.aic, "deviance": m.deviance,
                         "pseudo_r2": 1 - m.llf / m.llnull if m.llnull else np.nan, "formula": formula})
        ci = m.conf_int()
        for t in m.params.index:
            row = {"dv": dv, "term": t.replace('Q("', "").replace('")', ""), "estimate": m.params[t],
                   "se": m.bse[t], "stat": m.tvalues[t], "p": m.pvalues[t],
                   "ci_low": ci.loc[t, 0], "ci_high": ci.loc[t, 1]}
            if family == "binomial":
                row["odds_ratio"] = np.exp(m.params[t])
            coefs.append(row)
    coef = pd.DataFrame(coefs)
    if len(dvs) > 1 and len(coef):
        coef["p_fdr"] = coef.groupby("term")["p"].transform(lambda p: fdr(p))
    return coef, pd.DataFrame(fits)


# ---- reproducibility ------------------------------------------------------------------------

ANALYSES = {
    "descriptives": lambda df, a: {"descriptives": descriptives(df, a["variables"], a.get("group"))},
    "ttest": lambda df, a: {"ttest": ttest_ind(df, a["dvs"], a["group"], a.get("equal_var", False))},
    "paired_ttest": lambda df, a: {"paired_ttest": ttest_paired(df, [tuple(p) for p in a["pairs"]])},
    "anova": lambda df, a: dict(zip(("anova", "posthoc"), anova_oneway(df, a["dvs"], a["group"], a.get("posthoc", True)))),
    "correlation": lambda df, a: {"correlation": correlation(df, a["xs"], a["ys"], a.get("method", "pearson"),
                                                             a.get("covariates"))},
    "glm": lambda df, a: dict(zip(("glm_coefficients", "glm_fit"), glm(
        df, a["dvs"], a["predictors"], a.get("covariates"), a.get("family", "gaussian"),
        [tuple(i) for i in a.get("interactions", [])], a.get("categorical"), a.get("standardize", False)))),
}


def prepare(df: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """Apply the spec's filters and ICV adjustment (the data each analysis actually sees)."""
    d = df
    for col, keep in (spec.get("filters") or {}).items():
        _require(d, [col])
        d = d[d[col].astype(str).isin([str(k) for k in keep])]
    if spec.get("icv_adjust"):
        ia = spec["icv_adjust"]
        d = icv_adjust(d, ia["cols"], ia["icv"], ia.get("method", "proportion"))
    return d


def run_spec(df: pd.DataFrame, spec: dict) -> dict[str, pd.DataFrame]:
    """spec = {"analysis": "ttest", "dvs": [...], "group": "group", "filters": {...},
               "icv_adjust": {"cols": [...], "icv": "EstimatedTotalIntraCranialVol", "method": "proportion"}}"""
    if spec.get("analysis") not in ANALYSES:
        raise AnalysisError(f"Unknown analysis '{spec.get('analysis')}'. Choose one of: {', '.join(ANALYSES)}.")
    return ANALYSES[spec["analysis"]](prepare(df, spec), spec)
