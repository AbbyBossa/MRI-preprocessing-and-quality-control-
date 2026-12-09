# Configuration: one file per project

Each project (a study or dataset) has **one** settings file: `projects/<name>/config.yaml`.
That's the one file you edit for it. The pipeline code is shared by all projects; nothing
project-specific lives anywhere else, so projects can't overwrite each other.

- **Create a project:** `bash tools/setup.sh` (asks the questions and fills in the file), or
  `./pipeline new-project <name>` (copies the template `resources/templates/config.yaml`; then
  replace each `/full/path/to/...`). See [templates.md](templates.md).
- **See your projects:** `./pipeline projects`
- **Use one:** `./pipeline run -p <name>` (or `dryrun`, `status`, ...). With only one project,
  `-p` isn't needed.
- Settings are checked against `config/schema.yaml` every time the pipeline starts: a
  misspelled setting name or an invalid value is reported in plain language.

Upgrading from v2b (which used one `config/config.yaml`): create a project with setup or
`./pipeline new-project`, copy your settings into it, then run `./pipeline keep-results -p <name>`
once so subjects that already finished fMRIPrep aren't redone (see [running.md](running.md)).

- Write full paths (starting with `/`). Paths may contain spaces; the pipeline quotes them.
- Subject IDs are written **without** `sub-`: `"13"`, not `"sub-13"`.
- To run only some subjects once, without editing the file: `./pipeline run --subjects 13 25`

The pipeline checks this file every time it starts (even for a dry run) and stops with a
plain-language message if something is wrong. Nothing runs until the problems are fixed.

## Paths

| Key | Meaning | Checked at startup |
|---|---|---|
| `project_name` | Short name of the project: letters, digits, `_`, `-`. Must match its folder in `projects/`. Used in messages, run records and the output folder's owner note. | pattern; same as the folder |
| `bids_dir` | Root of your BIDS dataset (the folder containing `dataset_description.json` and the `sub-*` folders). Only read, never changed. | must contain `dataset_description.json` |
| `output_root` | Where **all** of this project's results go. Empty (`""`) = `<bids_dir>/derivatives` (recommended). Inside it: `fmriprep/` (results), `work/fmriprep/` (temporary files, 10–50 GB per subject; delete with [cleanup](running.md#5-clean-up-temporary-files-optional)), `enigma_qc/`, and `logs/`. | full path; not inside a `sub-*` folder. One output folder belongs to one project and pipeline folder (`.pipeline_owner` note inside it); another project writing there is refused unless you add `--force`. |
| `output_dir`, `work_root` | *Advanced, optional.* Override the fMRIPrep results / temporary folders (default `<output_root>/fmriprep`, `<output_root>/work/fmriprep`). | must not overlap each other or a `sub-*` folder |
| `freesurfer_license` | Full path to your FreeSurfer `license.txt`. | must exist and not be empty |

## Subjects

| Key | Meaning |
|---|---|
| `subjects.include` | Only process these subjects. Empty (`[]`) = every `sub-*` folder found. |
| `subjects.exclude` | Never process these subjects (applied after `include`). |
| `test_subjects` | Subjects run by the `test` target. Use it to try changes before the full dataset. |

Every ID listed must have a folder in `bids_dir`; otherwise startup stops and lists the IDs it found.
Subjects are found from the folders, **not** from `participants.tsv`.

## fMRIPrep

| Key | Default | Meaning |
|---|---|---|
| `fmriprep.version` | `"25.1.1"` | fMRIPrep version. Must be an exact version, never `latest`, so results are reproducible. Must match the container you downloaded. |
| `fmriprep.container_engine` | `"docker"` | `docker` on your own computer, `apptainer` on the cluster. |
| `fmriprep.docker_platform` | `"linux/amd64"` | Docker only. fMRIPrep is built for Intel/AMD; leave as is. |
| `fmriprep.apptainer_image` | `""` | Apptainer only: full path to the `.sif` file. |
| `fmriprep.output_spaces` | `"fsaverage"` | ⚠ Scientific setting. Which template "spaces" results are written in; several can be listed separated by spaces. |
| `fmriprep.extra_args` | `"--ignore slicetiming --anat-only"` | ⚠ Scientific setting. Extra fMRIPrep options. `--anat-only` = only anatomical scans are processed (functional/BOLD scans are **not**). `--ignore slicetiming` = skip slice-timing correction. |
| `fmriprep.threads` | `auto` | CPUs per subject; also passed to fMRIPrep (`--nprocs`). `auto` = Docker's CPUs shared equally among the subjects that run side by side (see below). A number fixes it (the original pipeline used `8`). |
| `fmriprep.mem_mb` | `auto` | Memory per subject in MB; also passed to fMRIPrep (`--mem-mb`). `auto` = about 9 GB each when several subjects fit, otherwise up to 16 GB. A number fixes it (original: `16000`). |
| `fmriprep.runtime` | `720` | Time limit per subject in minutes (12 h). Used on the cluster. |

