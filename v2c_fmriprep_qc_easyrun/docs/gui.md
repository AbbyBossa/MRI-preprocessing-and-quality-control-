# The step-by-step screen (`./pipeline gui`)

The easiest way to use the pipeline: one screen in your web browser that takes you through
everything, one step at a time, with **Back** and **Next**. It runs **on your own computer only**
(address `http://127.0.0.1:8501`); nothing is sent anywhere.

```bash
# LOCAL, in Terminal, from the pipeline folder (no "conda activate" needed)
./pipeline gui
```
The first time, it installs its own software (about 1 GB, a few minutes). Then your browser opens
the screen. **Keep that Terminal window open** while you use the screen; press Ctrl+C there to close
it. Processing started from the screen **keeps going** if you close the screen or the browser.

Before the very first use on a computer, run the setup once: `bash tools/setup.sh`
([getting-started.md](getting-started.md)).

## The six steps

| Step | What you do | Next is possible when |
|---|---|---|
| **1. Setup check** | See whether everything is installed and running: Snakemake, Docker Desktop (and how much memory it may use), the fMRIPrep software, MATLAB, free disk space. Each problem says **what to do**; some have a button (*Open Docker Desktop*, *Download fMRIPrep now*, *Open MATLAB*). Press **Check again** after fixing. | every ❌ item is fixed (⚠️ items are optional or can wait) |
| **2. Project** | **Open an existing project**, or **start a new one**: give it a name, choose your **BIDS project folder** (*Choose folder…* opens the Mac's normal folder window, or drag the folder into the box) and your FreeSurfer **license.txt**. The folder is checked right away and its subjects are listed. Your data is only read, never copied or changed; results go to `<BIDS folder>/derivatives/`. | a project is open |
| **3. Processing** | **Start processing**: fMRIPrep (with FreeSurfer), then the ENIGMA QC pictures and the brain-measure tables, for every subject, one after another. The page shows a table (done / running / waiting / failed per subject), how many are left and an **estimated time left** (from how long finished subjects took on this computer; about 4.5 h per subject on an Apple Silicon Mac). It updates every 30 seconds. **Stop the run** stops it; starting again continues where it stopped. | always (review subjects while others run) |
| **4. Review subjects** | For each finished subject: its **ENIGMA QC pictures** and its **fMRIPrep report** (*Open fMRIPrep report in the browser*, or show it on the page). Decide **Yes, include** or **No, exclude**, add a note, **Save decision**. Your name/initials are saved with it. Decisions can be changed any time. | always |
| **5. Clinical data** | Download the **template** (or see where it is), fill it in, then choose or upload your workbook. Its format is checked: required columns, IDs matching the BIDS subjects, assessment names matching between tabs, scores within min–max. Problems are listed exactly (tab, row, column). | the workbook has no problems (warnings are OK) |
| **6. Analysis** | See who is in the analysis (included in step 4, with clinical data and brain measures), choose an analysis and variables, run. Results are saved and can be repeated exactly. See [stages/clinical-stats.md](stages/clinical-stats.md). | — |

The sidebar shows the steps; you can jump back to any earlier one. The open project is remembered
if you reload the page.

## Where things are saved (per project)

| What | Where |
|---|---|
| Project settings | `projects/<name>/config.yaml` in the pipeline folder |
| fMRIPrep, ENIGMA QC, brain measures, logs | `<BIDS folder>/derivatives/` (`fmriprep/`, `enigma_qc/`, `brain_stats/`, `logs/`) |
| Your include/exclude decisions | `<BIDS folder>/derivatives/qc/qc_decisions.tsv` (subject, decision, reviewer, date, note) |
| Analyses | `<BIDS folder>/derivatives/results/clinical/<date_time>_<analysis>/` |

## If something doesn't work

- **The browser shows "This site can't be reached"**: the screen isn't running. Start it again with
  `./pipeline gui` and keep that Terminal window open.
- **Step 1 says Docker isn't running although it's open**: wait until Docker Desktop says *Engine
  running*, then *Check again*.
- More: [troubleshooting.md](troubleshooting.md). Everything the screen does can also be done with
  `./pipeline` commands ([running.md](running.md)).
