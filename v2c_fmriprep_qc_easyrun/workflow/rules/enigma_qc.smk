# =============================================================================
#  ENIGMA structural QC stage (added in v2_fmriprep_qc)
#
#  Turns FreeSurfer output from fMRIPrep into ENIGMA QC images and webpages:
#    derivatives/enigma_qc/subcortical/ENIGMA_Subcortical_QC.html (+ 7 per-structure pages)
#    derivatives/enigma_qc/cortical/ENIGMA_Cortical_QC.html
#  The ENIGMA scripts are used unmodified: MATLAB functions are called with paths
#  as arguments, and the webpage scripts are run from temporary cleaned copies.
#  Stage documentation: docs/stages/enigma-qc.md
# =============================================================================

import glob
import re
import shlex
import shutil
from pathlib import Path

ENIGMA_MODULES = ("subcortical", "cortical")
ENIGMA_ROIS = ("Thal", "Caud", "Put", "Pall", "Hip", "Amyg", "NAcc")

# ENIGMA files each module needs, as glob patterns searched in scripts_dirs.
# The subcortical webpage script is matched loosely because copies circulate
# under odd names (e.g. "make_subcortical_ENIGMA_QC_webpage.sh .txt").
ENIGMA_REQUIRED_FILES = {
    "subcortical": {
        "matlab_function": "func_make_subcorticalFS_ENIGMA_QC.m",
        "load_mgh": "load_mgh.m",
        "strlen": "strlen.m",            # FreeSurfer helper called by load_mgh.m
        "webpage_script": "make_subcortical_ENIGMA_QC_webpage.sh*",
    },
    "cortical": {
        "matlab_function": "func_make_corticalpngs_ENIGMA_QC.m",
        "load_mgh": "load_mgh.m",
        "strlen": "strlen.m",            # FreeSurfer helper called by load_mgh.m
        "color_table": "FScortical_RGB.txt",
        "webpage_script": "make_ENIGMA_QC_webpage.sh",
    },
}


def find_enigma_file(dirs: list[Path], pattern: str) -> Path | None:
    """First file matching pattern in dirs, searched in the order listed."""
    for folder in dirs:
        matches = sorted(p for p in folder.glob(pattern) if p.is_file())
        if matches:
            return matches[0]
    return None


def find_matlab(configured: str) -> str | None:
    """MATLAB program: config value, else `matlab` on PATH, else newest macOS install."""
    if configured:
        found = shutil.which(configured) or (configured if Path(configured).is_file() else None)
        return found
    on_path = shutil.which("matlab")
    if on_path:
        return on_path
    installs = sorted(glob.glob("/Applications/MATLAB_R*.app/bin/matlab"))
    return installs[-1] if installs else None


def subcortical_pngs(subject_dir: str) -> list[str]:
    """Exact files func_make_subcorticalFS_ENIGMA_QC.m writes for one subject."""
    names = []
    for view in ("Axial", "Coronal", "Sagittal"):
        for pct in ("20", "40", "60", "80"):
            names += [f"Subcortical_set_{view}_{pct}.png", f"Subcortical_set_{view}_70_{pct}.png"]
    for roi in ENIGMA_ROIS:
        for view in ("Axial", "Coronal", "Sagittal"):
            for pct in ("25", "50", "75"):
                names += [f"{roi}_{view}_{pct}.png", f"{roi}_{view}_70_{pct}.png"]
    return [f"{subject_dir}/{n}" for n in names]


def cortical_pngs(subject_dir: str) -> list[str]:
    """Exact files func_make_corticalpngs_ENIGMA_QC.m writes for one subject."""
    names = []
    for view in ("Axial", "Coronal"):
        for pct in ("10", "20", "40", "50", "60", "80", "85", "90"):
            names += [f"Cortical_set_{view}_{pct}.png", f"Cortical_set_{view}_70_{pct}.png"]
    return [f"{subject_dir}/{n}" for n in names]


ENIGMA_PNGS = {"subcortical": subcortical_pngs, "cortical": cortical_pngs}
ENIGMA_WEBPAGES = {
    "subcortical": ["ENIGMA_Subcortical_QC.html"] + [f"ENIGMA_{r}_volume_QC.html" for r in ENIGMA_ROIS],
    "cortical": ["ENIGMA_Cortical_QC.html"],
}


