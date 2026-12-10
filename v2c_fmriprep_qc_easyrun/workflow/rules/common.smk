# =============================================================================
#  Shared setup: config validation and subject discovery.
#  Everything here runs at startup (including dry runs), so problems are
#  reported before any job starts.
# =============================================================================

import shlex
import shutil
import sys
from pathlib import Path

from snakemake.exceptions import WorkflowError
from snakemake.logging import logger


def _as_label(value) -> str:
    """Subject ID as a string without the 'sub-' prefix (YAML may read 13 as a number)."""
    return str(value).removeprefix("sub-")


def _is_inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def schema_problems(cfg: dict, schema_file: Path) -> list[str]:
    """Settings that don't match config/schema.yaml (misspelled names, wrong types), in plain words."""
    import jsonschema
    import yaml

    schema = yaml.safe_load(schema_file.read_text())
    problems = []
    for error in jsonschema.Draft202012Validator(schema).iter_errors(cfg):
        where = ".".join(str(part) for part in error.absolute_path) or "the file"
        if error.validator == "additionalProperties":
            unknown = sorted(set(error.instance) - set(error.schema.get("properties", {})))
            problems.append(f"unknown setting(s) {', '.join(unknown)} in {where} — misspelled? "
                            "Allowed settings are listed in docs/configuration.md.")
        elif error.validator == "required":
            problems.append(f"missing setting in {where}: {error.message.split(' is a required')[0]}.")
        elif error.validator == "enum":
            problems.append(f"{where} is {error.instance!r}; allowed: {', '.join(map(str, error.validator_value))}.")
        elif error.validator == "pattern":
            problems.append(f"{where} {error.instance!r} may only contain letters, digits, _ and -.")
        else:
            problems.append(f"{where}: {error.message}.")
    return problems


def resolve_output_paths(cfg: dict) -> None:
    """Fill in the derived output folders, so every stage uses the same layout:
    <output_root>/fmriprep, <output_root>/work/fmriprep, <output_root>/enigma_qc, <output_root>/logs.
    output_root defaults to <bids_dir>/derivatives; output_dir/work_root may override (advanced)."""
    root = cfg.get("output_root") or str(Path(cfg["bids_dir"]).expanduser() / "derivatives")
    cfg["output_root"] = str(Path(root).expanduser())
    cfg["output_dir"] = str(Path(cfg.get("output_dir") or f"{cfg['output_root']}/fmriprep").expanduser())
    cfg["work_root"] = str(Path(cfg.get("work_root") or f"{cfg['output_root']}/work/fmriprep").expanduser())


def resolve_mapping_config(cfg: dict, shared: Path) -> None:
    """Use the shared bids_pipeline/config.json unless the project sets its own
    bids_conversion.mapping_config (same rule as the GUI's resolve_mapping_config)."""
    conversion = cfg.get("bids_conversion")
    if isinstance(conversion, dict) and not str(conversion.get("mapping_config") or "").strip():
        conversion["mapping_config"] = str(shared)


