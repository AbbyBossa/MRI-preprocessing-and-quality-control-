# Stage: ENIGMA structural QC

**Rules:** `enigma_qc_check`, `enigma_subcortical_pngs`, `enigma_cortical_pngs`,
`enigma_subcortical_webpage`, `enigma_cortical_webpage` in `workflow/rules/enigma_qc.smk`
**Scripts:** `workflow/scripts/run_enigma_qc.m`, `enigma_qc_check.m`, `make_enigma_webpage.sh`
**Added in:** v2_fmriprep_qc

## What it does

After fMRIPrep has run FreeSurfer for a subject, this stage uses the ENIGMA consortium's
QC scripts to draw the FreeSurfer segmentation on top of the brain scan, and collects
the pictures into **webpages** you open in a browser:

| Module | What you check | Images per subject | Webpages |
|---|---|---|---|
| **Subcortical** | outlines of 7 deep-brain structures: thalamus, caudate, putamen, pallidum, hippocampus, amygdala, nucleus accumbens | 150 | `ENIGMA_Subcortical_QC.html` (overview) + one per structure: `ENIGMA_Thal_volume_QC.html`, `…Caud…`, `…Put…`, `…Pall…`, `…Hip…`, `…Amyg…`, `…NAcc…` |
| **Cortical** (ENIGMA Cortical QC 2.0) | the colored cortex regions (parcellation) | 32 | `ENIGMA_Cortical_QC.html` |

Everything runs automatically. **The only manual part is looking at the webpages and
recording your judgment** (see "Reviewing the QC" below).

## Why it's included

FreeSurfer sometimes mislabels structures (e.g. hippocampus leaking into neighboring
tissue, cortex regions in the wrong place). These errors change the measurements used in
later analyses, so every subject is checked by eye using the standard ENIGMA procedure.

## Required software

- **MATLAB R2022b or newer** with the **Image Processing Toolbox** (the toolbox is needed for
  cortical QC only). See [installation.md](../installation.md#6-matlab-enigma-qc).
- **ENIGMA QC scripts** — **included** in `required_tools/enigma_qc/` (the lab's tested
  versions; see its README for origin and licenses). Used as-is; never changed.

Check both with `python tools/check_requirements.py`.

## Inputs

From fMRIPrep's FreeSurfer output (`<output_dir>/sourcedata/freesurfer/sub-<ID>/`):
- `mri/orig_nu.mgz` — the T1 brain scan (intensity-normalized, as used by the ENIGMA
  FreeSurfer wrapper)
- `mri/aparc+aseg.mgz` — FreeSurfer's labels

QC starts automatically once a subject's fMRIPrep report exists.

## Outputs and where they go

Default location: next to the fMRIPrep output, in `derivatives/enigma_qc/` (setting
`enigma_qc.qc_dir`).

```
derivatives/enigma_qc/
├── subcortical/
│   ├── ENIGMA_Subcortical_QC.html        ← open this
│   ├── ENIGMA_Thal_volume_QC.html  …  ENIGMA_NAcc_volume_QC.html
│   ├── sub-13/                           the images the pages show
│   └── sub-25/
└── cortical/
    ├── ENIGMA_Cortical_QC.html           ← open this
    ├── sub-13/
    └── sub-25/
```
Exact image names inside each `sub-<ID>/` folder (each also exists as a smaller
`…_70_…` version used as the webpage thumbnail, e.g. `Hip_Coronal_70_50.png`):
- subcortical (150): `Subcortical_set_{Axial,Coronal,Sagittal}_{20,40,60,80}.png` and
  `{Thal,Caud,Put,Pall,Hip,Amyg,NAcc}_{Axial,Coronal,Sagittal}_{25,50,75}.png`
- cortical (32): `Cortical_set_{Axial,Coronal}_{10,20,40,50,60,80,85,90}.png`

Logs: `derivatives/logs/enigma_qc_subcortical/sub-<ID>.log`, `derivatives/logs/enigma_qc_cortical/sub-<ID>.log`,
`derivatives/logs/enigma_qc_<module>/webpage.log`, and `derivatives/logs/enigma_qc/matlab_check.txt` (MATLAB
version and where each ENIGMA function was found).

⚠ The webpages show images from the `sub-*/` folders beside them. To view the QC on another
computer, copy the **whole** `subcortical/` or `cortical/` folder, not just the `.html` file.

## How it runs (what the pipeline does for you)

| Old manual step (lab protocol) | What the pipeline does instead |
|---|---|
| Find and download the ENIGMA scripts (Box / ENIGMA website) | Bundled in `required_tools/enigma_qc/` |
| Edit paths in MATLAB code / personal `.sh` copies | Paths come from `projects/<name>/config.yaml` and are passed to the ENIGMA functions as arguments |
| Add the ENIGMA folder to MATLAB's path | Added automatically for each run only (your MATLAB setup isn't changed) |
| Open MATLAB and paste the loop | MATLAB runs in the background (`matlab -batch`), one job per subject and module |
| Loop hides failed subjects (`try` without `catch`) | A failed subject fails its job with the reason in its log |
| `chmod 777` / `sed -i` on the webpage script | A temporary copy with Windows line endings removed is run; the original is untouched |
| Run the webpage script by hand | Runs automatically once all subjects' images exist |

Before any subject runs, `enigma_qc_check` starts MATLAB once and confirms the ENIGMA
functions and the Image Processing Toolbox are available.

## Settings

`enigma_qc.*` in `projects/<name>/config.yaml` — see [configuration.md](../configuration.md#enigma-qc).
Nothing must be set: `enabled: true` is already in the template, the scripts are bundled, and
MATLAB and the FreeSurfer folder are found automatically. The FreeSurfer folder path must not
contain spaces (the ENIGMA `load_mgh.m` can't handle them; startup checks this).

## Reviewing the QC (manual)

1. Open `ENIGMA_Subcortical_QC.html` and `ENIGMA_Cortical_QC.html` in a web browser.
   Each subject is a row of pictures; click one to see it larger.
2. Subcortical: use the per-structure pages to check each structure's outline follows the
   anatomy. Cortical: compare against the *ENIGMA Cortical QC 2.0* guide
   (lab copy: `Box/ZVR LAB/MRI Pre-processing/cortical_QC_2.0_ENIGMA_ANX_compressed.pdf`).
3. Also review each subject's fMRIPrep report (`<output_dir>/sub-<ID>.html`): brain mask,
   tissue segmentation, and surface reconstruction.
4. Record problems in the REDCap *MRI Data Verification* form, and raise unclear cases in
   lab meeting. Fixing FreeSurfer (re-running parts of recon-all or manual edits) is a
   separate, expert step.

## How it connects

Runs after [fMRIPrep](fmriprep.md) (uses its FreeSurfer output). Part of the default run
(`snakemake --profile profiles/local --configfile projects/<name>/config.yaml`) whenever `enigma_qc.scripts_dirs` is set.

## Not included (and why)

- **External-surface cortical QC** (step 5 of the ENIGMA FreeSurfer wrapper): needs
  `FS_external_QC.m`, which isn't in the lab's ENIGMA script folders.
- **Volume outlier check** (`mkIQIrange.sh`): needs `SummaryStats.txt` from an ENIGMA R
  script that isn't available.
- **Measure extraction** (volume/thickness tables, wrapper steps 1–2): planned for a later version.

## Common errors

See [troubleshooting.md](../troubleshooting.md#enigma-qc): MATLAB not found, ENIGMA
function not found, Image Processing Toolbox missing, missing FreeSurfer files, webpage
with no images.
