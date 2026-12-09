# Stage: clinical statistics (point-and-click)

**Command:** `./pipeline gui`, steps 5–6 (see [gui.md](../gui.md))
**Code:** `gui/` (`app.py` screen, `workbook.py` reading/merging, `stats_engine.py` statistics,
`results.py` saving/figures, `run_analysis.py` repeat a saved analysis)
**Added in:** v2c_fmriprep_qc_easyrun

## What it does

Opens a screen in your web browser, **on this computer only** (address `127.0.0.1`; nothing is
sent anywhere), where you:

1. **Load your clinical workbook** (Excel; tabs Clinical Data and Clinical Assessments, template below); its format is
   checked (step 5).
2. See the **merge report**: how many subjects are in the analysis, and who was left out and why
   (excluded in review, not reviewed yet, clinical data but no brain measures, brain measures but no clinical data),
   plus warnings such as scores outside an assessment's min–max.
3. **Choose an analysis** and **pick variables from your own columns**:

| Analysis | You pick | You get |
|---|---|---|
| Descriptives | variables; optional group | n, mean, SD, median, range, missing, Shapiro-Wilk p; counts and % for categories |
| t-test (2 groups) | a 2-level group; outcomes | Welch's t (Student's optional), group means/SDs, df, p, Cohen's d, Levene p |
| Paired t-test | two columns (e.g. time 1, time 2) | t, df, p, Cohen's d_z |
| One-way ANOVA | a group (2+ levels); outcomes | F, df, p, η², Levene p, Kruskal-Wallis p, Tukey post hoc |
| Correlation | X and Y variables; optional covariates | Pearson or Spearman r, n, p; partial r with covariates |
| GLM / regression | outcome(s), predictors, covariates (e.g. age, sex, ICV) | coefficients, SE, 95% CI, p; R² (linear), odds ratios (logistic) |

   Clinical variables can be added a whole **domain** at a time (e.g. all depression measures and
   their severities). Brain measures are picked by type: **subcortical volumes**, or a
   **cortical measure** (thickness, area, volume, …) → hemisphere(s) → regions (empty = all).
4. **Run**: tables and figures (box plots by group, scatter plots with fit line, coefficient plots)
   appear, and everything is saved.

When several outcomes are tested, a **false discovery rate** column (`p_fdr`, Benjamini-Hochberg)
is added next to the raw p. Missing values are dropped per analysis and the **n actually used**
is shown. Inputs that don't fit (e.g. a 3-group variable for a t-test, text where numbers are needed)
get a plain message, never a crash.

## The rules it applies (agreed with the lab)

- **One row per subject.** The ID column holds the BIDS subject number, with or without `sub-`
  (`13`, `sub-13`, `013` all match `sub-13`'s brain measures). Each ID may appear only once.
- **QC is one include/exclude decision per subject**, made in the screen's review step (step 4).
  **Exclude = left out.** Subjects not reviewed yet are **left out too** unless you tick
  "Include subjects that haven't been reviewed yet".
- **Severity** for every assessment listed in the Assessments tab:
  `<assessment>_severity = (score − min_score) / (max_score − min_score)` (0 = minimum, 1 = maximum).
  The clinical-data column must be named **exactly** like the assessment. A score outside min–max is
  reported and its severity left empty (likely a data-entry error).
- **Head size (ICV)** is never divided out silently. For brain volume outcomes you choose: no
  adjustment, volume ÷ ICV, or the residual method; in a GLM, ICV as a covariate is usually preferred
  (it's suggested automatically). Thickness is normally not adjusted.
- The workbook is only read, never changed.

## Inputs

- The clinical workbook: `clinical.workbook` in the project config, or uploaded in the screen.
  Template and columns: [templates.md](../templates.md#clinical_workbookxlsx--clinical-data-qc-and-assessments).
- `<output_root>/brain_stats/brain_stats_wide.csv` from the [brain measures](brain-stats.md) stage.

## Outputs and where they go

Every analysis: `<output_root>/results/clinical/<date_time>_<analysis>/`

| File | Contents |
|---|---|
| `spec.json` | everything you chose (analysis, variables, options, workbook, QC settings) |
| `analysis_dataset.csv` | the data the analysis used (subject + the columns it needed) |
| `merge_report.txt` | who was in / left out, and why |
| `<table>.csv`, `results.xlsx` | the result tables (one Excel tab each) |
| `figure_*.png` | the figures |

**Repeat any analysis exactly**, without the screen:
```bash
.envs/clinical_gui/bin/python gui/run_analysis.py <that folder>/spec.json --check
```
It recomputes the tables from the saved data and says whether they're identical (they are: the
analysis itself always runs on that saved file).

## Required software

Nothing to install: `./pipeline gui` creates its own environment the first time
(`.envs/clinical_gui/` in the pipeline folder, ~1 GB, a few minutes, from
`workflow/envs/clinical_gui.yaml`: pandas, scipy, statsmodels, matplotlib, openpyxl, streamlit).
See [installation.md](../installation.md#9-clinical-statistics-screen--automatic).

## How it connects

Uses the [brain measures](brain-stats.md) table and your QC decisions from reviewing the
[ENIGMA QC](enigma-qc.md) pages and fMRIPrep reports. It's interactive, so it's not part of
`./pipeline run`; open it whenever the brain measures are ready.

## Common errors

See [troubleshooting.md](../troubleshooting.md#clinical-statistics-screen): IDs appearing twice,
an assessment without a matching column, no subjects left after merging, an analysis refused.
