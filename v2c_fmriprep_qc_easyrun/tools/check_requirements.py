"""
tools/check_requirements.py — check that everything the pipeline needs is in place.

Usage (LOCAL, from the pipeline folder):
    conda activate snakemake
    python tools/check_requirements.py            # full check (starts MATLAB once, ~20 s)
    python tools/check_requirements.py --quick    # skip starting MATLAB

Input:  projects/<name>/config.yaml (--project NAME; not needed when there is only one
        project), read through a Snakemake dry run, so every startup check the pipeline itself
        does is included.
Output: one line per requirement — OK, MISSING (pipeline can't run) or WARN — with what
        to do next. Exit code 1 if anything is MISSING. Changes nothing.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
results: list[tuple[str, str, str]] = []  # (status, requirement, detail)


def report(status: str, requirement: str, detail: str = "") -> None:
    results.append((status, requirement, detail))
    print(f"[{status:^7}] {requirement}" + (f"\n          {detail}" if detail else ""))


def run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=REPO)


CONFIG = Path()  # the project's config file, set in main()


def find_project_config(name: str | None) -> Path | None:
    """projects/<name>/config.yaml; with no name, the only project there is (None if 0 or several)."""
    if name:
        return REPO / "projects" / name / "config.yaml"
    found = sorted((REPO / "projects").glob("*/config.yaml"))
    return found[0] if len(found) == 1 else None


def read_config() -> dict:
    import yaml  # available in the snakemake conda environment

    return yaml.safe_load(CONFIG.read_text()) or {}


def check_snakemake() -> bool:
    exe = shutil.which("snakemake")
    if not exe:
        report("MISSING", "Snakemake",
               "Not found. Run 'conda activate snakemake' first, or install it (docs/installation.md, step 2).")
        return False
    version = run([exe, "--version"]).stdout.strip()
    status = "OK" if version.startswith("9.") else "WARN"
    report(status, f"Snakemake {version}", "" if status == "OK" else "Tested with 9.20; other versions may differ.")
    return True


def check_docker(cfg: dict) -> None:
    fmriprep = cfg.get("fmriprep") or {}
    if fmriprep.get("container_engine", "docker") != "docker":
        report("OK", "Docker", "Not needed (container_engine is not docker).")
        return
    if not shutil.which("docker"):
        name = "Docker Desktop" if sys.platform == "darwin" else "Docker"
        report("MISSING", name, "Not installed. Run 'bash tools/setup.sh', or see docs/installation.md, step 3.")
        return
    # `docker info` exits 0 even when it can't reach Docker; a server version means it's really running.
    if not run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30).stdout.strip():
        report("MISSING", "Docker Desktop is running", "Docker is installed but not running. Open Docker Desktop.")
        return
    report("OK", "Docker Desktop is running")
    image = f"nipreps/fmriprep:{fmriprep.get('version', '')}"
    if run(["docker", "image", "inspect", image], timeout=30).returncode == 0:
        report("OK", f"fMRIPrep image {image}")
    else:
        report("WARN", f"fMRIPrep image {image}",
               f"Not downloaded yet; the first run will download it (~7 GB). To do it now: "
               f"docker pull --platform linux/amd64 {image}")


def snakemake_running_here() -> bool:
    """True if a Snakemake process (other than this check) is running in the pipeline folder."""
    found = run(["pgrep", "-f", "snakemake"]).stdout.split()
    for pid in found:
        if int(pid) in (os.getpid(), os.getppid()):
            continue
        proc_cwd = Path(f"/proc/{pid}/cwd")
        if proc_cwd.exists():  # Linux
            cwd = str(proc_cwd.resolve())
        else:  # macOS: ask lsof for the process's current folder
            out = run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"]).stdout
            cwd = next((line[1:] for line in out.splitlines() if line.startswith("n")), "")
        if cwd and Path(cwd).resolve() == REPO:
            return True
    return False


def check_run_lock() -> None:
    """A hard stop (power loss, forced quit) leaves Snakemake's lock behind."""
    locks = list((REPO / ".snakemake" / "locks").glob("*.lock"))
    if not locks:
        report("OK", "No leftover Snakemake lock")
    elif snakemake_running_here():
        report("WARN", "A pipeline run is in progress in this folder",
               "Don't start another run here until it finishes. (Checks below still work.)")
    else:
        report("MISSING", "No leftover Snakemake lock",
               "A previous run was stopped abruptly and left a lock. Nothing is running now, so it's "
               "safe to clear it:\n          snakemake --profile profiles/local --unlock")


def find_matlab(cfg: dict) -> str | None:
    """Same search order as the pipeline (find_matlab() in workflow/rules/enigma_qc.smk)."""
    configured = (cfg.get("enigma_qc") or {}).get("matlab_cmd") or ""
    if configured:
        return shutil.which(configured) or (configured if Path(configured).is_file() else None)
    installs = sorted(Path("/Applications").glob("MATLAB_R*.app/bin/matlab"))
    return shutil.which("matlab") or (str(installs[-1]) if installs else None)