def validate_config(cfg: dict) -> list[str]:
    """Return a list of plain-language problems with the config (empty if all is well)."""
    problems = []

    placeholders = [k for k in ("bids_dir", "freesurfer_license", "output_root") if "/full/path/to" in str(cfg.get(k, ""))]
    if placeholders:
        return [f"this project hasn't been set up yet: {', '.join(placeholders)} still show the template's "
                f"/full/path/to/... placeholder. Fill them in (python tools/fill_config.py --project "
                f"{cfg.get('project_name', '<name>')}), or edit {CONFIG_FILE}."]

    bids = Path(cfg["bids_dir"]).expanduser()
    conversion = cfg.get("bids_conversion") or {}
    conversion_enabled = str(conversion.get("enabled", False)).lower() in ("true", "1", "yes") or conversion.get("enabled") is True

    if conversion_enabled:
        for key in ("moon_source", "flower_source", "mapping_config"):
            value = str(conversion.get(key) or "")
            if not value:
                problems.append(f"bids_conversion.{key} is required when DICOM conversion is enabled.")
            elif key == "mapping_config":
                if not Path(value).expanduser().is_file():
                    problems.append(f"bids_conversion.mapping_config not found: '{value}'.")
            elif not Path(value).expanduser().is_dir():
                problems.append(f"bids_conversion.{key} source folder not found: '{value}'.")
    elif not (bids / "dataset_description.json").is_file():
        problems.append(
            f"bids_dir '{bids}' is not a BIDS dataset (no dataset_description.json found). "
            f"Check the 'bids_dir' path in {CONFIG_FILE}."
        )

    license_file = Path(cfg["freesurfer_license"]).expanduser()
    if not license_file.is_file() or license_file.stat().st_size == 0:
        problems.append(
            f"FreeSurfer license not found or empty: '{license_file}'. fMRIPrep cannot run without it. "
            "Get a free license at https://surfer.nmr.mgh.harvard.edu/registration.html "
            f"and set 'freesurfer_license' in {CONFIG_FILE}."
        )

    fmriprep = cfg["fmriprep"]
    if str(fmriprep["version"]).strip().lower() == "latest":
        problems.append(
            "fmriprep.version is 'latest'. Pin an exact version (e.g. \"25.1.1\") so results are reproducible."
        )

    engine = fmriprep["container_engine"]
    if engine == "docker":
        if shutil.which("docker") is None:
            problems.append(
                "container_engine is 'docker' but the 'docker' command was not found. "
                "Install Docker Desktop (see docs/installation.md) and make sure it is running."
            )
    elif engine == "apptainer":
        image = fmriprep.get("apptainer_image") or ""
        if not image or not Path(image).expanduser().is_file():
            problems.append(
                f"container_engine is 'apptainer' but fmriprep.apptainer_image ('{image}') is not an existing .sif file."
            )
    else:
        problems.append(f"fmriprep.container_engine must be 'docker' or 'apptainer', not '{engine}'.")

    # Output and work folders may live inside the BIDS dataset (under derivatives/),
    # but must never overlap each other or a subject's raw data folder.
    for key in ("bids_dir", "output_root", "freesurfer_license"):
        if not str(cfg[key]).startswith(("/", "~")):
            problems.append(f"{key} must be a full path starting with / (got '{cfg[key]}').")
    output_dir = Path(cfg["output_dir"]).expanduser().resolve()
    work_root = Path(cfg["work_root"]).expanduser().resolve()
    bids_resolved = bids.resolve()
    if _is_inside(output_dir, work_root) or _is_inside(work_root, output_dir):
        problems.append("output_dir and work_root must be separate folders (neither inside the other).")
    for name, folder in [("output_root", Path(cfg["output_root"]).expanduser().resolve()),
                         ("output_dir", output_dir), ("work_root", work_root)]:
        if folder == bids_resolved:
            problems.append(f"{name} must not be the BIDS dataset folder itself; use a folder under derivatives/.")
        elif _is_inside(folder, bids_resolved):
            first_part = folder.relative_to(bids_resolved).parts[0]
            if first_part.startswith("sub-"):
                problems.append(f"{name} '{folder}' is inside the raw subject folder '{first_part}'.")

    return problems


def container_options(fmriprep: dict) -> str:
    """Shell-quoted --image/--platform options for the wrapper, leaving out empty ones."""
    options = []
    if fmriprep.get("apptainer_image"):
        options += ["--image", fmriprep["apptainer_image"]]
    if fmriprep.get("docker_platform"):
        options += ["--platform", fmriprep["docker_platform"]]
    return shlex.join(options)


def discover_subjects(bids_dir: Path) -> list[str]:
    """Subject labels (without 'sub-') for every sub-* folder in the BIDS root."""
    return sorted(p.name.removeprefix("sub-") for p in bids_dir.glob("sub-*") if p.is_dir())


# --- Frozen releases ---------------------------------------------------------------
# Releases in the development repository's completed/<version>/ folders are frozen: running
# one would write logs and Snakemake records into it. (A release copied elsewhere runs normally.)
_pipeline_root = Path(workflow.basedir).resolve().parent
if _pipeline_root.parent.name == "completed" and (_pipeline_root.parent.parent / "tools" / "build_completed.sh").is_file():
    raise WorkflowError(
        f"This is a frozen release ({_pipeline_root}); releases in completed/ are never run or changed. "
        "Run from the main pipeline folder instead, or copy this folder somewhere else to use it as is."
    )


