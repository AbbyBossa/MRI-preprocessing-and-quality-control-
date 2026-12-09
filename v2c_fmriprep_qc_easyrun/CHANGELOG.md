# Changelog

User-facing changes to the pipeline. Each version is a complete pipeline in
`completed/<version>/`; later versions include everything in earlier ones.

## v2c_fmriprep_qc_easyrun — built 2026-10-08 for a first test by lab members

Everything in v2b_fmriprep_qc_setup, plus fixes for the problems testers hit, FreeSurfer brain
measures, a step-by-step screen and clinical statistics. BIDS input only.

**Status of this version:**
- **Done and tested on real data** (Apple Silicon Mac, MATLAB R2023b, 4-subject pilot dataset,
  2026-10-08): the `./pipeline` commands; projects; several subjects at once (2 at a time: 4 subjects
  in 10 h 22 min, no errors); fMRIPrep with FreeSurfer; ENIGMA subcortical + cortical QC pictures and
  the 9 webpages; the brain-measure tables; screen steps 1–4 (setup check, project, processing,
  review).
- **Done, tested less:** screen steps 5–6 (clinical workbook, statistics): automated tests and a first
  try by the developer; the analysis screen will be redesigned. Setup (`bash tools/setup.sh`) was
  tested on 3 students' Macs in v2b; v2c's changes to it have not been tried on another Mac yet.
- **Not done yet:** a one-subject test command that also covers QC and brain measures (for now use
  `./pipeline run --subjects <ID>`); running on a cluster (Slurm); CONN connectivity; ENIGMA
  external-surface QC; DICOM → BIDS conversion (separate version). Pages other than getting-started
  and gui still show the long `snakemake …` commands (they work; `./pipeline` is easier).
- **Known issues:** ENIGMA QC can't handle spaces in the folder path to your data. Intel Macs are not
  tested yet. Some setup messages from the v2b student tests still need work (offering `conda init` for
  the shell you use, Docker not found on PATH, opening MATLAB once before its check); `./pipeline` and
  the screen don't need `conda activate`. After `./pipeline keep-results` (only used when upgrading
  from v2b), changing fMRIPrep settings doesn't redo those subjects by itself: use
  `./pipeline run -- --forcerun fmriprep`. MATLAB may print warnings about folders in your own MATLAB
  path; they are harmless.
- **Trying this version?** Copy this folder anywhere outside a `completed/` folder, follow
  `docs/getting-started.md`, run one subject first, and note anything confusing (which step, the exact
  message, and what `./pipeline status` says).

**Added:**
- `bash tools/pipeline_env.sh --doctor`: finds conda, the Snakemake environment, Docker and
  MATLAB without relying on `conda activate` or your shell's startup files, and says what's
  missing. Works in any window (zsh, bash, VS Code, Slurm). `source tools/pipeline_env.sh`
  switches the environment on in the current window.
