# fMRIPrep + ENIGMA QC pipeline — overview

This pipeline takes MRI data organized in **BIDS** format, runs **fMRIPrep** on every
subject, one after another, and then makes **ENIGMA quality-control webpages** from the
results, keeping a log for each step.

- **BIDS** (Brain Imaging Data Structure) is a standard way to name and arrange MRI files
  in folders. See [data-organization.md](data-organization.md).
- **fMRIPrep** is a widely used tool that cleans and aligns MRI scans (skull removal,
  tissue segmentation, FreeSurfer surface reconstruction, and optionally functional-scan
  preprocessing). It produces a visual quality-control (QC) report per subject.
- **Snakemake** is the "workflow manager": it works out which subjects still need
  processing, runs them, and skips ones that are already done.
- **Docker** (on your own computer) or **Apptainer** (on the cluster) are "container"
  programs: they run fMRIPrep inside a pre-built package, so you don't install fMRIPrep
  and its dozens of dependencies yourself.
- **ENIGMA QC** uses the ENIGMA consortium's MATLAB scripts to draw FreeSurfer's labels
  on each brain, so a person can check them by eye on a few webpages.

## Stage map

```
BIDS dataset (read-only)
      │
      ▼
 [fmriprep]  one job per subject ──► derivatives/fmriprep/sub-<ID>.html  (QC report)
      │                              derivatives/fmriprep/sub-<ID>/       (processed data)
      │                              derivatives/fmriprep/sourcedata/freesurfer/sub-<ID>/
      │                              derivatives/work/fmriprep/sub-<ID>/  (temporary files)
      ▼
 [enigma_qc]  MATLAB images per subject, then webpages for everyone
      │                              derivatives/enigma_qc/subcortical/ENIGMA_Subcortical_QC.html (+7)
      │                              derivatives/enigma_qc/cortical/ENIGMA_Cortical_QC.html
      ▼
 [brain_stats]  FreeSurfer volumes (incl. ICV) + cortical measures, one row per subject
      │                              derivatives/brain_stats/brain_stats_wide.csv (+ protocol-style tables)
      ▼
 you: review the webpages and reports; record Pass/Fail in the workbook's QC tab
      │
      ▼
 [./pipeline gui]  clinical workbook + brain measures -> descriptives, t-tests, ANOVA,
                   correlations, GLMs        derivatives/results/clinical/<date>_<analysis>/

 [clean_work]  optional, only when you ask ──► deletes fMRIPrep's temporary files
```

| Stage | Page |
|---|---|
| fMRIPrep preprocessing | [stages/fmriprep.md](stages/fmriprep.md) |
| ENIGMA structural QC | [stages/enigma-qc.md](stages/enigma-qc.md) |
| Brain measures (FreeSurfer stats tables) | [stages/brain-stats.md](stages/brain-stats.md) |
| Clinical statistics (point-and-click, `./pipeline gui`) | [stages/clinical-stats.md](stages/clinical-stats.md) |

## Where to start

**Easiest: the step-by-step screen, [gui.md](gui.md)** (`./pipeline gui`). **First time on a computer? Follow [getting-started.md](getting-started.md)** — everything you need,
start to finish, on one page. The pages below go into more detail.

1. [installation.md](installation.md) — install the software (once).
2. [data-organization.md](data-organization.md) — check your data is laid out correctly.
3. [configuration.md](configuration.md) — edit `projects/<name>/config.yaml`.
4. [running.md](running.md) — dry run, test subject, full run, cleanup.
5. [troubleshooting.md](troubleshooting.md) — when something goes wrong.

Templates you fill in are described in [templates.md](templates.md).