# --- Run validation ------------------------------------------------------------
# Settings come only from the project's config file (./pipeline passes it with --configfile),
# so one project's settings can never leak into another's.
CONFIG_FILE = workflow.configfiles[-1] if workflow.configfiles else ""
if not CONFIG_FILE:
    raise WorkflowError(
        "No project config given — nothing was run. Use ./pipeline (e.g. ./pipeline run -p myproject), "
        "or plain Snakemake with --configfile projects/<name>/config.yaml. Create a project with: "
        "./pipeline new-project <name>"
    )
_problems = [f"{CONFIG_FILE}: {p}" for p in schema_problems(config, Path(workflow.basedir).parent / "config" / "schema.yaml")]
if not _problems:
    resolve_output_paths(config)
    resolve_mapping_config(config, Path(workflow.basedir).parent.parent / "bids_pipeline" / "config.json")
    _problems = validate_config(config)
if _problems:
    raise WorkflowError(
        "Configuration problems found — nothing was run:\n  - " + "\n  - ".join(_problems)
    )

BIDS_DIR = str(Path(config["bids_dir"]).expanduser())
PROJECT = config["project_name"]
OUTPUT_ROOT = config["output_root"]
LOG_DIR = f"{OUTPUT_ROOT}/logs"          # logs live with the project's results, not in the pipeline folder
OUTPUT_DIR = str(Path(config["output_dir"]).expanduser())
WORK_ROOT = str(Path(config["work_root"]).expanduser())
FMRIPREP = dict(config["fmriprep"])

# CPUs and memory per subject: "auto" = decided from what Docker may use (tools/resources.py,
# the same calculation ./pipeline run uses for Snakemake's total budget).
sys.path.insert(0, str(Path(workflow.basedir).parent / "tools"))
import resources as _resources  # noqa: E402

RESOURCE_PLAN = _resources.plan(FMRIPREP.get("threads", "auto"), FMRIPREP.get("mem_mb", "auto"))
FMRIPREP["threads"], FMRIPREP["mem_mb"] = RESOURCE_PLAN["threads"], RESOURCE_PLAN["mem_mb"]
logger.info(f"[resources] {RESOURCE_PLAN['summary']}")
if RESOURCE_PLAN["tight"]:
    logger.warning("[resources] Docker may use less memory than one fMRIPrep subject needs (~8 GB + 2 GB margin); "
                   "it may be stopped partway ('exit 137'). Docker Desktop → Settings → Resources → Memory: raise it.")

# --- Subjects --------------------------------------------------------------------
CONVERSION = dict(config.get("bids_conversion") or {})
CONVERSION_ENABLED = str(CONVERSION.get("enabled", False)).lower() in ("true", "1", "yes") or CONVERSION.get("enabled") is True

if CONVERSION_ENABLED:
    raw_subjects = set()
    for key, source_key in (("moon", "moon_source"), ("flower", "flower_source")):
        listed = (CONVERSION.get("subjects") or {}).get(key)   # not listed = all found; [] = none
        if listed is not None:
            raw_subjects.update(str(s).removeprefix("sub-") for s in listed)
        else:
            source = Path(str(CONVERSION.get(source_key) or "")).expanduser()
            raw_subjects.update(p.name.removeprefix("sub-") for p in source.glob("sub-*") if p.is_dir())
            raw_subjects.update(p.name for p in source.iterdir() if p.is_dir() and not p.name.startswith("."))
    ALL_SUBJECTS = sorted(raw_subjects)
else:
    ALL_SUBJECTS = discover_subjects(Path(BIDS_DIR))

if not ALL_SUBJECTS:
    raise WorkflowError(
        f"No subject folders found for project '{PROJECT}'. "
        "Use subjects in bids_conversion or add sub-* folders to the selected raw source."
    )

_include = [_as_label(s) for s in config.get("subjects", {}).get("include") or []]
_exclude = [_as_label(s) for s in config.get("subjects", {}).get("exclude") or []]
TEST_SUBJECTS = [_as_label(s) for s in config.get("test_subjects") or []]

