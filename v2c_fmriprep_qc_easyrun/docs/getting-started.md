# Getting started (first time)

This page takes you from nothing to your first processed subject. Follow it top to
bottom. Every command runs **LOCAL** — in the Terminal app on your own computer.
Other pages go into more detail where linked.

**What the pipeline does:** runs fMRIPrep on every subject of an MRI dataset (several
subjects side by side when your computer has room), then makes the ENIGMA quality-control (QC)
pictures and webpages and tables of brain measures. For each subject you get fMRIPrep's visual
QC report, processed brain images, FreeSurfer brain-surface reconstructions, and ENIGMA QC
pictures; all subjects' ENIGMA pictures are collected on a few webpages, and their FreeSurfer
volumes, thickness and areas in a few tables. The only manual step is looking at the QC.

---

## At a glance

| You need | Who does it |
|---|---|
| A computer | Mac or Linux, **16 GB RAM or more** (Docker Desktop must be allowed at least 10 GB of it), 8+ CPU cores. With 32 GB or more, 2 or more subjects run at once — the pipeline works this out itself. Tested on Apple Silicon Macs; Intel Macs not tested yet. |
| Disk space | ~7 GB for the fMRIPrep software, plus **~4 GB per subject** (outputs + temporary files). Leave extra room: temporary files can reach 10–50 GB per subject when functional scans are processed. |
| Time | ~20 min setup (plus download time), then **~4–5 hours per subject** for fMRIPrep and a few minutes per subject for ENIGMA QC. |
| A FreeSurfer license | **You** — free, by email — step 1. |
| MATLAB (R2022b or newer) | **You** — through your institution — step 2. |
| Your MRI data in BIDS format | **You** — step 3. |
| conda, Snakemake, Docker, fMRIPrep | **The setup command** installs or downloads them — step 5. (If Docker Desktop isn't installed yet, setup downloads and opens its installer; you click through it once.) |
| ENIGMA QC scripts | **Included** with the pipeline — nothing to do. |
| Settings (`projects/<name>/config.yaml`) | **The setup command** asks for your BIDS folder and license file and fills them in. |

**The one setup command:** `bash tools/setup.sh`
**Afterwards:** `./pipeline gui` (the step-by-step screen) — or `./pipeline run` in Terminal.

---

## Part A — Before setup (things only you can do)

**1. FreeSurfer license** — register at
<https://surfer.nmr.mgh.harvard.edu/registration.html>. You'll receive `license.txt` by
email. Save it somewhere permanent **outside** the pipeline folder (e.g. `~/licenses/license.txt`)
and don't share it.

**2. MATLAB** — runs the ENIGMA QC. Install **R2022b or newer** through your institution's
license (<https://www.mathworks.com/downloads/>) and tick the **Image Processing Toolbox**.
You won't need to open MATLAB; the pipeline finds it by itself. (Older versions also need
the Statistics and Machine Learning Toolbox.)

**3. Your MRI data in BIDS format** (Brain Imaging Data Structure — a standard way to name
and arrange MRI files). Minimum layout:

```
my_study/bids_project/                  ← setup will ask for this folder
├── dataset_description.json            required
├── sub-01/                             one folder per subject (letters/numbers only)
│   ├── ses-baseline/                   sessions are optional
│   │   ├── anat/
│   │   │   ├── sub-01_ses-baseline_T1w.nii.gz     T1-weighted scan (required)
│   │   │   └── sub-01_ses-baseline_T1w.json       its settings file
│   │   └── func/                       functional scans (optional; see note)
│   │       ├── sub-01_ses-baseline_task-rest_bold.nii.gz
│   │       └── sub-01_ses-baseline_task-rest_bold.json
└── sub-02/
    └── ...
```

- Every subject needs at least one **T1w** anatomical scan, with its `.json` file.
- The pipeline **only reads** your data. It writes results inside
  `bids_project/derivatives/` and nowhere else in the dataset.
- Subjects are found automatically from the `sub-*` folders — no subject list needed.
- Check your dataset with the BIDS Validator: open
  <https://bids-standard.github.io/bids-validator/> in Chrome and choose the folder
  (nothing is uploaded).
- Avoid spaces in folder names on the way to your data (ENIGMA QC can't handle them).

⚠ **Note:** with the default settings (`--anat-only`) only the anatomical T1w scans are
processed; functional (BOLD) scans are skipped. See [configuration.md](configuration.md#fmriprep).

More examples and common mistakes: [data-organization.md](data-organization.md).

**4. Put the pipeline folder somewhere** — anywhere you like, but **not** inside your
BIDS dataset.

---

## Part B — Run the setup (one command)

**5.** Open the **Terminal** app, go to the pipeline folder and run the setup:
```bash
cd /path/to/pipeline-folder      # tip: type "cd " and drag the folder into Terminal
bash tools/setup.sh
```

It goes through 7 steps and asks before installing or downloading anything (press
**Enter** for yes):

| Step | What it does |
|---|---|
| conda | Installs **Miniforge** (free conda, no admin password) if you have no conda |
| Snakemake | Creates the `snakemake` environment with the tested versions |
| Docker | Starts Docker Desktop — or, if it's not installed, downloads its installer and opens it |
| fMRIPrep | Downloads the fMRIPrep container (~7 GB) |
| MATLAB | Checks it is installed |
| Settings | Asks **where your BIDS folder is** and **where your `license.txt` is** (drag them into the Terminal window), then fills in `projects/<name>/config.yaml` |
| Check | Runs the requirements check and lists anything left to do |

- If it ends with **Still to do**, do those things (usually: finish installing Docker
  Desktop, or install MATLAB) and run `bash tools/setup.sh` again. It skips what is
  already done, so running it again is always safe.
- You never need `conda activate` for this pipeline: `./pipeline` finds conda, Snakemake,
  Docker and MATLAB by itself.
- Prefer to install things yourself, or setting up a cluster? See [installation.md](installation.md).

To change a setting later, edit `projects/<name>/config.yaml` in any text editor; every setting is
explained in [configuration.md](configuration.md).

---

## Part C — Run it

Open the **Terminal** app and go to the pipeline folder (no `conda activate` needed):
```bash
cd /path/to/pipeline-folder
```

### The easy way: the step-by-step screen

```bash
./pipeline gui
```
Your browser opens a screen that runs **on your computer only**. The first time it installs its
own software (about 1 GB, a few minutes). **Keep this Terminal window open** while you use it.
Follow its steps: **1. Setup check** → **2. Project** (open the project setup made, or start a
new one) → **3. Processing** (*Start processing*; it shows each subject's progress and the time
left) → **4. Review subjects** (ENIGMA pictures + fMRIPrep report; include or exclude each
subject). Processing keeps going if you close the screen; run `./pipeline gui` again to come
back. Steps 5–6 (clinical data, statistics) are described in [gui.md](gui.md).

### Or: Terminal commands

If you have more than one project, add `-p <name>` to each command (e.g. `./pipeline run -p MyStudy`).

**6. Dry run** — checks your setup and shows what would run, without running anything:
```bash
./pipeline dryrun
```
✓ Good: lines like `[resources] 2 subject(s) at once, …`, `[pipeline] 2 subject(s) selected:
sub-01, sub-02`, `[enigma_qc] MATLAB: ...`, and a table with one `fmriprep` job per subject plus
the `enigma_...` and `brain_stats` jobs.
✗ If you see `Configuration problems found — nothing was run` (or `ENIGMA QC configuration
problems`), it lists exactly what to fix in `projects/<name>/config.yaml`. Fix and repeat.

**7. Test on one subject** (~4–5 hours; replace `01` with one of your subject IDs):
```bash
./pipeline run --subjects 01
```
It starts in the background and says `Started (process …). It keeps going if you close this
window.` It keeps the Mac awake while it runs; keep the Mac **plugged in with the lid open**.
Check on it any time, from any Terminal window:
```bash
./pipeline status
```
`state: RUNNING` with the step it's on, `FINISHED OK`, or `STOPPED or FAILED` with what to do next.
To stop it: `./pipeline stop`.

**8. Look at the result.** When `./pipeline status` says `FINISHED OK`, open
`derivatives/fmriprep/sub-01.html` in a web browser and look over the brain mask, tissue
segmentation, and surface figures, then the ENIGMA webpages listed under "What you get" below
(or use the screen's **Review subjects** step).

**9. Run everyone:**
```bash
./pipeline run
```
This runs fMRIPrep, ENIGMA QC and the brain measures for every subject and finishes by building
the QC webpages. Subjects already finished are skipped automatically. **If a run stops** (crash,
power loss, `./pipeline stop`), run the same command again — it picks up where it left off and
clears what the interruption left behind. The rare exceptions print exactly what to type; see
[running.md → If a run was interrupted](running.md#if-a-run-was-interrupted).

**Then review the QC** — the one manual step: in the screen's **Review subjects** step, or open
the ENIGMA webpages and each subject's fMRIPrep report and record problems as described in
[stages/enigma-qc.md](stages/enigma-qc.md#reviewing-the-qc-manual).

**10. (Optional) Free disk space** once you've checked the reports:
```bash
./pipeline dryrun clean_work_all
./pipeline run clean_work_all
```
The first shows what would be deleted; the second deletes it. This only removes temporary files
of subjects that finished; your data and results are never touched.

---

## What you get

```
bids_project/derivatives/
├── fmriprep/                       ← output_dir
│   ├── sub-01.html                 QC report — open in a browser
│   ├── sub-01/                     processed images
│   └── sourcedata/freesurfer/      FreeSurfer reconstructions
├── enigma_qc/
│   ├── subcortical/
│   │   ├── ENIGMA_Subcortical_QC.html        ← ENIGMA QC webpages: open these
│   │   ├── ENIGMA_Hip_volume_QC.html  …      (one per structure)
│   │   └── sub-01/                           pictures shown on the pages
│   └── cortical/
│       ├── ENIGMA_Cortical_QC.html           ←
│       └── sub-01/
├── brain_stats/                    FreeSurfer measures, one row per subject (brain_stats_wide.csv = all in one)
├── qc/qc_decisions.tsv             your include/exclude decisions from the screen
└── work/                           temporary files (safe to clean after checking)

bids_project/derivatives/logs/fmriprep/sub-01.log   full processing log for each subject
bids_project/derivatives/logs/enigma_qc_*/          ENIGMA QC logs
```
To view the ENIGMA webpages on another computer, copy the whole `subcortical/` or
`cortical/` folder — the pages need the `sub-*` picture folders next to them.

## Command cheat sheet

All commands run in Terminal from the pipeline folder. With more than one project, add `-p <name>`.

| I want to… | Command |
|---|---|
| set up / check the computer (safe to rerun) | `bash tools/setup.sh` |
| use the step-by-step screen | `./pipeline gui` |
| check what's installed and running | `./pipeline doctor` |
| see what would run (runs nothing) | `./pipeline dryrun` |
| run one subject first | `./pipeline run --subjects 01` |
| run all subjects (fMRIPrep + ENIGMA QC + brain measures) | `./pipeline run` |
| is my run still going? | `./pipeline status` |
| stop the run | `./pipeline stop` |
| (re)build only the ENIGMA QC webpages | `./pipeline run enigma_qc` |
| watch a subject's progress | `tail -f /path/to/bids_project/derivatives/logs/fmriprep/sub-01.log` (Ctrl+C to stop watching) |
| delete temporary files | `./pipeline run clean_work_all` |
| list or create projects | `./pipeline projects` · `./pipeline new-project <name>` |

Plain Snakemake commands still work too; see [running.md](running.md).

## If something goes wrong

1. Read the message — the pipeline says what went wrong and what to do.
2. Run `./pipeline status`: it names the log to read and what to do next.
3. Look at the end of `derivatives/logs/fmriprep/sub-<ID>.log`.
4. Find the message in [troubleshooting.md](troubleshooting.md).
