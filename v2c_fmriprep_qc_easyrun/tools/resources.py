"""
tools/resources.py — how many subjects can run at once, and with how many CPUs / how much memory.

Used by workflow/rules/common.smk (when fmriprep.threads / fmriprep.mem_mb are "auto") and by
./pipeline run (the total budget it gives Snakemake), so both always agree.

The real ceiling on a Mac is what Docker Desktop may use (Settings → Resources), not the Mac's
total memory. Budget = Docker's memory minus a 2 GB margin, and Docker's CPUs.
Auto per subject: at least 8 GB (fMRIPrep with FreeSurfer) and at least 2 CPUs; as many subjects
side by side as fit, CPUs shared equally. A number in the config is used as given instead.

Usage (prints shell variables for ./pipeline):
    python tools/resources.py [--threads auto|N] [--mem-mb auto|N]
"""

import argparse
import json
import os
import shutil
import subprocess

MARGIN_MB = 2048            # left for Docker's own system and the file cache
MIN_SUBJECT_MB = 8192       # fMRIPrep with FreeSurfer needs about 8 GB or more
SUBJECT_MB = 9216           # what an auto subject gets when several fit (a little above the minimum)
MIN_THREADS = 2


def docker_limits() -> tuple[int, int]:
    """(memory MB, CPUs) Docker may use; (0, 0) if Docker isn't reachable."""
    docker = shutil.which("docker")
    if not docker:
        return 0, 0
    try:
        out = subprocess.run([docker, "info", "--format", "{{.ServerVersion}} {{.MemTotal}} {{.NCPU}}"],
                             capture_output=True, text=True, timeout=20).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return 0, 0
    if len(out) != 3 or not out[1].isdigit():
        return 0, 0
    return int(out[1]) // (1024 * 1024), int(out[2])


def plan(threads="auto", mem_mb="auto", docker_mb: int | None = None, docker_cpus: int | None = None) -> dict:
    """Per-subject threads and memory, subjects at once, and the total budget for Snakemake.
    A missing or empty setting counts as "auto"."""
    threads = "auto" if threads in (None, "", "None") else threads
    mem_mb = "auto" if mem_mb in (None, "", "None") else mem_mb
    if docker_mb is None or docker_cpus is None:
        docker_mb, docker_cpus = docker_limits()
    known = docker_mb > 0 and docker_cpus > 0
    if not known:                                   # Docker not reachable: the original safe defaults
        docker_mb, docker_cpus = 16000 + MARGIN_MB, os.cpu_count() or 8
    budget = max(MIN_SUBJECT_MB, docker_mb - MARGIN_MB)
    if str(mem_mb) == "auto":
        slots_by_memory = max(1, budget // SUBJECT_MB)
        subject_mb = SUBJECT_MB if slots_by_memory > 1 else min(budget, 16000)
    else:
        subject_mb = int(mem_mb)
    slots = max(1, min(budget // subject_mb, docker_cpus // MIN_THREADS))
    subject_threads = max(MIN_THREADS, docker_cpus // slots) if str(threads) == "auto" else int(threads)
    slots = max(1, min(slots, docker_cpus // subject_threads, budget // subject_mb))
    return {"threads": subject_threads, "mem_mb": subject_mb, "parallel": slots,
            "budget_mb": budget, "cores": max(docker_cpus, subject_threads),
            "docker_mb": docker_mb if known else 0, "docker_cpus": docker_cpus if known else 0,
            "too_big": subject_mb > budget,
            # Docker's memory minus the margin is below what one subject needs: it may be killed partway.
            "tight": known and docker_mb - MARGIN_MB < MIN_SUBJECT_MB,
            "summary": (f"{slots} subject(s) at once, {subject_threads} CPUs and {subject_mb / 1024:.0f} GB each "
                        + (f"(Docker may use {docker_mb / 1024:.0f} GB / {docker_cpus} CPUs)" if known
                           else "(Docker not reachable; safe defaults)"))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--threads", default="auto")
    parser.add_argument("--mem-mb", default="auto")
    parser.add_argument("--json", action="store_true")
    a = parser.parse_args()
    p = plan(a.threads, a.mem_mb)
    if a.json:
        print(json.dumps(p))
    else:
        for key in ("threads", "mem_mb", "parallel", "budget_mb", "cores"):
            print(f"RES_{key.upper()}={p[key]}")
        print(f'RES_SUMMARY="{p["summary"]}"')