_unknown = sorted(set(_include + _exclude + TEST_SUBJECTS) - set(ALL_SUBJECTS))
if _unknown:
    raise WorkflowError(
        f"These subjects are listed in the config ({CONFIG_FILE}) or with --subjects, but have no folder in the BIDS dataset: "
        f"{', '.join('sub-' + s for s in _unknown)}. Found: {', '.join('sub-' + s for s in ALL_SUBJECTS)}."
    )

SUBJECTS = [s for s in (_include or ALL_SUBJECTS) if s not in _exclude]

_sessions = {s: sorted(p.name for p in Path(BIDS_DIR, f"sub-{s}").glob("ses-*") if p.is_dir()) for s in SUBJECTS}
logger.info(f"[pipeline] project '{PROJECT}' ({CONFIG_FILE}); results and logs in {OUTPUT_ROOT}")
logger.info(
    f"[pipeline] {len(SUBJECTS)} subject(s) selected: "
    + ", ".join(f"sub-{s}" + (f" ({', '.join(_sessions[s])})" if _sessions[s] else "") for s in SUBJECTS)
)

# --- Output path patterns ----------------------------------------------------------
REPORT = f"{OUTPUT_DIR}/sub-{{subject}}.html"
WORK_DIR = f"{WORK_ROOT}/sub-{{subject}}"
CLEAN_MARKER = f"{LOG_DIR}/clean_work/sub-{{subject}}.done"

# FreeSurfer inside fMRIPrep (unless extra_args has --fs-no-reconall). fMRIPrep can report success
# although FreeSurfer was skipped (seen when two subjects started at the same second; see
# docs/dev/troubleshooting-log.md), so FreeSurfer's own marker (RECON_DONE) is checked: right after
# fMRIPrep (the step fails without it) and by the freesurfer_check step, whose note (FREESURFER_OK, in
# the logs folder) ENIGMA QC and brain stats wait for.
# RECON_DONE must NOT be a declared output: Snakemake creates output folders before a step runs,
# and FreeSurfer then refuses to start ("re-run an existing subject").
FMRIPREP_FS_DIR = f"{OUTPUT_DIR}/sourcedata/freesurfer"
FREESURFER_IN_FMRIPREP = "--fs-no-reconall" not in (FMRIPREP.get("extra_args") or "")
RECON_DONE = f"{FMRIPREP_FS_DIR}/sub-{{subject}}/scripts/recon-all.done"
FREESURFER_OK = f"{LOG_DIR}/fmriprep/sub-{{subject}}.freesurfer_ok"
FSAVERAGE_MARKER = f"{FMRIPREP_FS_DIR}/fsaverage/surf/lh.white"
CONVERSION_MARKER = f"{LOG_DIR}/bids_conversion/all.done"
def find_dcm2bids(configured: str) -> str:
    """bids_conversion.dcm2bids if set; otherwise the 'dcm2bids' conda environment made by
    'Set up BIDS converter' (next to this run's own environment, or in ~/.conda/envs)."""
    if configured:
        return str(Path(configured).expanduser())
    for env in (Path(sys.prefix).parent / "dcm2bids", Path.home() / ".conda" / "envs" / "dcm2bids"):
        if (env / "bin" / "dcm2bids").is_file():
            return str(env / "bin" / "dcm2bids")
    return ""


DCM2BIDS = find_dcm2bids(str(CONVERSION.get("dcm2bids") or "").strip()) if CONVERSION_ENABLED else ""
if CONVERSION_ENABLED and not DCM2BIDS:
    raise WorkflowError(
        "DICOM conversion is turned on but dcm2bids was not found. Install it with 'Set up BIDS converter' "
        "on the GUI's Setup check step (or bash tools/setup.sh), or set bids_conversion.dcm2bids in "
        f"{CONFIG_FILE} to the dcm2bids program."
    )
CONVERSION_WRAPPER = str(Path(workflow.basedir).parent.parent / "bids_pipeline" / "convert_dicom_to_bids.py")

# Only subjects that already finished fMRIPrep and still have a work folder can be
# cleaned. Deciding this here (not via rule inputs) means asking for cleanup can
# never start an fMRIPrep run.
CLEANABLE_SUBJECTS = [
    s for s in SUBJECTS
    if Path(REPORT.format(subject=s)).is_file() and Path(WORK_DIR.format(subject=s)).is_dir()
]


wildcard_constraints:
    subject="[A-Za-z0-9]+",