# --- Settings (all optional) ------------------------------------------------------
_eqc = config.get("enigma_qc") or {}
# A config without an enigma_qc section (e.g. from v1_fmriprep) keeps QC off.
# --config on the command line gives "true"/"false" as text; bool("false") would be True.
ENIGMA_QC_ENABLED = str(_eqc.get("enabled", False)).strip().lower() in ("true", "yes", "1")
# The ENIGMA scripts ship with the pipeline in required_tools/enigma_qc/;
# scripts_dirs only needs setting to use different copies.
BUNDLED_ENIGMA_DIR = Path(workflow.basedir).parent / "required_tools" / "enigma_qc"
ENIGMA_SCRIPTS_DIRS = [Path(d).expanduser() for d in (_eqc.get("scripts_dirs") or [])] or [BUNDLED_ENIGMA_DIR]
ENIGMA_MODULES_ON = list(_eqc.get("modules") or ENIGMA_MODULES)

# FreeSurfer runs inside fMRIPrep, which writes it to <output_dir>/sourcedata/freesurfer.
FREESURFER_DIR = str(Path(_eqc.get("freesurfer_dir") or f"{OUTPUT_DIR}/sourcedata/freesurfer").expanduser())
FREESURFER_OVERRIDDEN = bool(_eqc.get("freesurfer_dir"))
# QC output sits next to the fMRIPrep output: <derivatives>/enigma_qc.
ENIGMA_QC_DIR = str(Path(_eqc.get("qc_dir") or f"{OUTPUT_ROOT}/enigma_qc").expanduser())

# The ENIGMA FreeSurfer wrapper uses the intensity-normalized T1 (orig_nu.mgz).
FS_T1 = f"{FREESURFER_DIR}/sub-{{subject}}/mri/orig_nu.mgz"
FS_LABELS = f"{FREESURFER_DIR}/sub-{{subject}}/mri/aparc+aseg.mgz"

ENIGMA_FILES = {}
MATLAB = None

if not ENIGMA_QC_ENABLED:
    logger.info(
        f"[enigma_qc] ENIGMA QC is off (enigma_qc.enabled is not true in {CONFIG_FILE}). "
        "Only fMRIPrep will run."
    )
else:
    _eqc_problems = []

    _bad_modules = [m for m in ENIGMA_MODULES_ON if m not in ENIGMA_MODULES]
    if _bad_modules or not ENIGMA_MODULES_ON:
        _eqc_problems.append(
            f"enigma_qc.modules must list one or both of {', '.join(ENIGMA_MODULES)}; got {ENIGMA_MODULES_ON}."
        )

    _missing_dirs = [str(d) for d in ENIGMA_SCRIPTS_DIRS if not d.is_dir()]
    if _missing_dirs:
        _eqc_problems.append(
            f"ENIGMA scripts folder(s) not found: {', '.join(_missing_dirs)}. "
            f"Check enigma_qc.scripts_dirs in {CONFIG_FILE}, or leave it empty to use the "
            "scripts bundled in required_tools/enigma_qc/."
        )
    else:
        for module in ENIGMA_MODULES_ON:
            for role, pattern in ENIGMA_REQUIRED_FILES.get(module, {}).items():
                found = find_enigma_file(ENIGMA_SCRIPTS_DIRS, pattern)
                if found is None:
                    _eqc_problems.append(
                        f"{module} QC needs '{pattern.rstrip('*')}', which is not in any ENIGMA scripts folder "
                        f"({', '.join(str(d) for d in ENIGMA_SCRIPTS_DIRS)}). The bundled copy is in "
                        "required_tools/enigma_qc/; restore it from git or copy it into one of those folders."
                    )
                ENIGMA_FILES[(module, role)] = str(found) if found else ""

    MATLAB = find_matlab(_eqc.get("matlab_cmd") or "")
    if MATLAB is None:
        _eqc_problems.append(
            f"MATLAB was not found. Install MATLAB, or set enigma_qc.matlab_cmd in {CONFIG_FILE} "
            "to the full path of the matlab program (e.g. /Applications/MATLAB_R2023b.app/bin/matlab)."
        )

    _qc_dir = Path(ENIGMA_QC_DIR).resolve()
    _bids = Path(BIDS_DIR).resolve()
    if _qc_dir == _bids or (_is_inside(_qc_dir, _bids) and _qc_dir.relative_to(_bids).parts[0].startswith("sub-")):
        _eqc_problems.append(f"enigma_qc.qc_dir '{_qc_dir}' must not be the BIDS folder or inside a raw sub-* folder.")
    for _name, _other in [("output_dir", OUTPUT_DIR), ("work_root", WORK_ROOT)]:
        _other = Path(_other).resolve()
        if _is_inside(_qc_dir, _other) or _is_inside(_other, _qc_dir):
            _eqc_problems.append(f"enigma_qc.qc_dir must be separate from {_name} ({_other}).")

    if FREESURFER_OVERRIDDEN and not Path(FREESURFER_DIR).is_dir():
        _eqc_problems.append(f"enigma_qc.freesurfer_dir '{FREESURFER_DIR}' does not exist.")

    # ENIGMA's load_mgh.m unzips each .mgz with an unquoted shell command, so a space or
    # shell character in the FreeSurfer path makes it fail silently.
    _unsafe = sorted(set(re.findall(r"[^A-Za-z0-9._/+@:,=-]", FREESURFER_DIR)))
    if _unsafe:
        _eqc_problems.append(
            f"The FreeSurfer folder path '{FREESURFER_DIR}' contains characters the ENIGMA scripts "
            f"can't handle ({' '.join(repr(c) for c in _unsafe)}). Rename the folders on that path "
            "to use only letters, numbers, '-', '_' and '.'."
        )

    if _eqc_problems:
        raise WorkflowError(
            "ENIGMA QC configuration problems found — nothing was run:\n  - " + "\n  - ".join(_eqc_problems)
        )

    # Report each subject's FreeSurfer status so incomplete subjects are never skipped silently.
    _fs_ready, _fs_pending, _fs_incomplete = [], [], []
    for s in SUBJECTS:
        t1, labels = FS_T1.format(subject=s), FS_LABELS.format(subject=s)
        if Path(t1).is_file() and Path(labels).is_file():
            _fs_ready.append(f"sub-{s}")
        elif Path(REPORT.format(subject=s)).is_file() or FREESURFER_OVERRIDDEN:
            _fs_incomplete.append(f"sub-{s}")
        else:
            _fs_pending.append(f"sub-{s}")
    logger.info(
        f"[enigma_qc] MATLAB: {MATLAB}. Modules: {', '.join(ENIGMA_MODULES_ON)}. "
        f"FreeSurfer ready: {', '.join(_fs_ready) or 'none'}; "
        f"waiting for fMRIPrep: {', '.join(_fs_pending) or 'none'}."
    )
    if _fs_incomplete:
        logger.warning(
            f"[enigma_qc] WARNING: FreeSurfer output is incomplete (missing mri/orig_nu.mgz or "
            f"mri/aparc+aseg.mgz) for: {', '.join(_fs_incomplete)}. Their QC jobs will fail until "
            f"FreeSurfer is complete. Folder checked: {FREESURFER_DIR}"
        )

