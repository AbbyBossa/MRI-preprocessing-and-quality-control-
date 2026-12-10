"""
gui/pipeline_api.py — what the wizard needs from the pipeline, without any screen code.

Checks (tools and computer), projects (list / read / create), BIDS folder checks, starting and
stopping runs (through ./pipeline, so the wizard and the command line behave the same), and
per-subject progress with a time estimate. Everything is found relative to the pipeline folder
or the project's config, so it works for any user on any Mac (and Linux).
"""

import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
import json

import yaml

PIPE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_HOURS_PER_SUBJECT = 4.5     # fMRIPrep with FreeSurfer on an Apple Silicon Mac (emulated)

sys.path.insert(0, str(PIPE_DIR / "tools"))
from run_status import summarize  # noqa: E402  (same log reading as ./pipeline status)
import resources  # noqa: E402  (same CPU/memory plan as ./pipeline run)
import fill_config  # noqa: E402  (same comment-keeping config edits as setup)


# ---- tools and computer ---------------------------------------------------------------------

@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""
    fix: str = ""            # what to do, in plain words
    action: str = ""         # a button the screen can offer: open_docker, open_matlab, pull_image
    required: bool = True


def env_paths() -> dict[str, str]:
    """Paths found by tools/pipeline_env.sh (it writes .pipeline_env); runs it first if needed."""
    subprocess.run(["bash", str(PIPE_DIR / "tools" / "pipeline_env.sh")], capture_output=True, cwd=PIPE_DIR)
    values = {}
    cache = PIPE_DIR / ".pipeline_env"
    if cache.is_file():
        for line in cache.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"')
    return values


def run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=PIPE_DIR)
    except (OSError, subprocess.TimeoutExpired) as problem:
        return subprocess.CompletedProcess(cmd, 1, "", str(problem))


def computer_memory_gb() -> float:
    if platform.system() == "Darwin":
        out = run(["sysctl", "-n", "hw.memsize"]).stdout.strip()
        return int(out) / 1024 ** 3 if out.isdigit() else 0.0
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except (ValueError, OSError):
        return 0.0


def fmriprep_version() -> str:
    """The version the template asks for (projects may differ; checked again at the project step)."""
    template = yaml.safe_load((PIPE_DIR / "resources" / "templates" / "config.yaml").read_text())
    return str(template["fmriprep"]["version"])


