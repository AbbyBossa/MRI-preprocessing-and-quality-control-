"""
tools/run_status.py — summarize a Snakemake run log for `./pipeline status`.

Usage:  python tools/run_status.py <snakemake log file>
Input:  the log a run writes (runs/<project>/<time>_run.log, or .snakemake/log/*.log).
Output: plain-language lines: progress ("3 of 9 steps (33%) done"), jobs running now (rule
        and subject), jobs that failed, and whether the run finished. Reads only; changes nothing.
"""

import re
import sys
from pathlib import Path


def summarize(text: str) -> dict:
    started: dict[str, str] = {}   # jobid -> "rule (wildcards)"
    finished: set[str] = set()
    failed: list[str] = []
    rule = wildcards = jobid = None   # the job being read: "rule x:" and its indented lines
    for line in text.splitlines():
        stripped = line.strip()
        if rule and not line.startswith((" ", "\t")):
            rule = None                   # its block ended (e.g. at "Shell command:")
        if m := re.match(r"^(?:local)?rule (\S+):$", stripped):
            rule, wildcards, jobid = m.group(1), None, None
        elif rule and stripped.startswith("wildcards:"):
            # Comes after "jobid:" in Snakemake 9 and before it in older versions: accept both.
            wildcards = stripped.removeprefix("wildcards:").strip()
        elif rule and (m := re.match(r"^jobid: (\d+)$", stripped)):
            jobid = m.group(1)
        elif m := re.match(r"^Finished jobid: (\d+)", stripped):
            finished.add(m.group(1))
        elif m := re.match(r"^Error in rule (\S+):", stripped):
            failed.append(m.group(1))
        if rule and jobid:
            started[jobid] = rule + (f" ({wildcards})" if wildcards else "")
    progress = re.findall(r"\d+ of \d+ steps \(\d+%\) done", text)
    return {
        "progress": progress[-1] if progress else "",
        "running": [job for jobid, job in started.items() if jobid not in finished and job.split()[0] not in failed],
        "failed": sorted(set(failed)),
        "done": bool(re.search(r"steps \(100%\) done|Nothing to be done", text)),
        "out_of_memory": bool(re.search(r"exit status 137|exit code 137|\bKilled\b|MemoryError", text)),
    }


def main(log_file: Path) -> None:
    if not log_file.is_file():
        print(f"progress: (no log found at {log_file})")
        return
    info = summarize(log_file.read_text(errors="replace"))
    print(f"progress: {info['progress'] or 'starting (no step finished yet)'}")
    if info["running"]:
        print("now on:   " + "; ".join(info["running"]))
    if info["failed"]:
        print("failed:   " + ", ".join(info["failed"]))
    if info["out_of_memory"]:
        print("hint:     'exit 137' / 'Killed' means out of memory: give Docker more memory or use fewer CPUs.")
    print(f"result:   {'finished' if info['done'] else 'not finished'}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
