# BIDS Converter Integration — Agent Handoff

## Working project folder

`/Users/caponte2/Documents/ABBY_FMRIPREP`

This folder contains:

- `v2c_fmriprep_qc_easyrun/` — the working, bug-fixed v2c pipeline to modify
- `bids_pipeline/` — the existing dcm2bids converter files
- Protocol document: `/Users/caponte2/Desktop/MRI_T1w-preprocessing_Final.docx`

## Key locations

- Pipeline: `/Users/caponte2/Documents/ABBY_FMRIPREP/v2c_fmriprep_qc_easyrun`
- Converter: `/Users/caponte2/Documents/ABBY_FMRIPREP/bids_pipeline`
- Existing GUI: `http://127.0.0.1:8503` when launched from the pipeline folder

## Converter files

- `bids_pipeline/dcm2bids_MoonFlower_parallel-20250702b.py`
- `bids_pipeline/config.json`
- `bids_pipeline/environment.yaml`

## Task

Integrate the existing dcm2bids workflow into the v2c pipeline as an optional first processing stage. Existing BIDS projects must continue to work unchanged.

The converter supports:

- MoonReward and FlowerThreat sessions
- T1w anatomical images
- Rest, reward, and threat BOLD runs
- Fieldmaps
- Parallel subject conversion
- Fieldmap relabeling and `IntendedFor` metadata updates

The converter currently has hard-coded source/output/config paths, fixed 4-worker parallelism, and does not validate subprocess exit codes or the final BIDS output.

## Important files to inspect

- `v2c_fmriprep_qc_easyrun/CHANGELOG.md`
- `v2c_fmriprep_qc_easyrun/pipeline`
- `v2c_fmriprep_qc_easyrun/gui/app.py`
- `v2c_fmriprep_qc_easyrun/gui/pipeline_api.py`
- `v2c_fmriprep_qc_easyrun/config/schema.yaml`
- `v2c_fmriprep_qc_easyrun/projects/Test/config.yaml`
- `v2c_fmriprep_qc_easyrun/workflow/rules/common.smk`
- `v2c_fmriprep_qc_easyrun/workflow/rules/preproc.smk`

## Required implementation

1. Replace hard-coded converter paths with project configuration.
2. Add raw data source paths and BIDS output settings to project configuration.
3. Add subject/session selection for Moon and Flower source folders.
4. Run conversion for selected subjects.
5. Preserve the existing fieldmap relabeling and `IntendedFor` logic.
6. Capture subprocess output, exit codes, and per-subject success/failure.
7. Run BIDS validation after conversion.
8. Prevent fMRIPrep from starting when conversion or validation fails.
9. Add an optional GUI conversion step before the existing Processing step.
10. Keep existing BIDS-only projects fully supported with a conversion skip option.

## Constraints

- Do not modify raw DICOM source data.
- Preserve existing project and derivatives ownership rules.
- Preserve fMRIPrep, ENIGMA QC, brain stats, and clinical-analysis features.
- Start with one Moon subject and one Flower subject for testing.
- The protocol is the source of the current workflow, while `config.json` is the source of sequence mappings.

## Verification

- Python files compile successfully.
- One Moon subject converts successfully.
- One Flower subject converts successfully.
- Fieldmap names and `IntendedFor` values are correct.
- BIDS validation passes.
- Existing valid-BIDS project mode bypasses conversion successfully.
- A fMRIPrep dry run sees the generated dataset correctly.
- A participant run works after successful conversion.