_eqc_resources = {
    "threads": int(_eqc.get("threads") or 1),
    "mem_mb": int(_eqc.get("mem_mb") or 4000),
    "runtime": int(_eqc.get("runtime") or 30),
}


def enigma_qc_webpages() -> list[str]:
    """Final outputs of this stage (empty when ENIGMA QC is off)."""
    if not ENIGMA_QC_ENABLED:
        return []
    return [f"{ENIGMA_QC_DIR}/{m}/{page}" for m in ENIGMA_MODULES_ON for page in ENIGMA_WEBPAGES[m]]


def copy_color_table_cmd(color_table: str) -> str:
    """Shell command copying the cortical color table into the job's temporary folder
    ($tmp); a no-op (':') for modules that don't use one."""
    return f'cp {shlex.quote(color_table)} "$tmp/"' if color_table else ":"


def enigma_subject_inputs(wildcards) -> list[str]:
    """Run QC after fMRIPrep: depend on its report, or on the FreeSurfer files directly
    when enigma_qc.freesurfer_dir points to FreeSurfer output made elsewhere."""
    if FREESURFER_OVERRIDDEN:
        return [FS_T1.format(subject=wildcards.subject), FS_LABELS.format(subject=wildcards.subject)]
    # FreeSurfer's own "finished" marker, not only the report: fMRIPrep can report success with
    # FreeSurfer skipped, and asking for the marker makes such a subject be redone first.
    return [REPORT.format(subject=wildcards.subject)] + (
        [FREESURFER_OK.format(subject=wildcards.subject)] if FREESURFER_IN_FMRIPREP else [])


# --- Rules -----------------------------------------------------------------------

