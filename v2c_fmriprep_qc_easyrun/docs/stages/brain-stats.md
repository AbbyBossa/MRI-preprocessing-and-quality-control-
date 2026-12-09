# Stage: brain measures (FreeSurfer stats tables)

**Rule:** `brain_stats` in `workflow/rules/brain_stats.smk`
**Script:** `workflow/scripts/extract_fs_stats.py`
**Added in:** v2c_fmriprep_qc_easyrun

## What it does

After fMRIPrep has run FreeSurfer for the subjects, this stage collects every subject's
brain measures into spreadsheet-ready tables (CSV), **one row per subject**:

- **Subcortical volumes** (`aseg`): hippocampus, amygdala, thalamus, caudate, putamen, pallidum,
  accumbens, ventricles, … plus whole-brain measures, including **intracranial volume**
  (`EstimatedTotalIntraCranialVol`, eTIV/ICV).
- **Cortical measures** (`aparc`, Desikan-Killiany atlas, 34 regions per hemisphere), **both
  hemispheres, all 8 measures**: surface area, gray-matter volume, average thickness,
  thickness SD, mean curvature, Gaussian curvature, folding index, curvature index. The area
  and thickness tables also include the hemisphere totals (`WhiteSurfArea`, `MeanThickness`).

The tables are **the same as the lab's protocol** (`asegstats2table --meas volume --delimiter comma`
and `aparcstats2table --hemi lh|rh --meas <measure> --delimiter comma`): same columns, same order,
same values (tested: 17 of 17 tables byte-identical to FreeSurfer 7.4.1's output for the pilot
subjects). It needs **no FreeSurfer installation and no setup** and takes seconds; it reads the
FreeSurfer files directly.

## Why it's included

These are the brain measures used in the statistics. Doing it in the pipeline replaces the manual
protocol steps (set up FreeSurfer, make a subject list, run the two tools for each hemisphere and
measure, move the files) and makes sure every subject that finished fMRIPrep is included.

## Inputs

From fMRIPrep's FreeSurfer output (`<output_root>/fmriprep/sourcedata/freesurfer/sub-<ID>/stats/`):
`aseg.stats`, `lh.aparc.stats`, `rh.aparc.stats` (and the files of any extra atlas you choose).
The stage runs once fMRIPrep has finished for every selected subject.

## Outputs and where they go

`<output_root>/brain_stats/` (default `<bids_dir>/derivatives/brain_stats/`):

| File | Contents |
|---|---|
| `aseg_volumes.csv` | volumes + global measures incl. ICV; first column `Measure:volume` = subject (`sub-13`) |
| `lh_aparc_area.csv`, `rh_aparc_thickness.csv`, … (16 files) | one table per hemisphere and measure; columns like `lh_bankssts_thickness` |
| `brain_stats_wide.csv` | **everything above on one row per subject** (column `subject_id`); this is what the clinical statistics step reads |
| `extraction_report.csv` | for each subject, how many of the expected stats files were found and which were missing |

Log: `<output_root>/logs/brain_stats/extract.log`.

**All selected subjects are included.** Subjects that fail QC are left out later, in the clinical
statistics step, so the decision stays visible there and can be changed without re-extracting.

**ICV is not divided out.** It's a column; how to adjust for head size (as a covariate,
which is usually preferred, or as volume ÷ ICV) is chosen in the statistics step. Cortical
thickness is usually *not* adjusted for ICV; volumes and surface area usually are.

## Settings

In the project config (`projects/<name>/config.yaml`), section `brain_stats`; see
[configuration.md](../configuration.md#brain-measures):
- `enabled` (default `true`)
- `parcellations`: `[aparc]` by default; also `aparc.DKTatlas`, `aparc.a2009s`. Extra atlases get
  their own tables (`lh_aparc.DKTatlas_thickness.csv`, …) and columns named
  `lh_aparc_DKTatlas_<region>_<measure>` in the combined table.

## Running it

It's part of the normal run (`./pipeline run`). On its own:
```bash
./pipeline run brain_stats
```

## How it connects

Runs after [fMRIPrep](fmriprep.md) (uses its FreeSurfer output); its combined table feeds the
clinical statistics step. Independent of [ENIGMA QC](enigma-qc.md), whose visual review produces
the Pass/Fail decisions used there.

## Common errors

- **"FreeSurfer stats files are missing, so no tables were made"**: a subject that finished
  fMRIPrep has no `aseg.stats`/`aparc.stats`, usually because FreeSurfer failed or stopped
  early for that subject. The message and `brain_stats/extraction_report.csv` name the files.
  Check that subject's fMRIPrep report and log. Unlike the protocol's `--skip`, the subject is never
  left out silently. See [troubleshooting.md](../troubleshooting.md#freesurfer-stats-files-are-missing).
- **"... has different regions/structures than the other subjects"**: subjects processed with
  different FreeSurfer versions or atlases can't share one table. Process them the same way.