- `./pipeline` — one command for everything: `doctor`, `dryrun`, `run` (starts in the
  background, keeps going when the window closes, keeps the Mac awake), `status` ("is my run
  still going?": progress, current step, errors), `stop` (also stops fMRIPrep containers),
  `unlock`. `--subjects 13 25` runs only those subjects. A leftover lock is cleared
  automatically, but only after checking that no run is going.
- **Projects:** one settings file per study, `projects/<name>/config.yaml` (replaces
  `config/config.yaml`). `./pipeline run -p <name>`; `./pipeline projects`, `./pipeline new-project
  <name>`; setup asks for a project name. Each project's results **and logs** go to its own
  `output_root` (default `<bids_dir>/derivatives`: `fmriprep/`, `work/fmriprep/`, `enigma_qc/`,
  `logs/`). Settings are checked against `config/schema.yaml` (misspelled names and invalid values
  reported in plain language; un-filled template placeholders get their own message).
- An output folder remembers which pipeline folder and project write to it (`.pipeline_owner`);
  another project or pipeline copy is refused unless `--force`.
- `./pipeline keep-results`: after upgrading from v2b, keeps subjects that already finished fMRIPrep
  instead of redoing them (asks first; no result files change).
- **Brain measures stage** (`brain_stats`): every subject's FreeSurfer subcortical volumes incl. ICV
  (eTIV) and all 8 cortical measures for both hemispheres (Desikan atlas; DKT/Destrieux optional) in
  `<output_root>/brain_stats/`. Same tables as the lab's `asegstats2table`/`aparcstats2table`
  protocol (byte-identical in testing), plus `brain_stats_wide.csv` (one row per subject) for the
  statistics step. No FreeSurfer installation needed. A missing stats file stops the step and
  names it, instead of silently skipping the subject.
- **Step-by-step screen** (`./pipeline gui`, see `docs/gui.md`): one step at a time with Back/Next —
  1 setup check (what's missing / not running / to download, with buttons), 2 open or create a project
  (choose the BIDS folder and license; folder checked), 3 processing with a per-subject table, subjects
  left and estimated time left (and the keep-results fix offered when finished subjects would be redone),
  4 review each finished subject's ENIGMA QC pictures and fMRIPrep report and include/exclude it
  (saved in `derivatives/qc/qc_decisions.tsv` with reviewer, date, note), 5 load the clinical workbook
  with a format check, 6 analyses. Works for any Mac user; nothing is hard-coded to one computer.
- **Several subjects at once** (`fmriprep.threads/mem_mb: auto`, the new default): the pipeline asks
  Docker how much memory/CPU it may use and runs as many subjects side by side as fit (≥ 8 GB each),
  e.g. 4 at once with Docker at 40 GB on a 16-CPU Mac; `./pipeline run` passes the matching total to
  Snakemake so it never starts more; MATLAB jobs one at a time. Shown at start and in the screen, with
  a tip when giving Docker more memory would allow more at once. Fixed numbers still work.
- **Clinical workbook** now has two tabs: Clinical Data (required subject_id, age, sex, race, ethnicity,
  years_of_education; then assessment scores and other variables) and Clinical Assessments (assessment,
  min_score, max_score, domain). QC decisions come from the review step instead of a QC tab.
- **Clinical statistics** (`./pipeline gui`, step 6): load the clinical workbook (template with tabs
  Clinical Data and Clinical Assessments), merge with the brain measures (IDs with or without `sub-`), drop
  QC-Fail subjects (and, by default, subjects with no QC decision), add severity
  `(score − min) / (max − min)` per assessment, then run descriptives, t-tests, paired t-tests, ANOVA,
  correlations (incl. partial) or GLMs (linear, logistic, Poisson) with variables picked from your own
  columns. FDR when several outcomes are tested; ICV options for volumes. Runs in the browser on this
  computer only. Every analysis is saved (settings, data, tables, Excel, figures) and can be repeated
  exactly with `gui/run_analysis.py`.
- Frozen releases in `completed/` refuse to run (`./pipeline` and plain `snakemake`), and Claude
  Code is not allowed to edit them (`.claude/settings.json`).

**Changed (upgrading from v2b):**
- Settings move from `config/config.yaml` to `projects/<name>/config.yaml` (`output_dir`/`work_root`
  become optional; `output_root` and `project_name` are new). Plain `snakemake` needs
  `--configfile projects/<name>/config.yaml`.
- Logs move from the pipeline folder's `logs/` to `<output_root>/logs/`. Run `./pipeline keep-results`
  once so finished subjects aren't redone; ENIGMA QC images are remade once (minutes).

**Fixed:**
- `docker info --format ...` reports success even when Docker isn't running; the checks now ask for
  Docker's server version, so a stopped Docker is reported correctly.
- `./pipeline dryrun/run <target>`: the target was read as a config file.
- `--config 'enigma_qc={"enabled":false}'` on the command line left ENIGMA QC on.
- A Python cache file was accidentally included in the repository (`tools/__pycache__/`); now ignored.
- The screen listed running subjects as "waiting" and its time-left estimate never went down;
  `./pipeline status` didn't say which subject each running step was for (Snakemake 9 orders its
  log lines differently).

## v2b_fmriprep_qc_setup — 2026-10-07

Everything in v2_fmriprep_qc, plus a one-command setup. BIDS input only.
Tested: end to end on the lab Mac (sub-33, 2026-09-29: setup → fMRIPrep → ENIGMA QC), on a
simulated fresh Linux computer (setup), and by three testers on their own Macs (one ran
fMRIPrep + ENIGMA QC for sub-13 on a 16 GB Mac).

**Added:**
- `bash tools/setup.sh`: installs Miniforge (free conda, no admin password) and the pinned
  Snakemake environment (`workflow/envs/snakemake.yaml`), starts Docker Desktop or downloads
  and opens its installer, downloads the fMRIPrep container, checks MATLAB, asks where the
  BIDS folder and FreeSurfer license are and fills in `config/config.yaml` (with a backup),
  then runs the requirements check. Asks before every install; safe to run again.
- `tools/fill_config.py`: the question-and-answer config filler (also usable on its own).
- What's left for the user: the FreeSurfer license, MATLAB, data in BIDS, and clicking
  through Docker Desktop's installer if it isn't installed yet.

**Known issues** (setup/usage, not processing; each has a workaround in
`docs/troubleshooting.md` → "Known issues in this version"):
- setup can wait for Docker although it's open (use a new Terminal window);
- setup's last step seems stuck if MATLAB hasn't been opened yet;
- on a 16 GB computer setup asks for an impossible 16 GB of Docker memory (use 12 GB and
  `fmriprep.mem_mb: 11000`);
- `test` runs fMRIPrep only; ENIGMA QC for the test subject is a second command;
- with an already-installed conda, a bash account, or VS Code's terminal, `conda`/`snakemake`
  may not be found after "Setup complete";
- pasting a command together with its `# comment` gives `No rule to produce #`.

## v2_fmriprep_qc — 2026-09-29

Everything in v1_fmriprep, plus ENIGMA structural QC. Tested end to end on two subjects
(sub-13, sub-25).

**Added:**
- ENIGMA QC stage: after fMRIPrep, MATLAB draws FreeSurfer's labels for every subject and
  the pipeline builds the QC webpages automatically:
  `derivatives/enigma_qc/subcortical/ENIGMA_Subcortical_QC.html` (+ one page per
  structure) and `derivatives/enigma_qc/cortical/ENIGMA_Cortical_QC.html`.
  No MATLAB session, script editing, or manual steps; only the visual review is manual.
- Uses FreeSurfer's `mri/orig_nu.mgz` and `mri/aparc+aseg.mgz`, as the ENIGMA FreeSurfer
  wrapper does.
- The ENIGMA QC scripts are **bundled** in `required_tools/enigma_qc/` (the lab's tested
  versions), so nothing has to be downloaded. Only MATLAB (R2022b or newer, with the Image
  Processing Toolbox for cortical QC) must be installed.
- New settings under `enigma_qc` in `config/config.yaml` (`enabled: true` in the template;
  nothing else to fill in). MATLAB and the FreeSurfer folder are found automatically.
  A v1_fmriprep config still works (ENIGMA QC off).
- New requirements check: `python tools/check_requirements.py` lists every requirement
  (Snakemake, Docker, fMRIPrep image, config, MATLAB, toolboxes, ENIGMA scripts) as OK or
  MISSING with what to do. See also `required_tools/README.md`.
- Easier recovery after an interrupted run: rerunning the same command now clears
  FreeSurfer's leftover lock files automatically (fMRIPrep refused to restart for 24 hours),
  and refuses to start a second fMRIPrep on a subject whose earlier container is still
  running. The requirements check spots a leftover Snakemake lock and shows the `--unlock`
  command.
- New target `enigma_qc` (QC webpages only); the default run now includes them.
- Startup and one-time MATLAB checks: ENIGMA scripts, MATLAB, Image Processing Toolbox.
- Docs: `docs/stages/enigma-qc.md`, MATLAB and ENIGMA install steps, ENIGMA troubleshooting.

**Not included:** external-surface QC and the volume outlier check (required ENIGMA files
are missing), and measure extraction (planned later).

## v1_fmriprep — 2026-09-28

fMRIPrep preprocessing stage. Rebuild of the original single-script pipeline
(SOP v1.0, May 2026; archived in `resources/previous_version/`). Tested on one subject.

**Unchanged (scientific settings):** fMRIPrep 25.1.1, `--output-spaces fsaverage`,
`--ignore slicetiming`, `--anat-only`, 8 CPUs / 16 GB per subject.

**Changed:**
- Settings live in `config/config.yaml`; run with `snakemake --profile profiles/local` — no `--configfile` needed.
- Outputs now go to `<bids_dir>/derivatives/fmriprep/` (report at `derivatives/fmriprep/sub-<ID>.html`), work files to `<bids_dir>/derivatives/work/fmriprep/sub-<ID>/`.
- The fMRIPrep script now actually processes the subject Snakemake asks for (v1 always ran a hard-coded subject), passes the configured CPUs/memory to fMRIPrep, and keeps work files so crashed subjects resume.
- Works without an interactive Terminal (needed for background and cluster runs).
- Startup checks: BIDS folder, FreeSurfer license, pinned version, container program, subject IDs.
- Choose subjects with `subjects.include` / `subjects.exclude`; `test` target runs `test_subjects` only.
- Manual `rm -rf` of the work folder replaced by the opt-in, safety-checked `clean_work_all` target.
- Apptainer option for clusters (untested).
- Protocol rewritten as `docs/` pages, including how to check that a run is still going (`docs/running.md`).
- `docs/getting-started.md`: one-page first-time guide (requirements, data format,
  what to edit, what to run). Linked from README and `docs/index.md`.