def check_config_via_dry_run() -> tuple[str | None, list[str]]:
    """Run the pipeline's own startup checks. Returns (MATLAB path, QC modules) if QC is on."""
    # --nolock: a dry run changes nothing, and this keeps the check working while a run is in progress.
    dry = run(["snakemake", "--profile", "profiles/local", "--configfile", str(CONFIG), "-n", "--nolock"], timeout=300)
    text = dry.stdout + dry.stderr
    if dry.returncode != 0:
        problems = [line.strip()[2:] for line in text.splitlines() if line.strip().startswith("- ")]
        report("MISSING", f"{CONFIG.relative_to(REPO)} passes the pipeline's startup checks",
               "\n          ".join(problems) or text.strip().splitlines()[-1])
        return None, []
    report("OK", f"{CONFIG.relative_to(REPO)} passes the pipeline's startup checks",
           "BIDS folder, FreeSurfer license, fMRIPrep version, subjects, ENIGMA scripts, MATLAB path")
    match = re.search(r"\[enigma_qc\] MATLAB: (.+?)\. Modules: (.+?)\.", text)
    if not match:
        report("OK", "ENIGMA QC", "Turned off (enigma_qc.enabled is not true); MATLAB not needed.")
        return None, []
    return match.group(1), [m.strip() for m in match.group(2).split(",")]


def check_matlab(matlab: str, modules: list[str], cfg: dict) -> None:
    report("OK", f"MATLAB found: {matlab}")
    scripts_dirs = (cfg.get("enigma_qc") or {}).get("scripts_dirs") or [str(REPO / "required_tools" / "enigma_qc")]
    add = "; ".join(f"addpath('{d}')" for d in reversed(scripts_dirs))
    probe = (
        f"{add}; fprintf('VERSION=%s\\n', version); "
        "fprintf('IMAGE=%d\\n', license('test','Image_Toolbox') && ~isempty(which('imadjust'))); "
        "fprintf('QUANTILE=%s\\n', which('quantile'));"
    )
    try:
        out = run([matlab, "-batch", probe], timeout=300)
    except subprocess.TimeoutExpired:
        report("MISSING", "MATLAB starts", "MATLAB did not start within 5 minutes.")
        return
    values = dict(re.findall(r"^(VERSION|IMAGE|QUANTILE)=(.*)$", out.stdout, flags=re.M))
    if out.returncode != 0 or "VERSION" not in values:
        lines = (out.stdout + out.stderr).strip().splitlines()
        report("MISSING", "MATLAB starts", "MATLAB failed to start: " + (lines[-1] if lines else "no output"))
        return
    report("OK", f"MATLAB starts ({values['VERSION']})")
    if values.get("QUANTILE"):
        report("OK", "quantile function available", values["QUANTILE"])
    else:
        report("MISSING", "quantile function available",
               "Needed by the ENIGMA scripts to choose slices. See required_tools/README.md.")
    if "cortical" in modules:
        if values.get("IMAGE") == "1":
            report("OK", "Image Processing Toolbox (cortical QC)")
        else:
            report("MISSING", "Image Processing Toolbox (cortical QC)",
                   "Install it (MATLAB > Add-Ons), or set enigma_qc.modules: [subcortical].")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="don't start MATLAB")
    parser.add_argument("--project", help="project name (projects/<name>/); not needed if there is only one")
    args = parser.parse_args()

    global CONFIG
    found = find_project_config(args.project)
    if found is None or not found.is_file():
        names = sorted(p.parent.name for p in (REPO / "projects").glob("*/config.yaml"))
        print("Which project? " + (f"Add --project NAME. Projects: {', '.join(names)}" if names else
              "There are none yet: run bash tools/setup.sh, or ./pipeline new-project NAME."))
        return 1
    CONFIG = found

    print("Checking pipeline requirements (nothing is changed)...\n")
    if not check_snakemake():
        return 1
    cfg = read_config()
    check_run_lock()
    check_docker(cfg)
    matlab, modules = check_config_via_dry_run()
    qc_on = bool((cfg.get("enigma_qc") or {}).get("enabled"))
    if qc_on and not matlab:
        # The dry run stopped at an earlier problem, so it didn't report on MATLAB; check it directly.
        found = find_matlab(cfg)
        if found:
            report("OK", f"MATLAB found: {found}", "Toolboxes are checked once the problems above are fixed.")
        else:
            report("MISSING", "MATLAB (for ENIGMA QC)",
                   "Install MATLAB R2022b or newer with the Image Processing Toolbox, or set "
                   f"enigma_qc.enabled: false in {CONFIG.relative_to(REPO)} to skip ENIGMA QC.")
    if matlab:
        if args.quick:
            report("OK", f"MATLAB found: {matlab}", "Not started (--quick).")
        else:
            check_matlab(matlab, modules, cfg)

    missing = [r for r in results if r[0] == "MISSING"]
    print(f"\n{len(results) - len(missing)} OK/WARN, {len(missing)} missing.")
    if missing:
        print("Fix the MISSING items above, then run this check again.")
    else:
        print(f"Ready to run: ./pipeline run -p {CONFIG.parent.name}")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
