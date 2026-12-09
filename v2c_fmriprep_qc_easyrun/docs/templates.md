# Templates

Blank files you copy and fill in. They live in `resources/templates/`.

## `config.yaml` — pipeline settings

- **Purpose:** one project's settings: where its data, results and license are, and how to run fMRIPrep.
- **Used by:** every stage (checked at every start, against `config/schema.yaml`).
- **Where the finished file goes:** `projects/<name>/config.yaml`, one per project.

Easiest: `bash tools/setup.sh` (asks for the BIDS folder and license and fills it in), or:
```bash
./pipeline new-project <name>
```
which copies the template to `projects/<name>/config.yaml` with `project_name` set; then
replace each `/full/path/to/...`.

| Field | Required | Format / allowed values | Example |
|---|---|---|---|
| `project_name` | yes | letters, digits, `_`, `-`; same as the folder name in `projects/` | `"MoonFlower"` |
| `bids_dir` | yes | full path to a folder containing `dataset_description.json` | `"/Users/me/study/bids_project"` |
| `output_root` | no | full path; `""` = `<bids_dir>/derivatives` | `""` |
| `output_dir`, `work_root` | no (advanced) | full paths; default `<output_root>/fmriprep`, `<output_root>/work/fmriprep` | (leave out) |
| `freesurfer_license` | yes | full path to an existing, non-empty file | `"/Users/me/licenses/license.txt"` |
| `subjects.include` | no | list of IDs without `sub-`; `[]` = all | `["13", "25"]` |
| `subjects.exclude` | no | list of IDs without `sub-` | `["39"]` |
| `test_subjects` | yes (for `test`) | list of IDs without `sub-` | `["13"]` |
| `fmriprep.version` | yes | exact version, not `latest` | `"25.1.1"` |
| `fmriprep.container_engine` | yes | `docker` or `apptainer` | `"docker"` |
| `fmriprep.docker_platform` | no | Docker platform | `"linux/amd64"` |
| `fmriprep.apptainer_image` | if apptainer | full path to `.sif` | `"/scratch/me/fmriprep-25.1.1.sif"` |
| `fmriprep.output_spaces` | yes | fMRIPrep space names, space-separated | `"fsaverage"` |
| `fmriprep.extra_args` | no | extra fMRIPrep options | `"--ignore slicetiming --anat-only"` |
| `fmriprep.threads` | yes | whole number of CPUs | `8` |
| `fmriprep.mem_mb` | yes | memory in MB | `16000` |
| `fmriprep.runtime` | yes | minutes | `720` |
| `enigma_qc.enabled` | no | `true` or `false` | `true` |
| `enigma_qc.scripts_dirs` | no | list of full folder paths; `[]` = bundled scripts | `[]` |
| `enigma_qc.matlab_cmd` | no | full path to `matlab`; `""` = automatic | `""` |
| `enigma_qc.modules` | no | `subcortical`, `cortical`, or both | `[subcortical, cortical]` |
| `enigma_qc.freesurfer_dir` | no | full path; `""` = automatic | `""` |
| `enigma_qc.qc_dir` | no | full path; `""` = `derivatives/enigma_qc` | `""` |
| `enigma_qc.threads` / `mem_mb` / `runtime` | no | numbers (CPUs, MB, minutes) | `1` / `4000` / `30` |
| `brain_stats.enabled` | no | `true` or `false` | `true` |
| `brain_stats.parcellations` | no | list of `aparc`, `aparc.DKTatlas`, `aparc.a2009s` | `[aparc]` |
| `clinical.workbook` | no | full path to the clinical workbook; `""` = upload in the screen | `"/Users/me/study/clinical.xlsx"` |

Full explanations: [configuration.md](configuration.md). The pipeline checks the required
fields, paths, license, version, and (when ENIGMA QC is on) the ENIGMA scripts and MATLAB at
startup, and names any problem in plain language.

A filled example is the repository's own `projects/pilot/config.yaml` (lab pilot dataset).

## `clinical_workbook.xlsx` — clinical data and assessments

- **Purpose:** your clinical/behavioral data and what each assessment measures, for the
  analyses (step 5 of the [step-by-step screen](gui.md)).
- **Used by:** `./pipeline gui`, step 5 (read-only; the pipeline never changes it).
- **Where the finished file goes:** anywhere you like; choose it in the screen (or put its full
  path in the project config as `clinical.workbook`). Step 5 also offers the template as a download.

```bash
cp resources/templates/clinical_workbook.xlsx /path/to/my_study_clinical.xlsx
```
Two tabs, with made-up example rows to replace. Include/exclude decisions are **not** in the
workbook: they're made in the screen's review step.

**Tab "Clinical Data"** — one row per subject:

| Column | Required | Format | Example |
|---|---|---|---|
| `subject_id` | yes | the BIDS subject number, with or without `sub-`; each subject once | `13`, `sub-13` |
| `age` | yes | number | `34` |
| `sex` | yes | any wording | `Female` |
| `race` | yes | any wording | `White` |
| `ethnicity` | yes | any wording | `Not Hispanic or Latino` |
| `years_of_education` | yes | number | `16` |
| one column per assessment score | for severity | the score; column name **exactly** as in "Clinical Assessments" | `HAMA` = `8`, `HAMD` = `6` |
| any other variables | no | numbers or text | `learner` = `non-learner` |

Column names are matched loosely (`Years of Education` = `years_of_education`).

**Tab "Clinical Assessments"** — one row per assessment:

| Column | Required | Format | Example |
|---|---|---|---|
| `assessment` | yes | the assessment's name = its column name in "Clinical Data" (same capitals and spaces) | `HAMD` |
| `min_score`, `max_score` | yes | lowest and highest possible score; max > min | `0`, `52` |
| `domain` | yes | e.g. `depression`, `anxiety`; lets you compare subjects who had different assessments | `depression` |
| `description` | no | free text | `Hamilton Depression Rating Scale, 17-item` |

For each assessment the screen adds `<assessment>_severity = (score − min_score) / (max_score − min_score)`,
a value from 0 (minimum) to 1 (maximum). A score outside min–max is reported and its severity left empty.
Keep IDs as text in Excel (the template does) so leading zeros aren't lost. The template is made by
`tools/make_clinical_template.py`.