def system_checks() -> list[Check]:
    """Everything the computer needs before a project can run, with what to do if it's missing."""
    paths = env_paths()
    checks = []
    snakemake = paths.get("SNAKEMAKE", "")
    checks.append(Check("Snakemake (the pipeline's engine)", bool(snakemake) and Path(snakemake).is_file(),
                        snakemake, "Run the setup once in Terminal:  bash tools/setup.sh"))

    conda_text = str(paths.get("CONDA_BASE", "")).strip()
    conda_base = Path(conda_text) if conda_text else None
    conda = Path(conda_text) / "bin" / "conda" if conda_text else None
    conda_ok = bool(conda and conda.is_file())
    bids_env_candidates = []
    if paths.get("CONDA_BASE"):
        bids_env_candidates.append(Path(paths["CONDA_BASE"]) / "envs" / "dcm2bids")
    bids_env_candidates.append(Path.home() / ".conda" / "envs" / "dcm2bids")
    bids_env = next((p for p in bids_env_candidates if (p / "bin" / "dcm2bids").is_file()), None)
    dcm2bids = bids_env / "bin" / "dcm2bids" if bids_env else None
    dcm2niix = bids_env / "bin" / "dcm2niix" if bids_env else None

    checks.append(Check("Conda (for DICOM conversion)", conda_ok,
                        str(conda) if conda_ok else "",
                        "Install Miniforge or another Conda distribution, then press 'Check again'.",
                        required=False))
    checks.append(Check("dcm2bids and dcm2niix",
                        bool(dcm2bids and dcm2niix and dcm2bids.is_file() and dcm2niix.is_file()),
                        str(dcm2bids.parent) if dcm2bids else "",
                        "Install the BIDS converter environment from bids_pipeline/environment.yaml.",
                        action="setup_bids" if conda_ok and not (dcm2bids and dcm2niix and dcm2bids.is_file() and dcm2niix.is_file()) else "",
                        required=False))
    docker = paths.get("DOCKER", "")
    if not docker:
        checks.append(Check("Docker Desktop installed", False, "",
                            "Install Docker Desktop (free for education): https://www.docker.com/products/docker-desktop/ "
                            "— or run  bash tools/setup.sh  which downloads it. Then check again."))
    else:
        # `docker info` exits 0 even when it can't reach Docker, so "running" = it reports a server version.
        info = run([docker, "info", "--format", "{{.ServerVersion}} {{.MemTotal}} {{.NCPU}}"], timeout=20)
        fields = info.stdout.split()
        running = info.returncode == 0 and len(fields) == 3 and fields[0] not in ("", "<no", "0")
        checks.append(Check("Docker Desktop running", running, docker,
                            "Open Docker Desktop and wait until it says 'Engine running', then check again.",
                            action="open_docker"))
        if running:
            mem_bytes, cpus = fields[1], fields[2]
            docker_gb, total_gb = int(mem_bytes) / 1024 ** 3, computer_memory_gb()
            plan = resources.plan("auto", "auto", int(mem_bytes) // 1024 ** 2, int(cpus))
            suggested_gb = max(8, int(total_gb) - 8)          # leave ~8 GB for macOS and other programs
            better = resources.plan("auto", "auto", suggested_gb * 1024, int(cpus))
            enough = not plan["tight"]
            detail = f"{plan['summary']}; this computer has {total_gb:.0f} GB"
            if enough and better["parallel"] > plan["parallel"]:
                detail += (f". Tip: give Docker {suggested_gb} GB (Docker Desktop → Settings → Resources → Memory) "
                           f"to run {better['parallel']} subjects at once instead of {plan['parallel']}")
            checks.append(Check("Memory and CPUs for fMRIPrep", enough, detail,
                                f"Docker Desktop → Settings → Resources → Memory: set at least 10 GB "
                                f"(recommended: {suggested_gb} GB), Apply & restart, then check again."))
            image = f"nipreps/fmriprep:{fmriprep_version()}"
            have = run([docker, "image", "inspect", image], timeout=20).returncode == 0
            pulling = bool(run(["pgrep", "-f", f"docker pull.*{image}"]).stdout.strip())
            checks.append(Check(f"fMRIPrep {fmriprep_version()} downloaded", have,
                                "downloading now…" if pulling and not have else image,
                                "Download it (about 7 GB, once; can take 30+ minutes). You can keep going meanwhile; "
                                "the first run would also download it.", action="" if pulling else "pull_image",
                                required=False))
    matlab = paths.get("MATLAB", "")
    checks.append(Check("MATLAB (for ENIGMA QC images)", bool(matlab), matlab,
                        "Install MATLAB R2022b or newer with the Image Processing Toolbox (institutional license), "
                        "open it once to sign in, then check again. Without it, ENIGMA QC is skipped.",
                        action="open_matlab" if matlab else "", required=False))
    free_gb = shutil.disk_usage(Path.home()).free / 1024 ** 3
    checks.append(Check("Free disk space", free_gb >= 50, f"{free_gb:.0f} GB free",
                        "fMRIPrep needs about 10–50 GB per subject while it runs. Free up space or use a bigger disk.",
                        required=False))

    return checks


def do_action(action: str) -> str:
    """Start what a check's button offers. Returns a short message for the screen."""
    paths = env_paths()
    if action == "open_docker" and platform.system() == "Darwin":
        run(["open", "-a", "Docker"])
        return "Opening Docker Desktop… it can take a minute to start. Then press 'Check again'."
    if action == "open_matlab" and paths.get("MATLAB"):
        app = Path(paths["MATLAB"]).parent.parent      # .../MATLAB_R20xx.app
        run(["open", str(app)]) if platform.system() == "Darwin" else None
        return "Opening MATLAB… sign in if it asks, then press 'Check again'."
    if action == "pull_image" and paths.get("DOCKER"):
        image = f"nipreps/fmriprep:{fmriprep_version()}"
        subprocess.Popen([paths["DOCKER"], "pull", "--platform", "linux/amd64", image],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return f"Downloading {image} in the background (about 7 GB). You can continue meanwhile."
    if action == "setup_bids" and paths.get("CONDA_BASE"):
        conda = Path(str(paths.get("CONDA_BASE", ""))) / "bin" / "conda"
        if not conda.is_file():
            return "Conda was not found. Install Miniforge first, then press 'Check again'."
        environment = PIPE_DIR.parent / "bids_pipeline" / "environment.yaml"
        if not environment.is_file():
            return f"Missing converter environment file: {environment}"
        env_list = run([str(conda), "env", "list"], timeout=30)
        exists = any(line.split()[0] == "dcm2bids" for line in env_list.stdout.splitlines() if line.strip())
        command = [str(conda), "env", "update", "-n", "dcm2bids", "-f", str(environment)] if exists else [str(conda), "env", "create", "-n", "dcm2bids", "-f", str(environment)]
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return "Setting up dcm2bids and dcm2niix in the background. This may take several minutes; then press 'Check again'."
    return "Nothing to do automatically for this one; follow the instructions shown."


def choose_folder_dialog(prompt: str, start_in: Path | None = None) -> str:
    """The Mac's normal 'Choose folder' window (the screen runs on this computer). '' if cancelled."""
    if platform.system() != "Darwin":
        return ""
    where = f' default location (POSIX file "{start_in}")' if start_in and start_in.is_dir() else ""
    out = run(["osascript", "-e", f'POSIX path of (choose folder with prompt "{prompt}"{where})'], timeout=600)
    return out.stdout.strip().rstrip("/") if out.returncode == 0 else ""


def choose_file_dialog(prompt: str) -> str:
    if platform.system() != "Darwin":
        return ""
    out = run(["osascript", "-e", f'POSIX path of (choose file with prompt "{prompt}")'], timeout=600)
    return out.stdout.strip() if out.returncode == 0 else ""


# ---- projects -------------------------------------------------------------------------------

@dataclass
class Project:
    name: str
    config_file: Path
    config: dict
    bids_dir: Path
    output_root: Path
    output_dir: Path
    log_dir: Path
    enigma_dir: Path
    freesurfer_dir: Path
    brain_stats: Path
    results_dir: Path
    qc_decisions: Path


def list_projects() -> list[str]:
    return sorted(p.parent.name for p in (PIPE_DIR / "projects").glob("*/config.yaml"))


def remove_project(name: str) -> tuple[bool, str]:
    """Take a project off the list: projects/<name>/ is moved to projects/.removed/<name>-<date-time>/
    (move it back to restore it). Its BIDS data, DICOMs and results are not touched."""
    folder = PIPE_DIR / "projects" / name
    if name not in list_projects():
        return False, f"No project called '{name}'."
    if run_alive(run_record(name)):
        return False, f"'{name}' is running right now. Stop the run on the Processing step first."
    removed = PIPE_DIR / "projects" / ".removed" / f"{name}-{datetime.now():%Y%m%d-%H%M%S}"
    removed.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(folder), str(removed))
    return True, f"Removed '{name}' from the list. Its settings were kept in projects/.removed/{removed.name}."


def load_project(name: str) -> Project:
    """Where everything of a project lives (same rules as workflow/rules/common.smk)."""
    config_file = PIPE_DIR / "projects" / name / "config.yaml"
    cfg = yaml.safe_load(config_file.read_text()) or {}
    bids = Path(str(cfg.get("bids_dir", ""))).expanduser()
    root = Path(str(cfg.get("output_root") or bids / "derivatives")).expanduser()
    out = Path(str(cfg.get("output_dir") or root / "fmriprep")).expanduser()
    eqc = cfg.get("enigma_qc") or {}
    return Project(name, config_file, cfg, bids, root, out, root / "logs",
                   Path(str(eqc.get("qc_dir") or root / "enigma_qc")).expanduser(),
                   Path(str(eqc.get("freesurfer_dir") or out / "sourcedata" / "freesurfer")).expanduser(),
                   root / "brain_stats" / "brain_stats_wide.csv", root / "results" / "clinical",
                   root / "qc" / "qc_decisions.tsv")


def check_bids_folder(path: Path) -> tuple[list[str], list[str], list[str]]:
    """(subjects, problems that block, notes). A BIDS dataset root needs dataset_description.json
    and sub-* folders; each subject needs at least one T1w scan for fMRIPrep."""
    problems, notes = [], []
    if not path.is_dir():
        return [], [f"Folder not found: {path}"], []
    if not (path / "dataset_description.json").is_file():
        problems.append("No dataset_description.json here, so this isn't the top folder of a BIDS dataset. "
                        "Choose the folder that contains dataset_description.json and the sub-* folders.")
    subjects = sorted(p.name.removeprefix("sub-") for p in path.glob("sub-*") if p.is_dir())
    if not subjects:
        problems.append("No subject folders (sub-*) directly inside this folder.")
    for s in subjects:
        if not list((path / f"sub-{s}").glob("**/anat/*_T1w.nii*")):
            notes.append(f"sub-{s} has no T1w scan; fMRIPrep would fail for it.")
    if " " in str(path):
        notes.append("The folder path contains a space; ENIGMA QC can't handle that. Renaming folders avoids it.")
    return subjects, problems, notes


def create_project(name: str, bids_dir: Path, license_file: Path) -> tuple[bool, str]:
    """projects/<name>/config.yaml from the template, filled in by tools/fill_config.py."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        return False, "Use only letters, digits, _ and - in the project name (no spaces)."
    if name in list_projects():
        return False, f"A project called '{name}' already exists; open it instead, or choose another name."
    py = env_paths().get("ENV_PY") or sys.executable
    out = run([py, "tools/fill_config.py", "--project", name, "--bids", str(bids_dir),
               "--license", str(license_file)], timeout=60)
    if out.returncode != 0:
        return False, (out.stdout + out.stderr).strip().splitlines()[-1]
    return True, f"Project '{name}' created (projects/{name}/config.yaml)."


# ---- runs and progress --------------------------------------------------------------------------

def pipeline_cmd(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return run(["bash", str(PIPE_DIR / "pipeline"), *args], timeout=timeout)


def start_run(project: str) -> tuple[bool, str]:
    out = pipeline_cmd("run", "-p", project, timeout=180)
    text = (out.stdout + out.stderr).strip()
    return out.returncode == 0, text.splitlines()[-1] if text else ""


def stop_run(project: str) -> str:
    out = pipeline_cmd("stop", "-p", project, timeout=120)
    return (out.stdout + out.stderr).strip().splitlines()[-1] if (out.stdout + out.stderr).strip() else ""


def run_record(project: str) -> dict:
    rec = PIPE_DIR / "runs" / project / "current.run"
    if not rec.is_file():
        return {}
    return dict(line.split("=", 1) for line in rec.read_text().splitlines() if "=" in line)


def run_alive(record: dict) -> bool:
    pid = record.get("pid", "")
    if not pid.isdigit():
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _log_time(line: str) -> datetime | None:
    """'[Tue Sep 29 18:26:30 EDT 2026] Starting fMRIPrep ...' -> datetime (time zone ignored)."""
    m = re.match(r"\[\w{3} (\w{3}) +(\d+) (\d+:\d+:\d+) \w+ (\d{4})\]", line)
    return datetime.strptime(" ".join(m.groups()), "%b %d %H:%M:%S %Y") if m else None


def fmriprep_duration_hours(log: Path) -> float | None:
    """Hours between the 'Starting' and 'Finished' lines the pipeline writes into a subject's log."""
    if not log.is_file():
        return None
    lines = log.read_text(errors="replace").splitlines()
    start = next((_log_time(l) for l in lines if "Starting fMRIPrep" in l), None)
    end = next((_log_time(l) for l in reversed(lines) if "Finished fMRIPrep" in l), None)
    return (end - start).total_seconds() / 3600 if start and end and end > start else None


@dataclass
class SubjectState:
    subject: str
    fmriprep: str            # done / running / waiting / failed
    enigma: str              # done / waiting / off
    started: datetime | None = None
    hours: float | None = None


@dataclass
class Progress:
    running: bool
    record: dict
    subjects: list[SubjectState] = field(default_factory=list)
    summary: dict = field(default_factory=dict)       # from tools/run_status.py
    hours_per_subject: float = DEFAULT_HOURS_PER_SUBJECT
    estimate_basis: str = ""
    hours_left: float | None = None
    parallel: int = 1


def enigma_done(project: Project, subject: str) -> bool:
    return any(any((project.enigma_dir / module / f"sub-{subject}").glob("*.png")) for module in ("subcortical", "cortical"))


def progress(project: Project) -> Progress:
    record = run_record(project.name)
    alive = run_alive(record)
    text = Path(record["log"]).read_text(errors="replace") if record.get("log") and Path(record["log"]).is_file() else ""
    summary = summarize(text) if text else {}
    running_jobs = " ".join(summary.get("running", []))
    failed_rules = summary.get("failed", [])
    subjects = sorted(p.name.removeprefix("sub-") for p in project.bids_dir.glob("sub-*") if p.is_dir())
    states, durations = [], []
    for s in subjects:
        log = project.log_dir / "fmriprep" / f"sub-{s}.log"
        hours = fmriprep_duration_hours(log)
        if hours:
            durations.append(hours)
        if (project.output_dir / f"sub-{s}.html").is_file():
            state = "done"
        elif alive and f"subject={s})" in running_jobs:
            state = "running"
        elif "fmriprep" in failed_rules and log.is_file() and "Finished fMRIPrep" not in log.read_text(errors="replace"):
            state = "failed"
        else:
            state = "waiting"
        started = None
        if state == "running" and log.is_file():
            started = next((_log_time(l) for l in log.read_text(errors="replace").splitlines() if "Starting fMRIPrep" in l), None)
        states.append(SubjectState(s, state, "done" if enigma_done(project, s) else "waiting", started, hours))
    status_order = {"running": 0, "waiting": 1, "failed": 2, "done": 3}
    states.sort(key=lambda s: (status_order.get(s.fmriprep, 99), int(s.subject) if s.subject.isdigit() else 10**9, s.subject))
    per = project.config.get("fmriprep")["hours_per_subject"] if project.config.get("fmriprep") and project.config.get("fmriprep").get("hours_per_subject") else DEFAULT_HOURS_PER_SUBJECT
    basis = (f"median of {len(durations)} finished subject(s) on this computer" if durations
             else f"typical {DEFAULT_HOURS_PER_SUBJECT} h per subject (will improve once one finishes)")
    fm = project.config.get("fmriprep") or {}
    slots = resources.plan(fm.get("threads", "auto"), fm.get("mem_mb", "auto"))["parallel"]
    left = None
    if alive:
        # Subjects run side by side in up to `slots` lanes: what's left of the running ones, then the
        # waiting ones in batches of `slots`.
        running_left = [max(0.25, per - (datetime.now() - st.started).total_seconds() / 3600)
                        for st in states if st.fmriprep == "running" and st.started]
        waiting = sum(1 for st in states if st.fmriprep == "waiting")
        free_now = max(0, slots - len(running_left))
        batches = max(0, -(-(waiting - free_now) // slots)) if waiting > free_now else 0
        left = max(running_left + ([per] if waiting and free_now else [0])) + batches * per
    return Progress(alive, record, states, summary, per, basis, left, slots)


def open_in_browser(path: Path) -> None:
    """Open a local file (e.g. an fMRIPrep report) in the computer's normal browser."""
    run(["open", str(path)] if platform.system() == "Darwin" else ["xdg-open", str(path)])


def finished_but_planned(project: Project) -> list[str]:
    """Subjects that already have an fMRIPrep report but that a run would redo (e.g. after upgrading,
    when Snakemake sees changed bookkeeping parameters). Read from a dry run."""
    out = pipeline_cmd("dryrun", "-p", project.name, timeout=300)
    redo, subject, in_fmriprep = set(), None, False
    for line in out.stdout.splitlines():          # each job: "rule fmriprep:", "output: ...", "reason: ..."
        stripped = line.strip()
        if re.match(r"^(local)?rule \S+:$", stripped):
            in_fmriprep, subject = stripped.split()[-1] == "fmriprep:", None
        elif in_fmriprep and stripped.startswith("output:"):
            m = re.search(r"/sub-([A-Za-z0-9]+)\.html", stripped)
            subject = m.group(1) if m else None
        elif in_fmriprep and subject and stripped.startswith("reason:") and \
                ("Params have changed" in stripped or "Code has changed" in stripped):
            redo.add(subject)
    return sorted((s for s in redo if (project.output_dir / f"sub-{s}.html").is_file()), key=lambda s: (len(s), s))


def keep_results(project: str) -> str:
    out = pipeline_cmd("keep-results", "-p", project, "--yes", timeout=300)
    return (out.stdout + out.stderr).strip().splitlines()[-1] if (out.stdout + out.stderr).strip() else ""


def start_conversion(project: str) -> tuple[bool, str]:
    """Start only the optional DICOM conversion target. If subjects were added since the last
    conversion, its 'done' marker is removed so the step runs again (already converted files
    are kept: dcm2bids skips them)."""
    loaded = load_project(project)
    marker = loaded.output_root / "logs" / "bids_conversion" / "all.done"
    if conversion_status(loaded)["pending"] and marker.is_file():
        marker.unlink()
    out = pipeline_cmd("run", "-p", project, "bids_conversion_only", timeout=180)
    text = (out.stdout + out.stderr).strip()
    return out.returncode == 0, text.splitlines()[-1] if text else ""


def dcm2bids_env() -> Path | None:
    """The conda environment made by 'Set up BIDS converter' (has dcm2bids), or None."""
    conda_text = str(env_paths().get("CONDA_BASE", "")).strip()
    candidates = ([Path(conda_text) / "envs" / "dcm2bids"] if conda_text else []) + [Path.home() / ".conda" / "envs" / "dcm2bids"]
    return next((p for p in candidates if (p / "bin" / "dcm2bids").is_file()), None)


def conversion_requirements(project: Project) -> list[Check]:
    config = project.config.get("bids_conversion") or {}
    checks = []

    mapping, mapping_problems = resolve_mapping_config(project)
    checks.append(Check("BIDS sequence mapping", not mapping_problems, str(mapping),
                        mapping_problems[0] if mapping_problems else "", required=True))

    for label, key in (("Moon source", "moon_source"), ("Flower source", "flower_source")):
        source_text = str(config.get(key, "")).strip()
        source = Path(source_text).expanduser() if source_text else None
        checks.append(Check(label, bool(source and source.is_dir()), str(source) if source else "",
                            f"Set bids_conversion.{key} to an existing raw DICOM folder.", required=True))

    env = dcm2bids_env()
    dcm = env / "bin" / "dcm2bids" if env else None
    niix = env / "bin" / "dcm2niix" if env else None
    checks.append(Check("dcm2bids and dcm2niix", bool(dcm and niix and dcm.is_file() and niix.is_file()),
                        str(env) if env else "",
                        "Use 'Set up BIDS converter' on the Setup check step.", required=True))

    return checks


def conversion_status(project: Project) -> dict:
    config = project.config.get("bids_conversion") or {}
    marker = project.output_root / "logs" / "bids_conversion" / "all.done"
    report = project.output_root / "logs" / "bids_conversion" / "all.report.json"
    data = {}
    if report.is_file():
        try:
            data = json.loads(report.read_text())
        except (json.JSONDecodeError, OSError):
            data = {"success": False, "error": "Could not read conversion report"}
    converted = {(c.get("session"), c.get("subject")) for c in data.get("conversions") or [] if c.get("success")}
    pending = [(SESSIONS[key][0], s) for key, (_, selected) in conversion_selection(project).items()
               for s in selected if (SESSIONS[key][0], s) not in converted]
    return {
        "enabled": str(config.get("enabled", False)).lower() in ("true", "1", "yes") or config.get("enabled") is True,
        "configured": bool(config.get("moon_source") or config.get("flower_source")),
        "done": marker.is_file() and not pending and bool(data.get("success")),
        "running": run_alive(run_record(project.name)),
        "pending": pending,
        "report": data,
        "log": project.output_root / "logs" / "bids_conversion" / "all.log",
    }


def start_setup(dry_run: bool = False) -> tuple[bool, str]:
    """Start the terminal setup script once, with GUI mode and live log output."""
    status = setup_status()
    if status["running"]:
        return False, "Setup is already running."

    log_file = PIPE_DIR / ".gui_setup.log"
    pid_file = PIPE_DIR / ".gui_setup.pid"
    log_file.write_text("Starting setup…\n")
    with log_file.open("ab", buffering=0) as log:
        args = ["bash", "tools/setup.sh", "--gui"]
        if dry_run:
            args.append("--dry-run")
        process = subprocess.Popen(
            args,
            cwd=PIPE_DIR,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    pid_file.write_text(str(process.pid))
    return True, f"Setup started (process {process.pid})."


def setup_status() -> dict:
    """Return live setup process and log status for the GUI."""
    log_file = PIPE_DIR / ".gui_setup.log"
    pid_file = PIPE_DIR / ".gui_setup.pid"
    pid = 0
    if pid_file.is_file():
        try:
            pid = int(pid_file.read_text().strip())
        except (OSError, ValueError):
            pid = 0

    running = False
    if pid:
        ps = run(["ps", "-p", str(pid), "-o", "stat="], timeout=5)
        stat = ps.stdout.strip()
        running = ps.returncode == 0 and bool(stat) and not stat.startswith("Z")

    text = log_file.read_text(errors="replace") if log_file.is_file() else ""
    return {"running": running, "pid": pid, "log": text, "log_file": log_file}


def shared_mapping_config() -> Path:
    """The repository-wide sequence mapping (bids_pipeline/config.json)."""
    return PIPE_DIR.parent / "bids_pipeline" / "config.json"


def _save_project_config(project: Project, cfg: dict) -> None:
    project.config_file.write_text(yaml.safe_dump(cfg, sort_keys=False))
    project.config = cfg


def resolve_mapping_config(project: Project) -> tuple[Path, list[str]]:
    """Use the project's mapping override if set; otherwise the shared config.json.
    Same rule as resolve_mapping_config in workflow/rules/common.smk."""
    problems = []
    conversion = project.config.get("bids_conversion") or {}
    override = str(conversion.get("mapping_config") or "").strip()
    mapping = Path(override).expanduser().resolve() if override else shared_mapping_config()

    if not mapping.is_file():
        return mapping, [f"Mapping config not found: {mapping}"]
    try:
        data = json.loads(mapping.read_text())
    except json.JSONDecodeError as exc:
        return mapping, [f"Mapping config is not valid JSON: {exc}"]
    except OSError as exc:
        return mapping, [f"Cannot read mapping config: {exc}"]

    if not isinstance(data, dict) or not isinstance(data.get("descriptions"), list):
        problems.append("Mapping config must contain a top-level 'descriptions' array.")
    return mapping, problems


def set_project_mapping(project: Project, mapping_file: Path) -> tuple[bool, str]:
    """Set a project-local mapping override in the project config."""
    mapping_file = mapping_file.expanduser().resolve()
    try:
        data = json.loads(mapping_file.read_text())
    except json.JSONDecodeError as exc:
        return False, f"Not valid JSON: {exc}"
    except OSError as exc:
        return False, f"Cannot read mapping file: {exc}"
    if not isinstance(data, dict) or not isinstance(data.get("descriptions"), list):
        return False, "Mapping config must contain a top-level 'descriptions' array."

    cfg = yaml.safe_load(project.config_file.read_text()) or {}
    conversion = cfg.get("bids_conversion") or {}
    conversion["mapping_config"] = str(mapping_file)
    cfg["bids_conversion"] = conversion
    _save_project_config(project, cfg)
    return True, f"Project mapping set to {mapping_file}"


def use_shared_mapping(project: Project) -> str:
    """Remove the project's mapping override so it uses the shared config.json."""
    cfg = yaml.safe_load(project.config_file.read_text()) or {}
    conversion = cfg.get("bids_conversion")
    if isinstance(conversion, dict):
        conversion.pop("mapping_config", None)
    _save_project_config(project, cfg)
    return f"Project now uses the shared {shared_mapping_config()}"


# ---- projects that start from raw DICOMs --------------------------------------------------------
# key in bids_conversion -> (session name used by the converter, folder name in sourcedata/)
SESSIONS = {"moon": ("Moon", "MoonReward"), "flower": ("Flower", "FlowerThreat")}
_NAME = re.compile(r"[A-Za-z0-9_-]+")


def valid_name(text: str) -> bool:
    """Project and folder names: letters, digits, _ and - only."""
    return bool(_NAME.fullmatch(text))


def raw_subjects(source: Path) -> list[str]:
    """Subject folders in a raw DICOM folder (same rule as bids_pipeline/convert_dicom_to_bids.py)."""
    if not source.is_dir():
        return []
    return sorted(p.name for p in source.iterdir() if p.is_dir() and not p.name.startswith("."))


def conversion_selection(project: Project) -> dict[str, tuple[list[str], list[str]]]:
    """Per session: (subjects found in its raw folder, subjects chosen for conversion).
    No list in the config = all found; an empty list = none."""
    conversion = project.config.get("bids_conversion") or {}
    chosen = conversion.get("subjects") or {}
    result = {}
    for key in SESSIONS:
        source_text = str(conversion.get(f"{key}_source") or "").strip()
        available = raw_subjects(Path(source_text).expanduser()) if source_text else []
        picked = chosen.get(key)
        selected = available if picked is None else [str(s).removeprefix("sub-") for s in picked]
        result[key] = (available, selected)
    return result


def sync_sourcedata_links(project: Project) -> list[str]:
    """Make <bids>/sourcedata/<Session>/<subject> links to the chosen raw subject folders, and remove
    links to subjects no longer chosen. Only links are ever created or removed, never real folders,
    so the original DICOMs are not copied, moved or changed. Returns problems (empty if fine)."""
    problems = []
    conversion = project.config.get("bids_conversion") or {}
    for key, (available, selected) in conversion_selection(project).items():
        source_text = str(conversion.get(f"{key}_source") or "").strip()
        if not source_text:
            continue
        source = Path(source_text).expanduser().resolve()
        folder = project.bids_dir / "sourcedata" / SESSIONS[key][1]
        if folder.resolve() == source:      # the raw data already lives in sourcedata/
            continue
        folder.mkdir(parents=True, exist_ok=True)
        for entry in folder.iterdir():
            if entry.is_symlink() and entry.name not in selected:
                entry.unlink()
        for subject in selected:
            link, target = folder / subject, source / subject
            if not target.is_dir():
                problems.append(f"{SESSIONS[key][0]} subject folder not found: {target}")
            elif link.is_symlink() and link.resolve() != target.resolve():
                link.unlink(); link.symlink_to(target, target_is_directory=True)
            elif not link.exists() and not link.is_symlink():
                link.symlink_to(target, target_is_directory=True)
    return problems


def set_conversion_subjects(project: Project, selections: dict[str, list[str]]) -> tuple[bool, str]:
    """Save which raw subjects to convert (per session) and update the sourcedata links."""
    picked = sorted({s for subjects in selections.values() for s in subjects})
    if not picked:
        return False, "Choose at least one subject to convert."
    cfg = yaml.safe_load(project.config_file.read_text()) or {}
    conversion = cfg.get("bids_conversion") or {}
    conversion["subjects"] = {key: list(selections.get(key, [])) for key in SESSIONS}
    cfg["bids_conversion"] = conversion
    tests = [str(t).removeprefix("sub-") for t in cfg.get("test_subjects") or []]
    if not tests or not set(tests) <= set(picked):
        cfg["test_subjects"] = [picked[0]]
    _save_project_config(project, cfg)
    problems = sync_sourcedata_links(project)
    if problems:
        return False, " ".join(problems)
    return True, f"{len(picked)} subject(s) chosen for conversion."


def dicom_project_root(parent: Path) -> Path:
    return parent / "bids_project"


def create_dicom_project(name: str, parent: Path, moon_source: Path, flower_source: Path,
                         license_file: Path) -> tuple[bool, str]:
    """A project that starts from raw DICOMs: makes <parent>/bids_project with dcm2bids_scaffold
    (creating the parent folder if needed), writes projects/<name>/config.yaml with conversion turned
    on, and links all raw subjects into sourcedata/ (the choice can be changed on the BIDS Conversion step)."""
    if not _NAME.fullmatch(name):
        return False, "Use only letters, digits, _ and - in the project name (no spaces)."
    if name in list_projects():
        return False, f"A project called '{name}' already exists; open it instead, or choose another name."
    parent = parent.expanduser().resolve()
    if parent.exists() and not parent.is_dir():
        return False, f"Parent folder is a file, not a folder: {parent}"
    if not parent.parent.is_dir():
        return False, f"Can't create {parent}: the folder it goes in ({parent.parent}) doesn't exist."
    for label, source in (("Moon", moon_source), ("Flower", flower_source)):
        if not source.is_dir():
            return False, f"{label} DICOM folder not found: {source}"
        if not raw_subjects(source):
            return False, f"No subject folders inside the {label} DICOM folder: {source}"
    if not (license_file.is_file() and license_file.stat().st_size > 0):
        return False, f"FreeSurfer license not found or empty: {license_file}"
    env = dcm2bids_env()
    if env is None or not (env / "bin" / "dcm2bids_scaffold").is_file():
        return False, "The BIDS converter isn't installed yet: use 'Set up BIDS converter' on the Setup check step."

    bids_root = dicom_project_root(parent)
    if bids_root.exists() and any(bids_root.iterdir()):
        return False, (f"{bids_root} already exists and isn't empty. Choose another parent folder, "
                       "or if it's already a BIDS dataset, use 'My data is already BIDS'.")
    parent.mkdir(exist_ok=True)
    out = run([str(env / "bin" / "dcm2bids_scaffold"), "-o", str(bids_root)], timeout=120)
    if out.returncode != 0 or not (bids_root / "dataset_description.json").is_file():
        text = (out.stdout + out.stderr).strip()
        return False, "Could not create the BIDS project folder: " + (text.splitlines()[-1] if text else "unknown error")

    config = PIPE_DIR / "projects" / name / "config.yaml"
    config.parent.mkdir(parents=True, exist_ok=True)
    text = (PIPE_DIR / "resources" / "templates" / "config.yaml").read_text()
    for key, value in (("project_name", f'"{name}"'), ("bids_dir", fill_config.quote(bids_root)),
                       ("freesurfer_license", fill_config.quote(license_file.resolve())),
                       ("test_subjects", f'["{sorted(raw_subjects(moon_source) + raw_subjects(flower_source))[0]}"]')):
        text = fill_config.set_value(text, key, value)
    block = '  enabled: false\n  moon_source: ""\n  flower_source: ""\n'
    if text.count(block) != 1:
        return False, "The config template's bids_conversion section has changed; update create_dicom_project."
    text = text.replace(block, f"  enabled: true\n  moon_source: {fill_config.quote(moon_source.resolve())}\n"
                               f"  flower_source: {fill_config.quote(flower_source.resolve())}\n")
    config.write_text(text)

    problems = sync_sourcedata_links(load_project(name))
    if problems:
        return False, " ".join(problems)
    return True, f"Project '{name}' created; BIDS folder: {bids_root}"


_FMAP_SET = re.compile(r"(sub-[^/\s]+)/(ses-[^/:\s]+): \S+ -> acq-(\w+) dir-(\w+) IntendedFor")
_FMAP_PROBLEMS = (
    (re.compile(r"No rest func found in \S*?(sub-[^/\s]+)/(ses-[^/\s]+)"), "no rest scan found, fieldmaps not relabeled"),
    (re.compile(r"No reward/threat func found in \S*?(sub-[^/\s]+)/(ses-[^/\s]+)"), "no reward/threat scan found, fieldmaps not relabeled"),
    (re.compile(r"Target exists, skipping rename: \S*?(sub-[^/\s]+)/(ses-[^/\s]+)/"), "a fieldmap name already existed, so one rename was skipped"),
    (re.compile(r"Cannot update missing JSON: \S*?(sub-[^/\s]+)/(ses-[^/\s]+)/"), "a fieldmap JSON was missing, IntendedFor not added"),
)


def fieldmap_summary(log_text: str, conversions: list[dict]) -> list[dict]:
    """Per converted subject/session: which fieldmaps were relabeled (from the conversion log) and
    anything that needs a look. A session with no relabeling lines at all is flagged too."""
    found: dict[tuple[str, str], dict[str, set]] = {}
    problems: dict[tuple[str, str], list[str]] = {}
    for line in log_text.splitlines():
        if (m := _FMAP_SET.search(line)):
            found.setdefault((m[1], m[2]), {}).setdefault(m[3], set()).add(m[4])
        for pattern, text in _FMAP_PROBLEMS:
            if (m := pattern.search(line)) and text not in problems.setdefault((m[1], m[2]), []):
                problems[(m[1], m[2])].append(text)
    rows = []
    for c in conversions:
        if not c.get("success"):
            continue
        key = (f"sub-{c.get('subject')}", f"ses-{str(c.get('session', '')).lower()}")
        labels = found.get(key, {})
        notes = problems.get(key, []) or ([] if labels else ["no fieldmaps were relabeled (none found?)"])
        rows.append({
            "Subject": key[0], "Session": c.get("session", ""),
            "Fieldmaps relabeled": " · ".join(f"{acq}: {'+'.join(sorted(dirs))}" for acq, dirs in sorted(labels.items())) or "–",
            "Check": "⚠️ " + "; ".join(notes) if notes else "✅",
        })
    return rows