⚠ **Scientific settings** change what the results mean. The defaults were carried over
unchanged from the original pipeline (SOP v1.0, May 2026). Agree changes with your PI/team, and note them in the
[changelog](../CHANGELOG.md).

**How many subjects run at once (`auto`).** The real limit on a Mac is what Docker Desktop may
use (Settings → Resources), not the Mac's total memory. At every start the pipeline asks Docker,
keeps 2 GB spare, gives each subject at least 8 GB, and runs as many subjects **side by side** as
fit; `./pipeline run` gives Snakemake that total, so it never starts more. MATLAB (ENIGMA QC) jobs
run one at a time. The choice is printed (`[resources] 4 subject(s) at once, 4 CPUs and 9 GB each
(Docker may use 40 GB / 16 CPUs)`) and shown in the screen's setup check. Examples: Docker 24 GB /
16 CPUs → 2 at once; 40 GB / 16 CPUs → 4 at once; 12 GB / 8 CPUs (16 GB Mac) → 1 at a time.
Give Docker more memory to run more at once (leave ~8 GB for macOS). Fewer CPUs per subject can
change results in the last decimal places (some registration steps aren't bit-identical across
thread counts), so keep one setting within a study; the values used are in each subject's log.

## ENIGMA QC

Added in v2_fmriprep_qc. Details: [stages/enigma-qc.md](stages/enigma-qc.md).
**Nothing needs to be filled in**: the ENIGMA scripts are bundled and MATLAB and the
FreeSurfer folder are found automatically. A config without an `enigma_qc` section (e.g. from
v1_fmriprep) still works — QC is simply off.

| Key | Default | Meaning |
|---|---|---|
| `enigma_qc.enabled` | `true` in the template (off if the section is missing) | Run ENIGMA QC. Set `false` to run fMRIPrep only. |
| `enigma_qc.scripts_dirs` | `[]` | Empty = the ENIGMA scripts bundled in `required_tools/enigma_qc/`. List your own folder(s) only to use other copies; each needed file is looked for in them in the order listed. Checked at startup. |
| `enigma_qc.matlab_cmd` | `""` | Full path to the `matlab` program. Empty = found automatically (`matlab` on the PATH, then the newest `/Applications/MATLAB_R*.app`). |
| `enigma_qc.modules` | `[subcortical, cortical]` | Which QC to make. Use `[subcortical]` if you don't have the Image Processing Toolbox. |
| `enigma_qc.freesurfer_dir` | `""` | FreeSurfer subjects folder. Empty = `<output_dir>/sourcedata/freesurfer` (where fMRIPrep puts it). Set it only to QC FreeSurfer output made outside this pipeline. |
| `enigma_qc.qc_dir` | `""` | Where QC images and webpages go. Empty = `enigma_qc/` next to `output_dir` (e.g. `derivatives/enigma_qc`). Must be separate from `output_dir` and `work_root`. |
| `enigma_qc.threads` / `mem_mb` / `runtime` | `1` / `4000` / `30` | Resources for each MATLAB job (one per subject per module). The ENIGMA scripts use one CPU; 4 GB and 30 min are comfortable for one subject. |

## Brain measures

Added in v2c. Details: [stages/brain-stats.md](stages/brain-stats.md). Nothing needs to be filled in.

| Key | Default | Meaning |
|---|---|---|
| `brain_stats.enabled` | `true` | Make the FreeSurfer brain-measure tables (volumes incl. ICV, cortical measures). |
| `brain_stats.parcellations` | `[aparc]` | Cortical atlas(es): `aparc` (Desikan-Killiany, used by ENIGMA), `aparc.DKTatlas`, `aparc.a2009s`. |

## Clinical statistics

Added in v2c. Details: [stages/clinical-stats.md](stages/clinical-stats.md).

| Key | Default | Meaning |
|---|---|---|
| `clinical.workbook` | `""` | Full path to the clinical workbook opened by `./pipeline gui`. Empty = upload it in the screen. Read-only. |
