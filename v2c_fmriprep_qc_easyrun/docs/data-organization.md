# Data organization

## Input: a BIDS dataset

The pipeline reads a BIDS dataset and **never changes it** — the only folder it writes
inside the dataset is `derivatives/`.

Rules:
- The dataset root contains `dataset_description.json`.
- Each subject has a folder named `sub-<ID>` directly in the root. `<ID>` uses only
  letters and numbers (`sub-13`, `sub-P01`; not `sub-13_a`).
- Sessions are optional. If used, each is a `ses-<name>` folder inside the subject.
- Anatomical scans go in `anat/`, functional scans in `func/`, each image (`.nii.gz`)
  with a matching `.json` sidecar.

### Worked example: 2 subjects, one with sessions, one without

```
bids_project/                               ← bids_dir
├── dataset_description.json                (required)
├── participants.tsv
├── README
├── sub-13/                                 subject WITH a session
│   └── ses-moon/
│       ├── anat/
│       │   ├── sub-13_ses-moon_run-01_T1w.nii.gz
│       │   ├── sub-13_ses-moon_run-01_T1w.json
│       │   ├── sub-13_ses-moon_run-02_T1w.nii.gz
│       │   └── sub-13_ses-moon_run-02_T1w.json
│       └── func/
│           ├── sub-13_ses-moon_task-rest_bold.nii.gz
│           └── sub-13_ses-moon_task-rest_bold.json
├── sub-25/                                 subject WITHOUT sessions
│   ├── anat/
│   │   ├── sub-25_T1w.nii.gz
│   │   └── sub-25_T1w.json
│   └── func/
│       ├── sub-25_task-rest_bold.nii.gz
│       └── sub-25_task-rest_bold.json
├── code/, sourcedata/                      (ignored by the pipeline)
└── derivatives/                            ← the ONLY place the pipeline writes
    ├── fmriprep/                           ← output_dir
    │   ├── dataset_description.json
    │   ├── sub-13.html                     QC report — open in a web browser
    │   ├── sub-13/                         processed images, transforms, confounds
    │   ├── sub-25.html
    │   ├── sub-25/
    │   ├── sourcedata/freesurfer/          FreeSurfer surface reconstructions
    │   │   ├── fsaverage/                  template (ignored by ENIGMA QC)
    │   │   └── sub-13/mri/orig_nu.mgz, aparc+aseg.mgz   ← ENIGMA QC inputs
    │   └── logs/                           fMRIPrep's own citation/boilerplate files
    ├── enigma_qc/                          ← enigma_qc.qc_dir
    │   ├── subcortical/
    │   │   ├── ENIGMA_Subcortical_QC.html  webpage — open in a browser
    │   │   ├── ENIGMA_Thal_volume_QC.html … ENIGMA_NAcc_volume_QC.html
    │   │   ├── sub-13/                     150 pictures used by the pages
    │   │   └── sub-25/
    │   └── cortical/
    │       ├── ENIGMA_Cortical_QC.html     webpage — open in a browser
    │       ├── sub-13/                     32 pictures used by the page
    │       └── sub-25/
    ├── work/fmriprep/                      ← temporary files (safe to clean)
    ├── logs/                               ← pipeline logs (see below)
    └── .pipeline_owner                     which pipeline folder + project writes here
        ├── sub-13/
        └── sub-25/
```

fMRIPrep processes all of a subject's sessions in one job, so there is one report per subject.

Pipeline logs live **with the results**, in `<output_root>/logs/` (default
`<bids_dir>/derivatives/logs/`), so each project keeps its own (v2c and later):
```
derivatives/logs/fmriprep/sub-13.log                  full fMRIPrep output for sub-13
derivatives/logs/enigma_qc/matlab_check.txt           MATLAB version and where ENIGMA functions were found
derivatives/logs/enigma_qc_subcortical/sub-13.log     MATLAB output for sub-13's subcortical QC
derivatives/logs/enigma_qc_cortical/sub-13.log        MATLAB output for sub-13's cortical QC
derivatives/logs/enigma_qc_<module>/webpage.log       webpage building
derivatives/logs/clean_work/sub-13.log                what cleanup deleted (if you ran it)
```

## Validate your dataset

The **BIDS Validator** checks names and required files. Easiest: open
<https://bids-standard.github.io/bids-validator/> in Chrome and choose your dataset
folder (files are checked in your browser, not uploaded). fMRIPrep also validates the
dataset itself at the start of each run.

## Common mistakes

- **Subject folder not at the top level** (e.g. `bids_project/data/sub-13`): the pipeline
  finds no subjects. Folders must sit directly in `bids_dir`.
- **`participants.tsv` doesn't match the folders**: the pipeline uses the folders, so it
  still runs, but fix the table for your records. (In the pilot dataset the table lists
  sub-01…03 while the folders are sub-13/25/33/39.)
- **Spaces or extra characters in file names**: BIDS names contain no spaces.
- **Missing `.json` sidecars**: fMRIPrep needs scan parameters from them.
