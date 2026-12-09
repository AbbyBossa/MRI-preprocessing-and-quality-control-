# Running the pipeline

## The easy way: `./pipeline` (added in v2c)

One command, run **LOCAL** from the pipeline folder. **No `conda activate` needed**: it finds
conda, Snakemake, Docker and MATLAB by itself, in any Terminal window (zsh, bash, VS Code).

```bash
cd /path/to/pipeline-folder
./pipeline doctor
```
Checks that everything is found; each line says OK, or FAIL with what to do.

```bash
./pipeline dryrun
```
Shows what would run; runs nothing.

```bash
./pipeline run
```
Starts the full run **in the background** and gives you the Terminal back after a few
seconds. The run keeps going if you close the window or VS Code, and keeps the Mac awake
until it ends (plug in the charger; closing the lid still puts most Macs to sleep).

```bash
./pipeline status
```
**Is my run still going?** Shows RUNNING / FINISHED OK / STOPPED or FAILED, how many steps
are done, what it's working on now (e.g. `fmriprep (subject=25)`), the fMRIPrep container,
and the command to watch the live log. If it failed: which step, and which log to read.
Safe to run any time, from any window.

```bash
./pipeline stop
```
Stops the run and its fMRIPrep containers. Starting again later continues where it stopped.

Only some subjects:
```bash
./pipeline run --subjects 13 25
```
Other targets go after `run` (e.g. `./pipeline run enigma_qc`), and any Snakemake option after
`--` (e.g. `./pipeline run -- --forcerun fmriprep`).

**Leftover lock** ("Directory cannot be locked"): `./pipeline run` clears it by itself after
checking that no run is going in this folder; it never clears the lock of a run that is still
going. To clear it without starting a run: `./pipeline unlock`.

**Projects.** Each study has its own settings file, `projects/<name>/config.yaml` (see
[configuration.md](configuration.md)). Add `-p <name>` to any command, e.g.
`./pipeline run -p MoonFlower`; with only one project it's picked automatically.
`./pipeline projects` lists them; `./pipeline new-project <name>` creates one. Each project's
results **and logs** go to its own `output_root` (default `<bids_dir>/derivatives`), e.g.
`derivatives/logs/fmriprep/sub-13.log`. One run at a time per pipeline folder.

**Upgrading from v2b:** subjects that already finished fMRIPrep would be redone once, because
the new version keeps its logs in a different place (Snakemake counts that as a changed
setting). If you didn't change any fMRIPrep settings since they ran, run once:
```bash
./pipeline keep-results -p <name>
```
It lists the finished subjects and asks before doing anything; no result files are changed.
The ENIGMA QC images are still remade once (a few minutes; same images).

Releases in `completed/` are frozen: `./pipeline` refuses to run there.

The sections below describe the same steps with plain `snakemake` commands.

## Using `snakemake` directly

All commands run **LOCAL**, in Terminal, from the repository folder, with the Snakemake
environment switched on:

```bash
cd /path/to/CTSIPilotTest_v1
conda activate snakemake
```

