"""
gui/reports.py — make a subject's QC material viewable inside the wizard (read-only).

fmriprep_report_html(): fMRIPrep's sub-<ID>.html with its figures (./sub-<ID>/figures/*.svg|png)
    embedded, so it displays inside the screen. The original report is not changed.
enigma_images(): the subject's ENIGMA QC pictures to show for review, overview pictures first.
"""

import base64
import re
from pathlib import Path

MIME = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif"}


def fmriprep_report_html(output_dir: Path, subject: str) -> str | None:
    report = output_dir / f"sub-{subject}.html"
    if not report.is_file():
        return None
    html = report.read_text(errors="replace")

    def embed(match: re.Match) -> str:
        attr, path = match.group(1), match.group(2)
        file = (output_dir / path).resolve()
        if output_dir.resolve() not in file.parents or not file.is_file() or file.suffix.lower() not in MIME:
            return match.group(0)
        data = base64.b64encode(file.read_bytes()).decode()
        return f'{attr}="data:{MIME[file.suffix.lower()]};base64,{data}"'

    # img src / object data / a href pointing at files next to the report
    return re.sub(r'\b(src|data|href)="(\./[^"]+|sub-[^"]+)"', embed, html)


def enigma_images(enigma_dir: Path, subject: str) -> dict[str, list[Path]]:
    """{'Subcortical overview': [...], 'Cortical overview': [...], 'Subcortical structures': [...]}.
    Full-size pictures only (the *_70_* copies are the webpages' small thumbnails)."""
    def pngs(module: str, pattern: str) -> list[Path]:
        return sorted(p for p in (enigma_dir / module / f"sub-{subject}").glob(pattern) if "_70_" not in p.name)
    groups = {"Subcortical overview": pngs("subcortical", "Subcortical_set_*.png"),
              "Cortical overview": pngs("cortical", "Cortical_set_*.png"),
              "Subcortical structures (each)": [p for p in pngs("subcortical", "*.png") if not p.name.startswith("Subcortical_set")]}
    return {name: files for name, files in groups.items() if files}