rule enigma_qc_check:
    """Once per run setup: start MATLAB and confirm the ENIGMA functions and toolboxes it needs."""
    output:
        f"{LOG_DIR}/enigma_qc/matlab_check.txt",
    log:
        f"{LOG_DIR}/enigma_qc/matlab_check.log",
    threads: 1
    resources:
        mem_mb=2000,
        runtime=10,
    params:
        matlab=MATLAB,
        runner_dir=f"{workflow.basedir}/scripts",
        scripts_dirs=":".join(str(d) for d in ENIGMA_SCRIPTS_DIRS),
        modules=",".join(ENIGMA_MODULES_ON),
    shell:
        """
        ENIGMA_QC_RUNNER_DIR={params.runner_dir:q} \
        ENIGMA_QC_SCRIPTS_DIRS={params.scripts_dirs:q} \
        ENIGMA_QC_MODULES={params.modules:q} \
        ENIGMA_QC_REPORT="$(cd "$(dirname {output:q})" && pwd)/$(basename {output:q})" \
            {params.matlab:q} -batch "addpath(getenv('ENIGMA_QC_RUNNER_DIR')); enigma_qc_check" \
            > {log:q} 2>&1
        """


for _module in ENIGMA_MODULES_ON if ENIGMA_QC_ENABLED else []:

    rule:
        name:
            f"enigma_{_module}_pngs"
        input:
            subject=enigma_subject_inputs,
            # ancient(): the check must have run first, but a newer check alone never remakes the images.
            check=ancient(f"{LOG_DIR}/enigma_qc/matlab_check.txt"),
        output:
            ENIGMA_PNGS[_module](f"{ENIGMA_QC_DIR}/{_module}/sub-{{subject}}"),
        log:
            f"{LOG_DIR}/enigma_qc_{_module}/sub-{{subject}}.log",
        threads: _eqc_resources["threads"]
        resources:
            mem_mb=_eqc_resources["mem_mb"],
            matlab=1,       # one MATLAB job at a time (license and memory); budget set by ./pipeline
            runtime=_eqc_resources["runtime"],
        params:
            matlab=MATLAB,
            module=_module,
            runner_dir=f"{workflow.basedir}/scripts",
            scripts_dirs=":".join(str(d) for d in ENIGMA_SCRIPTS_DIRS),
            # Built here rather than with {...:q} in the shell: an empty value would vanish
            # from the command ("[ -n ]" is true) and cp would fail with exit code 64.
            copy_color_table=copy_color_table_cmd(ENIGMA_FILES.get((_module, "color_table"), "")),
            qc_dir=f"{ENIGMA_QC_DIR}/{_module}",
            t1=FS_T1,
            labels=FS_LABELS,
        shell:
            # MATLAB starts (-sd) in a temporary folder so nothing is written to the ENIGMA
            # folder; the cortical function reads FScortical_RGB.txt from its current folder.
            """
            tmp=$(mktemp -d)
            trap 'rm -rf "$tmp"' EXIT
            {params.copy_color_table}
            mkdir -p {params.qc_dir:q}
            ENIGMA_QC_RUNNER_DIR={params.runner_dir:q} \
            ENIGMA_QC_SCRIPTS_DIRS={params.scripts_dirs:q} \
            ENIGMA_QC_MODULE={params.module:q} \
            ENIGMA_QC_OUT_DIR={params.qc_dir:q} \
            ENIGMA_QC_SUBJECT=sub-{wildcards.subject} \
            ENIGMA_QC_T1={params.t1:q} \
            ENIGMA_QC_LABELS={params.labels:q} \
                {params.matlab:q} -sd "$tmp" -batch "addpath(getenv('ENIGMA_QC_RUNNER_DIR')); run_enigma_qc" \
                > {log:q} 2>&1
            """

    rule:
        name:
            f"enigma_{_module}_webpage"
        input:
            lambda wildcards, m=_module: [
                png for s in SUBJECTS for png in ENIGMA_PNGS[m](f"{ENIGMA_QC_DIR}/{m}/sub-{s}")
            ],
        output:
            [f"{ENIGMA_QC_DIR}/{_module}/{page}" for page in ENIGMA_WEBPAGES[_module]],
        log:
            f"{LOG_DIR}/enigma_qc_{_module}/webpage.log",
        threads: 1
        resources:
            mem_mb=500,
            runtime=10,
        params:
            script=f"{workflow.basedir}/scripts/make_enigma_webpage.sh",
            enigma_script=ENIGMA_FILES.get((_module, "webpage_script"), ""),
            qc_dir=f"{ENIGMA_QC_DIR}/{_module}",
        shell:
            "bash {params.script:q} {params.enigma_script:q} {params.qc_dir:q} {output:q} > {log:q} 2>&1"


rule enigma_qc:
    """Target: all ENIGMA QC webpages (runs fMRIPrep first where needed)."""
    input:
        enigma_qc_webpages(),