`--profile profiles/local` tells Snakemake to use the settings in
`profiles/local/config.v8+.yaml` (how many CPUs and how much memory it may use in total).
With plain `snakemake`, always add `--configfile projects/<name>/config.yaml` (the workflow
loads no settings by itself, so one project's settings can't leak into another's).

## 1. Dry run — see what would happen (runs nothing)

```bash
snakemake --profile profiles/local --configfile projects/<name>/config.yaml -n
```
`-n` ("dry run") lists the jobs without running them. Check:
- the line `[pipeline] N subject(s) selected: ...` lists the subjects you expect;
- the `Job stats` table shows one `fmriprep` job per subject still to do.

If configuration is wrong, you'll see `Configuration problems found — nothing was run`
with what to fix.

## 2. Test on one subject

```bash
snakemake --profile profiles/local --configfile projects/<name>/config.yaml test
```
Runs fMRIPrep only, for the subjects in `test_subjects` (config). Expect **several hours**
per subject (longer on Apple Silicon Macs). Open the report when it finishes (step 4).

**Test ENIGMA QC on those subjects too** (a few minutes once fMRIPrep is done):
```bash
snakemake --profile profiles/local --configfile projects/<name>/config.yaml enigma_qc --config 'subjects={"include":["13"]}'
```
This builds the QC webpages from subject 13 only. Put the target (`enigma_qc`) **before**
`--config`: everything after `--config` is read as settings. The next full run rebuilds the
webpages with every subject.

## 3. Full run

```bash
snakemake --profile profiles/local --configfile projects/<name>/config.yaml
```
This runs fMRIPrep and then, if `enigma_qc.scripts_dirs` is set, ENIGMA QC for every
subject, finishing with the QC webpages. Subjects that are already done are skipped. With
the default settings one fMRIPrep subject runs at a time; ENIGMA QC jobs (one CPU each)
can run alongside.

If one subject fails, the others still finish their current job, but Snakemake stops
starting new ones. Add `--keep-going` to keep processing the other subjects; the QC
webpages are only built once every subject's QC images exist.

Long runs: keep the computer awake (e.g. `caffeinate -i snakemake --profile profiles/local --configfile projects/<name>/config.yaml`
on macOS) and don't close Terminal.

### Checking that it's running

Open a **second** Terminal window (LOCAL) and go to the repository folder. None of these
commands affect the run.

**1. Watch the log live** — the most useful check:
```bash
tail -f /path/to/bids_project/derivatives/logs/fmriprep/sub-13.log
```
`tail -f` shows new lines as they are written. New lines = working. Press `Ctrl+C` to stop
watching (this does **not** stop the pipeline).
- Times in the log (e.g. `260928-18:43:38`) are in **UTC**, not your local time
  (US Eastern is 4–5 hours behind UTC).
- Some steps — especially FreeSurfer surface reconstruction — can print nothing for an
  hour or more. That alone doesn't mean it's stuck; use checks 2 and 3.

**2. Is the fMRIPrep container alive?**
```bash
docker ps
```
A line with `nipreps/fmriprep:<version>` and `Up … minutes` = running. Nothing listed = stopped.

**3. Is it doing work?**
```bash
docker stats --no-stream
```
`CPU %` above ~0% = computing. 100% means one CPU fully busy (normal for many steps;
up to `threads` × 100% when steps run in parallel). `MEM USAGE / LIMIT` shows memory used
against Docker's limit — if usage approaches the limit, see exit code 137 in
[troubleshooting.md](troubleshooting.md).

**4. Has it finished?**
```bash
ls <output_dir>/sub-13.html
```
The report is written at the very end, so if it exists, fMRIPrep is done. Folders like
`<output_dir>/sub-13/` appear earlier and don't mean it's finished.

The Terminal window where Snakemake runs also shows progress: `1 of 2 steps (50%) done`
after each job, and `Complete log` with no errors when everything is finished.

**How it ends:**
- **Success:** the subject log ends with `fMRIPrep finished successfully!` and the report exists.
- **Failure:** the Snakemake window shows `Error in rule fmriprep` and prints the subject
  log. The cause is usually in its last ~30 lines — see [troubleshooting.md](troubleshooting.md).
  Rerunning the same command resumes that subject.

## 4. Check the results

For each subject, open `<output_dir>/sub-<ID>.html` in a web browser — this is fMRIPrep's
visual QC report. Look at the brain mask, the tissue segmentation, and the surface
reconstruction figures for obvious errors. Output locations are listed in
[data-organization.md](data-organization.md).

Then open the ENIGMA QC webpages (default folder `derivatives/enigma_qc/`):
- `subcortical/ENIGMA_Subcortical_QC.html` and the per-structure pages
  (`ENIGMA_Thal_volume_QC.html`, …)
- `cortical/ENIGMA_Cortical_QC.html`

How to review them and where to record problems: [stages/enigma-qc.md](stages/enigma-qc.md#reviewing-the-qc-manual).
This visual review is the only manual step.

## 5. Clean up temporary files (optional)

fMRIPrep's temporary files (`work_root/sub-<ID>/`, 10–50 GB each) are kept after a run
so a crashed subject can resume where it stopped. Once you've checked a subject's
report, you can delete them.

Preview first (deletes nothing):
```bash
snakemake --profile profiles/local --configfile projects/<name>/config.yaml -n clean_work_all
```
Then:
```bash
snakemake --profile profiles/local --configfile projects/<name>/config.yaml clean_work_all
```

This replaces the old `rm -rf` step. It only deletes `work_root/sub-<ID>` folders, and only
for subjects whose report exists; it refuses anything that is a link, isn't exactly a
`sub-<ID>` folder directly inside `work_root`, or could be raw data. Each deletion is
recorded in `derivatives/logs/clean_work/sub-<ID>.log`. It never starts fMRIPrep.

## If a run was interrupted

Stopped with `Ctrl+C`, Terminal closed, computer restarted, power cut? **Run the same
command again.** That's all:

```bash
caffeinate -i snakemake --profile profiles/local --configfile projects/<name>/config.yaml
```

What the pipeline does for you on the rerun:
- Subjects that finished are skipped; the unfinished one is redone automatically.
- fMRIPrep reuses the steps it already finished (kept in `work_root`), so you lose
  little time.
- FreeSurfer's leftover lock files for that subject are removed (fMRIPrep would otherwise
  refuse to run for 24 hours).
- Half-made ENIGMA QC images are deleted and made again.

Only two situations need one extra command, and the message tells you exactly what to type:

| Message | Why | What to do |
|---|---|---|
| `Directory cannot be locked` | The previous run stopped abruptly (power loss, forced quit) and left Snakemake's lock behind — or another run really is still going in this folder. | Check nothing else is running (`python tools/check_requirements.py --quick` tells you), then `snakemake --profile profiles/local --configfile projects/<name>/config.yaml --unlock` and rerun. |
| `fMRIPrep for sub-XX is still running from an earlier run` | fMRIPrep kept running in Docker after its Terminal or VS Code closed. The pipeline won't start a second copy on the same files. | Wait for it to finish, or stop it with the `docker stop ...` command shown in the message, then rerun. |

## Re-running a subject

- **Crashed or stopped run:** see [If a run was interrupted](#if-a-run-was-interrupted) —
  run the same command again.
- **Redo a finished subject on purpose:** delete (or move) its report
  `<output_dir>/sub-<ID>.html` and run again. ⚠ This overwrites that subject's outputs.
- **After changing a setting in `config.yaml`:** Snakemake notices and offers to redo the
  affected subjects — check the dry run first, since this may redo every subject.
