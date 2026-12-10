"""
Walks through the wizard (gui/app.py) with Streamlit's testing tool, steps 1 to 6, on a temporary
fake project (BIDS folder, fMRIPrep reports, ENIGMA pictures, brain table). Nothing real is run:
the system checks and the "would redo" dry run are replaced by stand-ins. No browser needed.
Also tests review decisions and the time estimate. Run (LOCAL):
    .envs/clinical_gui/bin/python -m pytest -q gui
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml
from streamlit.testing.v1 import AppTest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pipeline_api as api  # noqa: E402
import qc_decisions  # noqa: E402

APP = str(Path(__file__).resolve().parent / "app.py")
N = 30


@pytest.fixture
def fake_pipeline(tmp_path, monkeypatch):
    """A pipeline folder with one project 'demo' whose 30 subjects all finished processing."""
    root = tmp_path / "pipeline"
    (root / "projects" / "demo").mkdir(parents=True)
    (root / "resources" / "templates").mkdir(parents=True)
    real = Path(__file__).resolve().parent.parent
    (root / "resources" / "templates" / "clinical_workbook.xlsx").write_bytes(
        (real / "resources/templates/clinical_workbook.xlsx").read_bytes())
    bids = tmp_path / "study" / "bids_project"
    rng = np.random.default_rng(3)
    for i in range(1, N + 1):
        (bids / f"sub-{i}" / "anat").mkdir(parents=True)
        (bids / f"sub-{i}" / "anat" / f"sub-{i}_T1w.nii.gz").write_bytes(b"")
    (bids / "dataset_description.json").write_text('{"Name": "demo", "BIDSVersion": "1.9.0"}')
    deriv = bids / "derivatives"
    (deriv / "fmriprep").mkdir(parents=True)
    for i in range(1, N + 1):
        (deriv / "fmriprep" / f"sub-{i}.html").write_text(f"<html><body>report sub-{i}</body></html>")
        png = deriv / "enigma_qc" / "subcortical" / f"sub-{i}"
        png.mkdir(parents=True)
        (png / "Subcortical_set_Axial_20.png").write_bytes((real / "docs").exists() and _tiny_png())
    group = np.where(np.arange(N) < 15, "Control", "Patient")
    icv = rng.normal(1.5e6, 1e5, N)
    (deriv / "brain_stats").mkdir()
    pd.DataFrame({"subject_id": [f"sub-{i}" for i in range(1, N + 1)],
                  "Left-Hippocampus": 4000 + 0.002 * icv - np.where(group == "Patient", 200, 0) + rng.normal(0, 80, N),
                  "EstimatedTotalIntraCranialVol": icv}).to_csv(deriv / "brain_stats" / "brain_stats_wide.csv", index=False)
    (root / "projects" / "demo" / "config.yaml").write_text(yaml.safe_dump({"project_name": "demo", "bids_dir": str(bids)}))
    book = tmp_path / "clinical.xlsx"
    with pd.ExcelWriter(book) as w:
        pd.DataFrame({"subject_id": [str(i) if i % 2 else f"sub-{i}" for i in range(1, N + 1)],
                      "age": rng.normal(35, 8, N).round(), "sex": rng.choice(["F", "M"], N), "race": "White",
                      "ethnicity": "Not Hispanic", "years_of_education": 16, "group": group,
                      "HAMD": np.clip(rng.normal(np.where(group == "Patient", 20, 6), 4), 0, 52).round(),
                      "HAMA": rng.integers(0, 57, N)}).to_excel(w, sheet_name="Clinical Data", index=False)
        pd.DataFrame({"assessment": ["HAMD", "HAMA"], "min_score": [0, 0], "max_score": [52, 56],
                      "domain": ["depression", "anxiety"]}).to_excel(w, sheet_name="Clinical Assessments", index=False)
    monkeypatch.setattr(api, "PIPE_DIR", root)
    monkeypatch.setattr(api, "system_checks", lambda: [api.Check("Docker Desktop running", True, "stand-in")])
    monkeypatch.setattr(api, "finished_but_planned", lambda project: [])
    return root, book


def _tiny_png() -> bytes:
    import base64
    return base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg==")


def click(at: AppTest, label: str) -> AppTest:
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception, at.exception
    return at


def test_wizard_end_to_end(fake_pipeline):
    root, book = fake_pipeline
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.title[0].value == "1. Setup check" and any("Everything required is ready" in s.value for s in at.success)
    click(at, "Next →")                                                      # -> 2. Project
    assert at.title[0].value == "2. Project"
    assert any("30 subjects" in m.value for m in at.markdown)
    click(at, "Use this project")
    click(at, "Next →")                                                      # -> 3. Processing
    assert at.title[0].value == "3. Processing"
    table = at.dataframe[0].value
    assert len(table) == N and set(table["fMRIPrep"]) == {"done"} and set(table["ENIGMA QC"]) == {"done"}
    click(at, "Next →")                                                      # -> 4. Review
    assert at.title[0].value == "4. Review subjects"
    at.text_input[0].set_value("AB").run()
    next(r for r in at.radio if r.label.startswith("Include this subject")).set_value("exclude").run()
    click(at, "Save decision")
    decisions = qc_decisions.read(root.parent / "study/bids_project/derivatives/qc/qc_decisions.tsv")
    assert decisions["1"]["decision"] == "exclude" and decisions["1"]["reviewer"] == "AB"
    for s in range(2, N + 1):                                                # the rest: include (as a reviewer would)
        qc_decisions.save(root.parent / "study/bids_project/derivatives/qc/qc_decisions.tsv", str(s), "include", "AB")
    click(at, "Next →")                                                      # -> 5. Clinical data
    assert at.title[0].value == "5. Clinical data"
    next(t for t in at.text_input if t.label.startswith("Workbook file")).set_value(str(book)).run()
    assert not at.error, [e.value for e in at.error]
    assert any("Workbook format is correct: 30 subjects, 2 assessments" in s.value for s in at.success)
    click(at, "Next →")                                                      # -> 6. Analysis
    assert at.title[0].value == "6. Analysis"
    assert any("29 subjects" in e.label for e in at.expander)               # sub-1 excluded in review
    next(r for r in at.radio if r.label == "Choose an analysis").set_value("ttest").run()
    at.selectbox(key="g").set_value("group").run()
    at.multiselect(key="o_clin").set_value(["HAMD_severity"]).run()
    at.radio(key="o_brain_fam").set_value("subcortical volumes (aseg)").run()
    at.multiselect(key="o_brain_aseg").set_value(["Left-Hippocampus"]).run()
    click(at, "Run analysis")
    assert not at.error, [e.value for e in at.error]
    saved = [s.value for s in at.success if "Saved to" in s.value]
    folder = Path(saved[0].split("Saved to ")[1].split("  (")[0])
    assert (folder / "ttest.csv").is_file() and str(folder).startswith(str(root.parent / "study"))


def test_new_project_mode_does_not_reuse_old_project(fake_pipeline):
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["step"], at.session_state["project"] = 2, "demo"     # 'demo' opened earlier
    at.run()
    next(r for r in at.radio if r.label == "What would you like to do?").set_value("Start a new project").run()
    assert next(b for b in at.button if b.label == "Next →").disabled


def test_clinical_step_blocks_on_problems(fake_pipeline, tmp_path):
    root, book = fake_pipeline
    bad = tmp_path / "bad.xlsx"
    sheets = pd.read_excel(book, sheet_name=None)
    sheets["Clinical Data"] = sheets["Clinical Data"].drop(columns=["ethnicity"])
    with pd.ExcelWriter(bad) as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name, index=False)
    at = AppTest.from_file(APP, default_timeout=60)
    at.session_state["step"], at.session_state["project"] = 5, "demo"
    at.run()
    next(t for t in at.text_input if t.label.startswith("Workbook file")).set_value(str(bad)).run()
    assert any("ethnicity" in e.value for e in at.error)
    assert next(b for b in at.button if b.label == "Next →").disabled


def test_review_decisions_file(tmp_path):
    path = tmp_path / "qc" / "qc_decisions.tsv"
    qc_decisions.save(path, "13", "include", "AB")
    qc_decisions.save(path, "13", "exclude", "CD", "hippocampus mislabeled")    # change of mind: latest wins
    qc_decisions.save(path, "2", "include")
    rows = qc_decisions.read(path)
    assert rows["13"]["decision"] == "exclude" and rows["13"]["note"] == "hippocampus mislabeled"
    assert list(rows) == ["2", "13"] and path.read_text().splitlines()[0].split("\t") == qc_decisions.COLUMNS
    with pytest.raises(ValueError):
        qc_decisions.save(path, "5", "maybe")


def test_duration_and_estimate(tmp_path):
    log = tmp_path / "sub-1.log"
    start = datetime(2026, 10, 7, 18, 0, 0)
    log.write_text(f"[{start:%a %b %d %H:%M:%S} EDT {start:%Y}] Starting fMRIPrep for sub-1\n...\n"
                   f"[{start + timedelta(hours=4, minutes=30):%a %b %d %H:%M:%S} EDT {start:%Y}] Finished fMRIPrep for sub-1\n")
    assert api.fmriprep_duration_hours(log) == pytest.approx(4.5)
    assert api.fmriprep_duration_hours(tmp_path / "missing.log") is None


def test_progress_orders_running_subjects_first_and_done_last():
    states = [
        api.SubjectState("7", "done", "done"),
        api.SubjectState("3", "running", "waiting"),
        api.SubjectState("9", "waiting", "waiting"),
        api.SubjectState("5", "done", "done"),
        api.SubjectState("1", "failed", "waiting"),
    ]
    ordered = sorted(states, key=lambda s: ({"running": 0, "waiting": 1, "failed": 2, "done": 3}[s.fmriprep], int(s.subject)))
    assert [s.subject for s in ordered] == ["3", "9", "1", "5", "7"]


def test_running_jobs_name_their_subject():
    """Snakemake 9 writes "wildcards:" after "jobid:", older versions before it. Both must give the
    subject, or the screen lists running subjects as "waiting" and the time left never goes down."""
    log = ("localrule fmriprep:\n    jobid: 4\n    wildcards: subject=33\nShell command:\n"
           "rule fmriprep:\n    wildcards: subject=39\n    jobid: 5\n"
           "rule enigma_qc:\n    jobid: 6\n    wildcards: subject=13\nFinished jobid: 6 (Rule: enigma_qc)\n"
           "Error in rule brain_stats:\n    jobid: 7\n")
    info = api.summarize(log)
    assert info["running"] == ["fmriprep (subject=33)", "fmriprep (subject=39)"]
    assert info["failed"] == ["brain_stats"]


# ---- CPU / memory plan (tools/resources.py) ------------------------------------------------

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import resources  # noqa: E402


@pytest.mark.parametrize("docker_gb, cpus, threads, mem, parallel, each_threads", [
    (24, 16, "auto", "auto", 2, 8),      # this Mac's Docker default-ish
    (40, 16, "auto", "auto", 4, 4),      # recommended on a 48 GB Mac
    (12, 8, "auto", "auto", 1, 8),       # 16 GB student Mac
    (24, 16, 8, 16000, 1, 8),            # fixed settings (original pipeline): one at a time
    (24, 16, "", None, 2, 8),            # missing settings count as auto
])
def test_resource_plan(docker_gb, cpus, threads, mem, parallel, each_threads):
    p = resources.plan(threads, mem, docker_gb * 1024, cpus)
    assert p["parallel"] == parallel and p["threads"] == each_threads
    assert p["parallel"] * p["mem_mb"] <= p["budget_mb"] and p["parallel"] * p["threads"] <= cpus
    assert p["mem_mb"] >= resources.MIN_SUBJECT_MB


def test_tight_docker_is_flagged():
    assert resources.plan("auto", "auto", 8 * 1024, 4)["tight"]
    assert not resources.plan("auto", "auto", 12 * 1024, 8)["tight"]


# --- Sequence mapping (shared default vs project override) -------------------------------------------
def _mapping(path: Path, valid: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{"descriptions": []}' if valid else '{"oops": 1}')
    return path


def test_mapping_defaults_to_shared_config(fake_pipeline):
    root, _ = fake_pipeline
    shared = _mapping(root.parent / "bids_pipeline" / "config.json")
    project = api.load_project("demo")
    mapping, problems = api.resolve_mapping_config(project)
    assert mapping == shared and problems == []
    check = next(c for c in api.conversion_requirements(project) if c.name == "BIDS sequence mapping")
    assert check.ok and check.detail == str(shared)


def test_missing_shared_mapping_is_reported(fake_pipeline):
    project = api.load_project("demo")
    check = next(c for c in api.conversion_requirements(project) if c.name == "BIDS sequence mapping")
    assert not check.ok and "not found" in check.fix


def test_project_mapping_override_and_back_to_shared(fake_pipeline, tmp_path):
    root, _ = fake_pipeline
    shared = _mapping(root.parent / "bids_pipeline" / "config.json")
    own = _mapping(tmp_path / "own_mapping.json")
    project = api.load_project("demo")

    ok, _ = api.set_project_mapping(project, _mapping(tmp_path / "bad.json", valid=False))
    assert not ok and "mapping_config" not in (project.config.get("bids_conversion") or {})

    ok, _ = api.set_project_mapping(project, own)
    assert ok and api.resolve_mapping_config(api.load_project("demo")) == (own.resolve(), [])

    api.use_shared_mapping(project)
    reloaded = api.load_project("demo")
    assert api.resolve_mapping_config(reloaded) == (shared, [])
    assert reloaded.config["project_name"] == "demo"  # rest of the config kept
