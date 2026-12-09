# Stage: fMRIPrep preprocessing

**Rule:** `fmriprep` in `workflow/rules/preproc.smk`
**Script:** `workflow/scripts/fmriprep_general_v2.sh`

## What it does

For each subject, runs fMRIPrep in a container. With the current settings
(`--anat-only`), this means for the T1-weighted anatomical scans:
- combines repeated T1w runs into one average image;
- removes the skull and segments grey matter, white matter, and fluid;
- runs FreeSurfer to reconstruct the brain surfaces;
- aligns the brain to the `fsaverage` surface template;
- writes a visual QC report.

Functional (BOLD) scans are **not** processed while `--anat-only` is set.

## Why it's included

fMRIPrep is a standard, well-validated preprocessing tool. Its outputs (and the FreeSurfer
reconstruction) are the starting point for the structural and connectivity stages
planned for this pipeline.

## Required software

Docker Desktop (local) or Apptainer (cluster), the fMRIPrep 25.1.1 container, and a
FreeSurfer license — see [installation.md](../installation.md).

## Inputs

- `<bids_dir>/sub-<ID>/` — all of the subject's sessions (read-only)
- FreeSurfer license (`freesurfer_license`)

## Outputs and where they go

| Path | What |
|---|---|
| `<output_dir>/sub-<ID>.html` | QC report; also Snakemake's marker that the subject is finished |
| `<output_dir>/sub-<ID>/` | processed images, transforms, and (if BOLD is processed) confounds |
| `<output_dir>/sourcedata/freesurfer/sub-<ID>/` | FreeSurfer reconstruction |
| `<work_root>/sub-<ID>/` | temporary files; keep until the report looks good, then [clean up](../running.md#5-clean-up-temporary-files-optional) |
| `derivatives/logs/fmriprep/sub-<ID>.log` | full fMRIPrep output, including error messages |

## Settings

`fmriprep.*` in `projects/<name>/config.yaml` — see [configuration.md](../configuration.md#fmriprep).
CPUs (`threads`) and memory (`mem_mb`) are given both to Snakemake (for scheduling) and to
fMRIPrep itself (`--nprocs`, `--mem-mb`), so they always agree.

## How it connects

First stage. Takes raw BIDS data; later stages (FreeSurfer measures, CONN connectivity,
ENIGMA QC) will read from `<output_dir>`. The optional `clean_work` step removes this
stage's temporary files.

## Running it by hand (debugging)

To see the exact container command for one subject without running it (LOCAL):
```bash
bash workflow/scripts/fmriprep_general_v2.sh --print-only \
  --engine docker --version 25.1.1 --platform linux/amd64 \
  --license /path/to/license.txt --bids /path/to/bids_project \
  --out /path/to/bids_project/derivatives/fmriprep \
  --work /path/to/bids_project/derivatives/work/fmriprep/sub-13 \
  --participant 13 --nprocs 8 --mem-mb 16000 --output-spaces fsaverage \
  -- --ignore slicetiming --anat-only
```

## Common errors

See [troubleshooting.md](../troubleshooting.md): missing license, "input device is not a
TTY", exit code 137 (out of memory), full disk, slow runs on Apple Silicon.
