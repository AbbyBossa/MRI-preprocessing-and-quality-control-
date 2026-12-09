# Troubleshooting

Each entry: **What you see → Likely cause → How to check → How to fix → How to confirm it worked.**
All commands are **LOCAL** unless marked otherwise. For any failed subject, the first
place to look is `derivatives/logs/fmriprep/sub-<ID>.log` (the end of the file usually names the problem).

## Known issues in this version (found by testers, 2026-09-29 → 10-07)

The pipeline's processing worked on every tester's computer; these are setup and usage
snags, each with a workaround below. They're planned to be fixed in a later version.

- Setup waits for Docker although Docker Desktop is open → [Setup waits "for Docker to start"](#setup-waits-for-docker-to-start-although-docker-desktop-is-open)
- Setup's last step seems stuck → [Setup step 7 seems stuck](#setup-step-7-checking-everything-seems-stuck)
- 16 GB computer: setup keeps asking for 16 GB of Docker memory → [Raise Docker's memory](#setup-keeps-saying-raise-dockers-memory--16-gb-on-a-16-gb-computer)
- `test` finished but there's no ENIGMA QC → [No enigma_qc folder after test](#no-derivativesenigma_qc-folder-after-the-test-run)
- `conda`/`snakemake` not found after "Setup complete" (bash accounts, an older conda, VS Code) → [conda: command not found](#setup-conda-command-not-found--snakemake-command-not-found--run-conda-init-before-conda-activate)
- `No rule to produce #` → [pasted a comment](#missingruleexception-no-rule-to-produce--or-no-rule-to-produce-subject)
- Config shows `/full/path/to/...` although setup was done → [two copies of the pipeline](#bids_dir-fullpathtobids_project-is-not-a-bids-dataset-after-setup-was-done)
- "Directory cannot be locked" → [Directory cannot be locked](#directory-cannot-be-locked)

---

## "Configuration problems found — nothing was run"

1. **What you see:** Snakemake stops immediately, listing one or more problems.
2. **Likely cause:** a path or setting in `projects/<name>/config.yaml` is wrong or missing.
3. **How to check:** read each listed problem; it names the setting.
4. **How to fix:** edit that setting in `projects/<name>/config.yaml` ([configuration.md](configuration.md)).
5. **How to confirm:** `snakemake --profile profiles/local --configfile projects/<name>/config.yaml -n` shows the job table instead of the error.

## FreeSurfer license not found

1. **What you see:** `FreeSurfer license not found or empty`, at startup or in the subject log.
2. **Likely cause:** `freesurfer_license` points to the wrong place, or the file is empty.
3. **How to check:** `test -s "/path/from/config/license.txt" && echo found`
4. **How to fix:** get the license ([installation.md](installation.md#5-freesurfer-license)) and put its full path in the config.
5. **How to confirm:** the dry run no longer shows the error.

## No subject folders found / subject not found

1. **What you see:** `No subject folders (sub-*) found`, or `listed in the config ... or with --subjects, but have no folder`.
2. **Likely cause:** `bids_dir` points one level too high or low, or an ID in `include`/`exclude`/`test_subjects` is misspelled and has no matching folder.
3. **How to check:** `ls "/path/to/bids_dir"` should show `sub-*` folders directly. The error message lists the subjects that *were* found.
4. **How to fix:** correct `bids_dir`, or the IDs (without `sub-`).
5. **How to confirm:** the dry run prints `[pipeline] N subject(s) selected` with the right list.

## "Cannot connect to the Docker daemon" / `docker` not found

1. **What you see:** in the subject log or at startup.
2. **Likely cause:** Docker Desktop isn't installed or isn't running.
3. **How to check:** `docker info`
4. **How to fix:** open Docker Desktop and wait until it says it's running.
5. **How to confirm:** `docker info` prints details instead of an error.

## Unable to find image `nipreps/fmriprep:<version>` locally (long download starts)

1. **What you see:** the first job spends a long time downloading.
2. **Likely cause:** the container version in `fmriprep.version` hasn't been downloaded yet. Not an error, just slow.
3. **How to check:** `docker images nipreps/fmriprep`
4. **How to fix:** download it beforehand: `docker pull --platform linux/amd64 nipreps/fmriprep:25.1.1`
5. **How to confirm:** `docker images nipreps/fmriprep` lists the version.

## Job killed, exit code 137

1. **What you see:** the subject log ends abruptly; Snakemake reports exit status 137.
2. **Likely cause:** out of memory. Docker Desktop's memory limit is lower than what fMRIPrep needed.
3. **How to check:** Docker Desktop → Settings → Resources → Memory; compare with `fmriprep.mem_mb`.
4. **How to fix:** with `fmriprep.mem_mb: auto` (v2c) the pipeline sizes this from Docker's limit; check that Docker wasn't given *less* memory after the run started. With a fixed number: raise Docker's memory limit to at least `mem_mb` (e.g. 16 GB) and restart Docker, or lower `mem_mb` so fMRIPrep plans for less. On a **16 GB computer** Docker can never reach 16 GB: set Docker to 12 GB and `fmriprep.mem_mb: 11000` (see "Setup keeps saying Raise Docker's memory" below).
5. **How to confirm:** rerun the subject (`snakemake --profile profiles/local --configfile projects/<name>/config.yaml test`); the log reaches `fMRIPrep finished successfully`.

## "No space left on device"

1. **What you see:** in the subject log.
2. **Likely cause:** the disk holding `work_root` (10–50 GB per subject) or Docker's own disk image is full.
3. **How to check:** `df -h "/path/to/work_root"`; Docker Desktop → Settings → Resources → Disk usage.
4. **How to fix:** clean finished subjects (`snakemake --profile profiles/local --configfile projects/<name>/config.yaml clean_work_all`), free disk space, or raise Docker's disk limit.
5. **How to confirm:** `df -h` shows free space; rerun — the subject resumes.

## Runs are very slow on a Mac

1. **What you see:** one subject takes much longer than expected (12+ hours).
2. **Likely cause:** Apple Silicon (M-series) Macs run fMRIPrep through Intel emulation.
3. **How to check:** `uname -m` prints `arm64` on Apple Silicon.
4. **How to fix:** enable Rosetta emulation in Docker Desktop (Settings → General); give Docker more CPUs; for many subjects use the cluster.
5. **How to confirm:** compare the start and finish times at the top and bottom of `derivatives/logs/fmriprep/sub-<ID>.log`.

## The log hasn't changed for a long time — is it stuck?

1. **What you see:** `tail -f /path/to/bids_project/derivatives/logs/fmriprep/sub-<ID>.log` shows no new lines for a long time.
2. **Likely cause:** usually nothing is wrong. Long steps (FreeSurfer surface reconstruction, segmentation) run for an hour or more without printing. Less often, the container stopped or the computer went to sleep.
3. **How to check:** `docker ps` (is the fMRIPrep container still `Up`?) and `docker stats --no-stream` (is CPU above ~0%?). Remember log times are UTC.
4. **How to fix:** if the container is up and using CPU, wait. If it's gone and Snakemake has stopped, read the end of the log and rerun the same command — it resumes. If the computer slept, use `caffeinate -i` next time ([running.md](running.md#3-full-run)).
5. **How to confirm:** new log lines appear, or eventually `<output_dir>/sub-<ID>.html` exists.

## "fMRIPrep for sub-XX is still running from an earlier run"

1. **What you see:** the fMRIPrep job stops immediately with this message and a container name like `fmriprep_sub-25_1234567890`.
2. **Likely cause:** an earlier run's fMRIPrep kept running inside Docker after its Terminal or VS Code closed. The pipeline refuses to start a second fMRIPrep on the same files, which would damage both.
3. **How to check:** `docker ps` lists that container and how long it has been up; `tail derivatives/logs/fmriprep/sub-XX.log` shows whether it is still making progress.
4. **How to fix:** either wait until it finishes (then rerun the pipeline — the subject will be skipped if it completed), or stop it with `docker stop <container name from the message>` and rerun; the rerun resumes from the work folder.
5. **How to confirm:** `docker ps` shows no container for that subject, and the rerun gets past the fMRIPrep start.

## FreeSurfer "IsRunning" files after an interruption

1. **What you see:** (older versions, or when running fMRIPrep by hand) fMRIPrep stops with `The FreeSurfer's subject folder ... contains IsRunning files`.
2. **Likely cause:** FreeSurfer was interrupted and left a lock file; fMRIPrep only clears it itself after 24 hours.
3. **How to check:** `ls <output_dir>/sourcedata/freesurfer/sub-XX/scripts/IsRunning*`.
4. **How to fix:** nothing, when using the pipeline: rerunning removes these automatically once it has confirmed no fMRIPrep is running for that subject. By hand: make sure no fMRIPrep is running for the subject, then delete the `IsRunning*` files.
5. **How to confirm:** the rerun log says `Removing FreeSurfer lock left by an interrupted run` and continues.

## "the input device is not a TTY"

1. **What you see:** Docker fails immediately with this message.
2. **Likely cause:** a Docker command with `-it` (interactive mode) ran without a Terminal attached — e.g. the original fmriprep_general.sh script under Snakemake or the cluster.
3. **How to check:** the command printed at the top of the subject log contains `-it`.
4. **How to fix:** use the pipeline's `fmriprep_general_v2.sh`, which doesn't use `-it`.
5. **How to confirm:** the job gets past the Docker start.

## Snakemake wants to rerun subjects that already finished

1. **What you see:** the dry run lists `fmriprep` jobs for subjects that have reports.
2. **Likely cause:** a setting that affects fMRIPrep (in `config.yaml`) or the rule changed since they ran; Snakemake reruns to keep results consistent with the settings.
3. **How to check:** the dry run's `reason:` line for each job (e.g. `Params have changed`).
4. **How to fix:** if the change was intended, let it rerun. If not, undo the change.
5. **How to confirm:** the dry run says `Nothing to be done` for finished subjects.

## Setup: `conda: command not found` / `snakemake: command not found` / "Run 'conda init' before 'conda activate'"

1. **What you see:** setup said **Setup complete**, but in Terminal `conda activate snakemake` or `snakemake` says `command not found`, or conda asks you to run `conda init`.
2. **Likely cause:** one of these (seen in testing):
   - the Terminal window was opened before setup finished; new settings only apply to new windows;
   - the computer **already had conda** (e.g. Miniconda in `/opt/miniconda3`) that was never connected to Terminal. Setup uses it but only connects a conda it installed itself;
   - your account uses **bash** instead of zsh, so conda was connected to the wrong startup file;
   - the window doesn't read the usual startup file: VS Code's terminal, or a prompt that looks like `bash-3.2$`.
3. **How to check:** in a **new** Terminal window: `echo $SHELL` (zsh or bash?), and find conda:
   `find ~ /opt /usr/local -maxdepth 5 -path "*/bin/conda" -type f 2>/dev/null` (ignore paths containing `/pkgs/`).
4. **How to fix:**
   - **Easiest (v2c and later), in any window, without changing your settings:** from the
     pipeline folder run `source tools/pipeline_env.sh`. It finds conda and the `snakemake`
     environment by itself and switches it on for that window.
     `bash tools/pipeline_env.sh --doctor` lists what it found (conda, Snakemake, Docker, MATLAB).
   - **Also works right away, in any window:** `source /path/to/conda-folder/bin/activate snakemake`
     (e.g. `source /opt/miniconda3/bin/activate snakemake` or `source ~/miniforge3/bin/activate snakemake`).
   - **Permanent:** `/path/to/conda-folder/bin/conda init zsh` if `$SHELL` is zsh, or
     `/path/to/conda-folder/bin/conda init bash` if it is bash; then open a new window.
     For bash windows that show `bash-3.2$` (e.g. in VS Code), also run once:
     `echo 'eval "$(/path/to/conda-folder/bin/conda shell.bash hook)"' >> ~/.bashrc`
5. **How to confirm:** in a new window, `conda activate snakemake` then `snakemake --version` prints 9.20.0 and the prompt starts with `(snakemake)`.

## Setup ends with "Still to do"

1. **What you see:** `bash tools/setup.sh` finishes with a list under **Still to do**.
2. **Likely cause:** something setup can't do for you: finishing the Docker Desktop installer, installing MATLAB, or a download that failed.
3. **How to check:** each item says what is missing.
4. **How to fix:** do those items, then run `bash tools/setup.sh` again — it skips what's already done.
5. **How to confirm:** setup ends with **Setup complete**.

## "Directory cannot be locked"

1. **What you see:** Snakemake refuses to start.
2. **Likely cause:** another Snakemake is running in this folder, or a previous one was force-quit (power loss, forced quit) and left its lock. (A normal `Ctrl+C` removes the lock itself.)
3. **How to check:** `python tools/check_requirements.py --quick` — it says either "A pipeline run is in progress in this folder" or "A previous run was stopped abruptly and left a lock". Also `pgrep -fl snakemake` and `docker ps`: anything listed means a run is still going. **Don't unlock while a run is going**: two runs writing the same files can damage both.
4. **How to fix:** with v2c's `./pipeline run` this is handled for you: it checks whether a run is going and only then clears a leftover lock (`./pipeline status` shows what's running). By hand: if a run is still going, let it finish (don't start a second one). If nothing is running: `snakemake --profile profiles/local --configfile projects/<name>/config.yaml --unlock` (removes only the lock note; results are kept), then rerun — it continues where it stopped.
5. **How to confirm:** the dry run works.

## Cleanup says "Work folder NOT deleted"

1. **What you see:** `clean_work` fails with a list of reasons.
2. **Likely cause:** a safety check stopped it — usually the subject's report is missing (not finished), or the folder is a link or in an unexpected place.
3. **How to check:** `derivatives/logs/clean_work/sub-<ID>.log`
4. **How to fix:** let the subject finish first; otherwise check `work_root` in the config.
5. **How to confirm:** `snakemake --profile profiles/local --configfile projects/<name>/config.yaml -n clean_work_all` then the real run completes.

## Setup waits "for Docker to start" although Docker Desktop is open

1. **What you see:** setup step 3 prints `waiting for Docker to start......` for minutes, then lists Docker under **Still to do**, while Docker Desktop is open and running.
2. **Likely cause:** the `docker` command isn't available in the Terminal window setup runs in (Docker Desktop was installed or first opened after that window was opened), so setup can't talk to Docker.
3. **How to check:** open a **new** Terminal window and run `docker info`: if it prints details there, this is the cause.
4. **How to fix:** run setup again from a new Terminal window: `bash tools/setup.sh`.
5. **How to confirm:** step 3 shows `✓ Docker is running`.

## Setup step 7 ("Checking everything") seems stuck

1. **What you see:** setup sits at `7/7 Checking everything` for several minutes with no new output.
2. **Likely cause:** the check starts MATLAB in the background, which shows nothing; the first start (or a MATLAB that needs sign-in/activation) can take minutes or wait for input you can't see.
3. **How to check:** is MATLAB installed and activated? Open it once from Applications.
4. **How to fix:** open MATLAB, sign in/activate if asked, leave it open, then run setup again (or `python tools/check_requirements.py`).
5. **How to confirm:** the check prints `[  OK   ] MATLAB starts (...)`.

## Setup keeps saying "Raise Docker's memory ≥ 16 GB" on a 16 GB computer

1. **What you see:** setup lists `Raise Docker's memory: ... ≥ 16 GB` under **Still to do**, even with Docker's memory slider at its maximum.
2. **Likely cause:** the pipeline's default `fmriprep.mem_mb: 16000` (from the lab's original script) can never be met on a 16 GB computer: Docker always sees a little less than the computer's memory, and macOS needs some too. It's a setup check, not a pipeline limit — fMRIPrep's anatomical processing runs fine with less.
3. **How to check:** `docker info --format '{{.MemTotal}}'` (bytes Docker may use) and `grep mem_mb projects/<name>/config.yaml`.
4. **How to fix:** Docker Desktop → Settings → Resources → Memory: **12 GB** → Apply & restart. In `projects/<name>/config.yaml`, under `fmriprep:`, set `mem_mb: 11000`. Don't leave `mem_mb` above what Docker allows, or fMRIPrep may be killed (exit code 137). Memory affects speed, not results.
5. **How to confirm:** `bash tools/setup.sh` shows `✓ Docker memory limit: ...` and no memory item under **Still to do**.

## No `derivatives/enigma_qc/` folder after the test run

1. **What you see:** `snakemake --profile profiles/local --configfile projects/<name>/config.yaml test` finished (fMRIPrep report exists) but there is no ENIGMA QC.
2. **Likely cause:** in this version `test` runs **only fMRIPrep**. ENIGMA QC for the test subject is a second command (getting-started step 8).
3. **How to check:** `grep test_subjects projects/<name>/config.yaml` shows the test subject's ID.
4. **How to fix:** open MATLAB, then (with your test subject's ID instead of `13`):
   `snakemake --profile profiles/local --configfile projects/<name>/config.yaml enigma_qc --config 'subjects={"include":["13"]}'`.
   Keep the `--config` part: without it, `enigma_qc` would also start fMRIPrep for every other subject.
   The full run (`snakemake --profile profiles/local --configfile projects/<name>/config.yaml`) always includes QC.
5. **How to confirm:** `<bids_dir>/derivatives/enigma_qc/subcortical/ENIGMA_Subcortical_QC.html` exists and shows the subject.

## `MissingRuleException: No rule to produce #` (or `No rule to produce subject`)

1. **What you see:** Snakemake stops right after building the job list with `No rule to produce #`, `... first` or `... subject`.
2. **Likely cause:** a command was copied together with its explanation, e.g. `snakemake --profile profiles/local --configfile projects/<name>/config.yaml test    # first test subject`. The Mac's Terminal (zsh) doesn't treat `#` as a comment when you type or paste at the prompt, so Snakemake receives `#`, `first`, `test`, `subject` as things to make.
3. **How to check:** look at the command you ran: is there a `#` in it?
4. **How to fix:** run the command without anything from `#` onwards: `snakemake --profile profiles/local --configfile projects/<name>/config.yaml test`.
5. **How to confirm:** the dry run (`snakemake --profile profiles/local --configfile projects/<name>/config.yaml -n`) shows the job table.

## `bids_dir '/full/path/to/bids_project' is not a BIDS dataset` after setup was done

1. **What you see:** the dry run reports `/full/path/to/...` paths, although setup finished.
2. **Likely cause:** you're in a **different copy** of the pipeline folder than the one setup filled in (e.g. one in Downloads and one on the Desktop). Each copy has its own `projects/<name>/config.yaml`; a copy setup never ran in still has the blank template.
3. **How to check:** `pwd` shows which copy you're in; `ls -d ~/Desktop/*v2b* ~/Downloads/*v2b* 2>/dev/null` lists copies.
4. **How to fix:** `cd` into the copy you set up and always work there; or run `bash tools/setup.sh` in this copy. Keep one copy, in a permanent place (not Downloads), so results and logs don't end up split.
5. **How to confirm:** `grep bids_dir projects/<name>/config.yaml` shows your real dataset path; the dry run lists your subjects.

## "No project config given" / "which project? Add -p NAME"

1. **What you see:** the pipeline stops before doing anything with one of these messages.
2. **Likely cause:** (v2c and later) settings live in one file per project, `projects/<name>/config.yaml`. Plain `snakemake` was run without `--configfile`, or there are several projects and none was named.
3. **How to check:** `./pipeline projects` lists your projects.
4. **How to fix:** use `./pipeline ... -p <name>` (e.g. `./pipeline run -p MoonFlower`), or add `--configfile projects/<name>/config.yaml` to a plain `snakemake` command. No project yet: `bash tools/setup.sh` or `./pipeline new-project <name>`.
5. **How to confirm:** `./pipeline dryrun -p <name>` prints `[pipeline] project '<name>'` and the job table.

## "unknown setting(s) ... misspelled?" / "this project hasn't been set up yet"

1. **What you see:** `Configuration problems found` naming a setting that isn't allowed (e.g. `subject` instead of `subjects`), a value that isn't allowed, or `/full/path/to/...` placeholders.
2. **Likely cause:** a typo in `projects/<name>/config.yaml`, or a project created from the template whose paths were never filled in.
3. **How to check:** open the file at the setting named; allowed settings and values are in [configuration.md](configuration.md).
4. **How to fix:** correct the name/value; for placeholders run `python tools/fill_config.py --project <name>` (asks for the BIDS folder and license) or edit the file.
5. **How to confirm:** `./pipeline dryrun -p <name>` shows the job table.

## "... already holds results from another pipeline folder or project"

1. **What you see:** `./pipeline run` refuses and shows which pipeline folder and project wrote to that output folder before.
2. **Likely cause:** two projects (or two copies of the pipeline) point to the same `output_root`, so their results and logs would mix.
3. **How to check:** the message lists the owner; `cat <output_root>/.pipeline_owner` shows the same.
4. **How to fix:** give this project its own `output_root`, or run from the pipeline folder named in the message. If sharing the folder is intended (e.g. you moved the pipeline folder), add `--force` once; the note is then updated.
5. **How to confirm:** the run starts and prints `results and logs: <output_root>`.

## After upgrading from v2b, finished subjects would run fMRIPrep again

1. **What you see:** the dry run lists `fmriprep` for subjects that already have a report, with reason `Params have changed since last execution` (mentioning a `clean_work` log path).
2. **Likely cause:** the new version keeps logs in the project's `derivatives/logs/` instead of the pipeline folder; Snakemake counts that bookkeeping change as a changed setting.
3. **How to check:** `./pipeline dryrun -p <name>` and read the `reason:` lines.
4. **How to fix:** if you did **not** change fMRIPrep settings (version, output_spaces, extra_args) since those subjects ran: `./pipeline keep-results -p <name>` (lists them, asks first; no result files change). If you did change them, let them rerun.
5. **How to confirm:** the dry run no longer lists `fmriprep` for those subjects (ENIGMA QC images are still remade once).

## "FreeSurfer stats files are missing"

1. **What you see:** the `brain_stats` step stops: `FreeSurfer stats files are missing, so no tables were made`, listing files such as `sub-25/stats/rh.aparc.stats`.
2. **Likely cause:** FreeSurfer failed or stopped early for that subject inside fMRIPrep, so its stats files were never written. (The lab protocol's `--skip` would have dropped the subject silently.)
3. **How to check:** `<output_root>/brain_stats/extraction_report.csv` (files found per subject); that subject's fMRIPrep report and `<output_root>/logs/fmriprep/sub-<ID>.log`.
4. **How to fix:** fix and rerun that subject's fMRIPrep; or, to leave the subject out on purpose, add it to `subjects.exclude` in the project config.
5. **How to confirm:** `./pipeline run brain_stats` finishes; `extraction_report.csv` shows all files found.

## Clinical statistics screen

1. **What you see:** a red message in the screen, e.g. `These subject IDs appear more than once`,
   `assessment 'X' has no column with exactly that name`, `missing required column(s)`, `No subjects left`,
   `Can't run this analysis: ...`, or the merge report lists subjects you expected to be included.
2. **Likely cause:** the workbook: a duplicated ID row; an assessment name that differs from its
   column name (spelling, spaces, capitals); a required column (age, sex, race, ethnicity,
   years_of_education) missing; IDs that don't match the BIDS subject numbers; or variables that don't fit the analysis (e.g. 3 groups for a t-test).
3. **How to check:** the merge report (who was left out and why) and the message itself.
4. **How to fix:** correct the workbook and reload it (the pipeline never edits it), or choose
   variables that fit the analysis (the message says what's needed).
5. **How to confirm:** the merge report shows the expected number of subjects and the analysis
   ends with `Saved to ...`.

If `./pipeline gui` says it can't create the environment: check the internet connection and run it
again (it only downloads once).

## Paths containing spaces

1. **What you see:** "No such file or directory" with a path cut off at a space (seen in the original pipeline).
2. **Likely cause:** an unquoted path in a shell command.
3. **How to check:** does the path in the error stop at a space?
4. **How to fix:** the pipeline quotes all paths; if you run commands by hand, wrap paths in double quotes: `cd "/path/with space/"`.
5. **How to confirm:** the command runs with the full path.

---

# ENIGMA QC

Logs for this stage: `derivatives/logs/enigma_qc/matlab_check.log`, `derivatives/logs/enigma_qc_<module>/sub-<ID>.log`,
`derivatives/logs/enigma_qc_<module>/webpage.log` (`<module>` is `subcortical` or `cortical`).

## "ENIGMA QC configuration problems found"

1. **What you see:** Snakemake stops at startup and lists ENIGMA QC problems.
2. **Likely cause:** an `enigma_qc` setting points to a missing folder, or a needed ENIGMA script isn't in the listed folders.
3. **How to check:** each message names the setting or the missing file and the folders searched.
4. **How to fix:** leave `enigma_qc.scripts_dirs` empty (`[]`) to use the bundled scripts in `required_tools/enigma_qc/`, or correct the folders you listed. If a bundled file is missing, restore the folder from the pipeline download. To run without ENIGMA QC, set `enabled: false`.
5. **How to confirm:** the dry run prints `[enigma_qc] MATLAB: ...` and lists `enigma_...` jobs.

## MATLAB was not found

1. **What you see:** `MATLAB was not found` at startup, or `command not found` in `derivatives/logs/enigma_qc/matlab_check.log`.
2. **Likely cause:** MATLAB isn't installed, or is somewhere the pipeline doesn't look.
3. **How to check:** `ls /Applications | grep MATLAB` (Mac) or `which matlab`.
4. **How to fix:** set `enigma_qc.matlab_cmd` to the full path of the `matlab` program — inside the app, e.g. `/Applications/MATLAB_R2023b.app/bin/matlab` (not the `.app` itself).
5. **How to confirm:** the dry run prints `[enigma_qc] MATLAB: <that path>`.

## MATLAB cannot find an ENIGMA function / Image Processing Toolbox not licensed

1. **What you see:** `enigma_qc_check` fails; `derivatives/logs/enigma_qc/matlab_check.log` says `ENIGMA QC cannot run` and lists e.g. `MATLAB cannot find "load_mgh"` or `Image Processing Toolbox ... not installed or licensed`.
2. **Likely cause:** a script is missing from the ENIGMA folders, or the toolbox (needed only for cortical QC, by `imadjust`) isn't installed/licensed.
3. **How to check:** in Terminal, `<matlab> -batch "disp(license('test','Image_Toolbox'))"` prints 1 if the toolbox is usable.
4. **How to fix:** add the missing script to an `enigma_qc.scripts_dirs` folder; install the toolbox (MATLAB → Add-Ons), or set `enigma_qc.modules: [subcortical]` to skip cortical QC.
5. **How to confirm:** rerun; `derivatives/logs/enigma_qc/matlab_check.txt` is created and lists where each function was found.

## A subject's QC fails: "not found or not readable"

1. **What you see:** an `enigma_*_pngs` job fails; its log says `T1 image (mri/orig_nu.mgz) not found or not readable` (or the same for `aparc+aseg.mgz`). The startup message may also warn `FreeSurfer output is incomplete`.
2. **Likely cause:** FreeSurfer (inside fMRIPrep) didn't finish for that subject, or its output was moved.
3. **How to check:** `ls <output_dir>/sourcedata/freesurfer/sub-<ID>/mri/` should list `orig_nu.mgz` and `aparc+aseg.mgz`; check the end of `derivatives/logs/fmriprep/sub-<ID>.log`.
4. **How to fix:** rerun fMRIPrep for that subject (delete its `<output_dir>/sub-<ID>.html` and run again), or exclude it (`subjects.exclude`).
5. **How to confirm:** the startup message lists the subject under `FreeSurfer ready`, and the QC job finishes.

## MATLAB cannot find "quantile"

1. **What you see:** `enigma_qc_check` (or `python tools/check_requirements.py`) reports `MATLAB cannot find "quantile"`.
2. **Likely cause:** MATLAB older than R2022b without the Statistics and Machine Learning Toolbox. The ENIGMA scripts use `quantile` to choose slices; it's built into MATLAB from R2022b.
3. **How to check:** `<matlab> -batch "disp(version); disp(which('quantile'))"`.
4. **How to fix:** use MATLAB R2022b or newer, or install the Statistics and Machine Learning Toolbox.
5. **How to confirm:** the requirements check shows `quantile function available`.

## FreeSurfer path "contains characters the ENIGMA scripts can't handle"

1. **What you see:** startup stops with this message and lists the characters (often a space).
2. **Likely cause:** ENIGMA's `load_mgh.m` unzips each `.mgz` with an unquoted shell command, so a space or symbol in the path makes it fail silently.
3. **How to check:** look at the path in the message.
4. **How to fix:** rename the folders on that path (letters, numbers, `-`, `_`, `.` only), then update `projects/<name>/config.yaml`.
5. **How to confirm:** the dry run passes.

## The QC webpage shows no pictures / broken images

1. **What you see:** the webpage opens but pictures are missing, or the webpage job fails with `webpage has no images`.
2. **Likely cause:** the `.html` file was moved or copied without the `sub-*` picture folders beside it; or a subject's images weren't made.
3. **How to check:** the `sub-*` folders should be in the same folder as the `.html`, each with `.png` files.
4. **How to fix:** open the webpage from its original folder, or copy the whole `subcortical/` or `cortical/` folder. If images are missing, check that subject's `derivatives/logs/enigma_qc_<module>/sub-<ID>.log`.
5. **How to confirm:** reloading the page shows a row of pictures per subject.

## The webpage lists a folder that isn't a subject

1. **What you see:** a row labelled e.g. `fsaverage/` or an old subject; `webpage.log` warns `not subject folders but will appear on the webpage`.
2. **Likely cause:** the ENIGMA webpage script shows every folder inside the QC folder, including leftovers.
3. **How to check:** list the module's QC folder (`derivatives/enigma_qc/<module>/`).
4. **How to fix:** move the extra folder out of the QC folder, then rebuild: `snakemake --profile profiles/local --configfile projects/<name>/config.yaml enigma_qc --forcerun enigma_subcortical_webpage enigma_cortical_webpage`.
5. **How to confirm:** the webpage lists only your subjects.
