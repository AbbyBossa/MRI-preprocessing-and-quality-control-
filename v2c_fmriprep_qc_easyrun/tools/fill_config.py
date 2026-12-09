"""
tools/fill_config.py — set up a project's config by answering a few questions.

Called by tools/setup.sh; can also be run on its own (LOCAL, from the pipeline folder):
    python tools/fill_config.py
    python tools/fill_config.py --project pilot --bids /path/to/bids_project --license /path/to/license.txt

Input:  projects/<name>/config.yaml (created from resources/templates/config.yaml if it doesn't
        exist yet), answers typed by the user (or the options above).
Output: projects/<name>/config.yaml with project_name, bids_dir, freesurfer_license and
        test_subjects filled in. Only those lines change, so the explanations in the file are
        kept. The previous version is saved as config.yaml.bak next to it.

Results go to output_root, which is left empty = <bids>/derivatives (the pipeline's convention):
fmriprep/, work/fmriprep/, enigma_qc/ and logs/ inside it.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PLACEHOLDER = "/full/path/to"


def clean_path(text: str) -> Path:
    """Tidy a path typed or dragged into Terminal: quotes, escaped spaces, trailing spaces, ~."""
    text = text.strip().strip("'\"").replace("\\ ", " ")
    return Path(text).expanduser().resolve()


def ask_path(question: str, check, hint: str) -> Path:
    """Ask until the answer passes check(path) -> error message or None."""
    while True:
        answer = input(f"{question}\n  (tip: drag the file or folder into this window, then press Enter)\n> ")
        if not answer.strip():
            continue
        path = clean_path(answer)
        problem = check(path)
        if problem is None:
            return path
        print(f"  ✗ {problem}\n    {hint}\n")


def check_bids(path: Path) -> str | None:
    if not path.is_dir():
        return f"Folder not found: {path}"
    if not (path / "dataset_description.json").is_file():
        return f"{path} has no dataset_description.json, so it isn't the root of a BIDS dataset."
    if not list(path.glob("sub-*")):
        return f"{path} has no sub-* subject folders."
    return None


def ask_project_name(bids: Path | None) -> str:
    """Ask for a project name; suggest one from the dataset's folder (e.g. 'MoonFlowerStudy')."""
    suggestion = ""
    if bids is not None:
        folder = bids.parent if bids.name == "bids_project" else bids
        suggestion = re.sub(r"[^A-Za-z0-9_-]", "", folder.name)
    while True:
        prompt = "Name for this project (letters, digits, _ or -)" + (f" [{suggestion}]" if suggestion else "") + ": "
        answer = input(prompt).strip() or suggestion
        if re.fullmatch(r"[A-Za-z0-9_-]+", answer):
            return answer
        print("  ✗ use only letters, digits, _ and - (no spaces).")


def check_license(path: Path) -> str | None:
    if not path.is_file():
        return f"File not found: {path}"
    if path.stat().st_size == 0:
        return f"{path} is empty."
    return None


def set_value(text: str, key: str, value: str) -> str:
    """Replace the value of a top-level `key:` line, keeping any comment after it."""
    pattern = re.compile(rf"^({re.escape(key)}:\s*)(\S.*?)?(\s+#.*)?$", re.M)
    if not pattern.search(text):
        raise SystemExit(f"The project config has no top-level '{key}:' line; restore it from resources/templates/config.yaml.")
    return pattern.sub(lambda m: f"{m.group(1)}{value}{m.group(3) or ''}", text, count=1)


def quote(path: Path) -> str:
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", help="project name (letters, digits, _ or -); asked if not given")
    parser.add_argument("--bids", help="BIDS dataset folder (skips the question)")
    parser.add_argument("--license", help="FreeSurfer license.txt (skips the question)")
    parser.add_argument("--test-subject", help="subject ID for the test run, without sub- (default: the first found)")
    parser.add_argument("--force", action="store_true", help="fill in even if the config is already filled in")
    args = parser.parse_args()

    bids = clean_path(args.bids) if args.bids else None
    existing = sorted(d.name for d in (REPO / "projects").glob("*") if (d / "config.yaml").is_file())
    if args.project:
        project = args.project
    elif len(existing) == 1 and bids is None:
        project = existing[0]   # setup run again: keep using the one project there is
        print(f"Using project '{project}' (the only one; add --project NAME for another).")
    else:
        if bids is None:   # ask for the data first, so the name can be suggested from it
            bids = ask_path("1) Where is your BIDS dataset? (the folder with dataset_description.json and the sub-* folders)",
                            check_bids, "See docs/data-organization.md for the expected layout.")
        project = ask_project_name(bids)
    config = REPO / "projects" / project / "config.yaml"
    template = REPO / "resources" / "templates" / "config.yaml"
    if not config.exists():
        config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template, config)
        print(f"Created {config.relative_to(REPO)} from the template.")
    text = config.read_text()
    # Only setting lines count (the template's header comment also mentions the placeholder).
    unfilled = re.search(rf'^\w+:\s*"{re.escape(PLACEHOLDER)}', text, re.M)
    if not unfilled and not args.force:
        print(f"{config} is already filled in; nothing changed. (Edit it directly, or rerun with --force.)")
        return 0

    print(f"\nLet's fill in the settings for project '{project}' ({config.relative_to(REPO)}).\n")
    bids = bids or ask_path(
        "1) Where is your BIDS dataset? (the folder with dataset_description.json and the sub-* folders)",
        check_bids, "See docs/data-organization.md for the expected layout.")
    if (problem := check_bids(bids)):
        raise SystemExit(f"✗ {problem}")

    license_file = clean_path(args.license) if args.license else ask_path(
        "\n2) Where is your FreeSurfer license file (license.txt)?",
        check_license, "Get a free one at https://surfer.nmr.mgh.harvard.edu/registration.html")
    if (problem := check_license(license_file)):
        raise SystemExit(f"✗ {problem}")

    subjects = sorted(p.name.removeprefix("sub-") for p in bids.glob("sub-*") if p.is_dir())
    test = (args.test_subject or subjects[0]).removeprefix("sub-")
    if test not in subjects:
        raise SystemExit(f"✗ sub-{test} is not in {bids}. Found: {', '.join('sub-' + s for s in subjects)}")

    for key, value in [
        ("project_name", f'"{project}"'),
        ("bids_dir", quote(bids)),
        ("freesurfer_license", quote(license_file)),
        ("test_subjects", f'["{test}"]'),
    ]:
        text = set_value(text, key, value)

    backup = config.with_name(config.name + ".bak")
    shutil.copy2(config, backup)
    config.write_text(text)

    print(f"""
Saved {config} (previous version: {backup.name}):
  project_name       {project}
  bids_dir           {bids}
  results and logs   {bids / "derivatives"}   (output_root; change it in the file if you like)
  freesurfer_license {license_file}
  test_subjects      sub-{test}   ({len(subjects)} subjects found)

Next:  ./pipeline dryrun -p {project}""")
    if " " in str(bids):
        print("\n⚠ The BIDS path contains a space. fMRIPrep is fine with it, but ENIGMA QC is not;\n"
              "  the pipeline will say so at startup. Renaming the folders avoids this.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
