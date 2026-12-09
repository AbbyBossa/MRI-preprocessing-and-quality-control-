#!/usr/bin/env python3
"""Convert selected Moon/Flower DICOM subjects to BIDS.

This wrapper does not rename or modify the raw source folders.
It captures dcm2bids output and exit codes, relabels fieldmaps, and optionally
runs a BIDS validator before reporting success/failure.
"""

import argparse
import concurrent.futures
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def load_legacy_module(path: Path):
    spec = importlib.util.spec_from_file_location("bids_legacy_converter", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load fieldmap logic from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def resolve_command(configured: str, name: str) -> str:
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return str(path)
        if shutil.which(configured):
            return configured
        raise FileNotFoundError(f"Configured {name} not found: {configured}")
    found = shutil.which(name)
    if not found:
        raise FileNotFoundError(f"Required command not found on PATH: {name}")
    return found


def discover_subjects(base_dir: Path) -> list[str]:
    if not base_dir.is_dir():
        return []
    return sorted(p.name for p in base_dir.iterdir() if p.is_dir() and not p.name.startswith("."))


def run_conversion(args, session: str, subject: str) -> dict:
    subject_dir = args.source_dirs[session] / subject
    output_dir = args.bids_root
    dcm2bids = resolve_command(args.dcm2bids, "dcm2bids")

    command = [
        dcm2bids,
        "-d", str(subject_dir),
        "-p", subject,
        "-s", session.lower(),
        "-c", str(args.mapping_config),
        "-o", str(output_dir),
        "--auto_extract_entities",
    ]

    started = time.time()
    try:
        env = os.environ.copy()
        converter_bin = str(Path(dcm2bids).expanduser().resolve().parent)
        bin_dirs = [converter_bin]
        if getattr(args, "dcm2niix_dir", None):
            bin_dirs.append(str(args.dcm2niix_dir.expanduser().resolve()))
        env["PATH"] = os.pathsep.join(bin_dirs) + os.pathsep + env.get("PATH", "")
        result = subprocess.run(command, capture_output=True, text=True, timeout=args.timeout,
                                env=env)
        stdout = result.stdout
        stderr = result.stderr
        return_code = result.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = (exc.stderr or "") + f"\nConversion timed out after {args.timeout} seconds"
        return_code = 124
    except OSError as exc:
        stdout = ""
        stderr = str(exc)
        return_code = 127

    return {
        "subject": subject,
        "session": session,
        "subject_dir": str(subject_dir),
        "command": command,
        "returncode": return_code,
        "success": return_code == 0,
        "stdout": stdout,
        "stderr": stderr,
        "elapsed_seconds": round(time.time() - started, 2),
    }


def run_validator(args) -> dict:
    if not args.validate:
        return {"enabled": False, "success": True, "returncode": None, "stdout": "", "stderr": ""}

    validators = []
    if args.bids_validator:
        validators.append([args.bids_validator, str(args.bids_root)])
    if shutil.which("bids-validator"):
        validators.append(["bids-validator", str(args.bids_root)])
    if shutil.which("npx"):
        validators.append(["npx", "--yes", "bids-validator", str(args.bids_root)])

    if not validators:
        return {"enabled": True, "success": False, "returncode": 127,
                "stdout": "", "stderr": "No bids-validator or npx/npx-validator was found"}

    last_error = ""
    for command in validators:
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=args.validation_timeout)
            return {"enabled": True, "success": result.returncode == 0,
                    "returncode": result.returncode, "command": command,
                    "stdout": result.stdout, "stderr": result.stderr}
        except (OSError, subprocess.TimeoutExpired) as exc:
            last_error = str(exc)
    return {"enabled": True, "success": False, "returncode": 124,
            "stdout": "", "stderr": last_error or "BIDS validation failed"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bids-root", required=True, type=Path)
    parser.add_argument("--mapping-config", required=True, type=Path)
    parser.add_argument("--moon-source", type=Path)
    parser.add_argument("--flower-source", type=Path)
    parser.add_argument("--subjects", nargs="*", default=[],
                        help="Subject IDs without sub-. Applies to both selected sessions.")
    parser.add_argument("--moon-subjects", nargs="*", default=[])
    parser.add_argument("--flower-subjects", nargs="*", default=[])
    parser.add_argument("--sessions", nargs="*", choices=["Moon", "Flower"], default=["Moon", "Flower"])
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--validation-timeout", type=int, default=1800)
    parser.add_argument("--dcm2bids", default="")
    parser.add_argument("--bids-validator", default="")
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--legacy-fieldmap-script", type=Path,
                        default=Path(__file__).with_name("dcm2bids_MoonFlower_parallel-20250702b.py"))
    parser.add_argument("--dcm2niix-dir", type=Path, help="Directory containing dcm2niix executable")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.bids_root = args.bids_root.expanduser().resolve()
    args.mapping_config = args.mapping_config.expanduser().resolve()

    if not args.mapping_config.is_file():
        print(f"ERROR: mapping config not found: {args.mapping_config}", file=sys.stderr)
        return 2

    source_dirs = {
        "Moon": args.moon_source.expanduser().resolve() if args.moon_source else None,
        "Flower": args.flower_source.expanduser().resolve() if args.flower_source else None,
    }

    tasks = []
    for session in args.sessions:
        base = source_dirs[session]
        if base is None:
            print(f"ERROR: no source folder configured for {session}", file=sys.stderr)
            return 2
        if not base.is_dir():
            print(f"ERROR: {session} source folder not found: {base}", file=sys.stderr)
            return 2

        if args.subjects:
            selected = args.subjects
        elif session == "Moon":
            selected = args.moon_subjects
        else:
            selected = args.flower_subjects

        selected = [str(s).removeprefix("sub-") for s in (selected or discover_subjects(base))]
        for subject in selected:
            if not (base / subject).is_dir():
                print(f"ERROR: {session} subject folder not found: {base / subject}", file=sys.stderr)
                return 2
            tasks.append((session, subject))

    args.source_dirs = source_dirs
    args.bids_root.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        report = {"dry_run": True, "tasks": [
            {"subject": subject, "session": session,
             "subject_dir": str(source_dirs[session] / subject),
             "bids_root": str(args.bids_root)}
            for session, subject in tasks
        ]}
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
        return 0

    conversions = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = [executor.submit(run_conversion, args, session, subject)
                   for session, subject in tasks]
        for future in concurrent.futures.as_completed(futures):
            conversions.append(future.result())

    conversions.sort(key=lambda item: (item["session"], item["subject"]))

    conversion_success = bool(conversions) and all(item["success"] for item in conversions)
    fieldmap_success = True
    fieldmap_error = ""
    if conversion_success:
        try:
            legacy = load_legacy_module(args.legacy_fieldmap_script)
            legacy.rename_fmaps(args.bids_root)
        except Exception as exc:
            fieldmap_success = False
            fieldmap_error = f"Fieldmap relabeling failed: {exc}"

    validator = run_validator(args)
    success = conversion_success and fieldmap_success and validator["success"]

    report = {
        "success": success,
        "bids_root": str(args.bids_root),
        "conversions": conversions,
        "conversion_success": conversion_success,
        "fieldmap_success": fieldmap_success,
        "fieldmap_error": fieldmap_error,
        "validation": validator,
    }

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n")

    print(json.dumps(report, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
