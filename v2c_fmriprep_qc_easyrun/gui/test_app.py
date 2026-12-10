"""
Walks through the wizard (gui/app.py) with Streamlit's testing tool, steps 1 to 6, on a temporary
fake project (BIDS folder, fMRIPrep reports, ENIGMA pictures, brain table). Nothing real is run:
the system checks and the "would redo" dry run are replaced by stand-ins. No browser needed.
Also tests review decisions and the time estimate. Run (LOCAL):
    .envs/clinical_gui/bin/python -m pytest -q gui
"""

import json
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
    click(at, "Use this project")                     # BIDS project: straight to 4. Processing
    assert at.title[0].value == "4. Processing"
    table = at.dataframe[0].value
    assert len(table) == N and set(table["fMRIPrep"]) == {"done"} and set(table["ENIGMA QC"]) == {"done"}
    click(at, "Next →")                                                      # -> 5. Review
    assert at.title[0].value == "5. Review subjects"
    at.text_input[0].set_value("AB").run()
    next(r for r in at.radio if r.label.startswith("Include this subject")).set_value("exclude").run()
    click(at, "Save decision")
    decisions = qc_decisions.read(root.parent / "study/bids_project/derivatives/qc/qc_decisions.tsv")
    assert decisions["1"]["decision"] == "exclude" and decisions["1"]["reviewer"] == "AB"
    for s in range(2, N + 1):                                                # the rest: include (as a reviewer would)
        qc_decisions.save(root.parent / "study/bids_project/derivatives/qc/qc_decisions.tsv", str(s), "include", "AB")
    click(at, "Next →")                                                      # -> 6. Clinical data
    assert at.title[0].value == "6. Clinical data"
    next(t for t in at.text_input if t.label.startswith("Workbook file")).set_value(str(book)).run()
    assert not at.error, [e.value for e in at.error]
    assert any("Workbook format is correct: 30 subjects, 2 assessments" in s.value for s in at.success)
    click(at, "Next →")                                                      # -> 7. Analysis
    assert at.title[0].value == "7. Analysis"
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
    at.session_state["step"], at.session_state["project"] = 6, "demo"     # 6. Clinical data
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


# --- Projects that start from raw DICOMs -------------------------------------------------------------
@pytest.fixture
def dicom_study(fake_pipeline, tmp_path, monkeypatch):
    """Raw Moon/Flower folders, a license, and a stand-in dcm2bids environment whose scaffold
    makes the same top-level files as the real dcm2bids_scaffold."""
    root, _ = fake_pipeline
    real = Path(__file__).resolve().parent.parent
    (root / "resources" / "templates" / "config.yaml").write_text((real / "resources/templates/config.yaml").read_text())
    raw = tmp_path / "raw"
    for session, subjects in (("moon", ["101", "102", "103"]), ("flower", ["101", "104"])):
        for s in subjects:
            (raw / session / s).mkdir(parents=True)
            (raw / session / s / "IM0001.dcm").write_bytes(b"")
    license_file = tmp_path / "license.txt"
    license_file.write_text("x")
    env = tmp_path / "envs" / "dcm2bids"
    (env / "bin").mkdir(parents=True)
    (env / "bin" / "dcm2bids").write_text("#!/bin/sh\n")
    scaffold = env / "bin" / "dcm2bids_scaffold"
    scaffold.write_text('#!/bin/sh\nmkdir -p "$2/code" "$2/sourcedata" "$2/derivatives"\n'
                        'echo \'{"Name": "x", "BIDSVersion": "1.9.0"}\' > "$2/dataset_description.json"\n')
    scaffold.chmod(0o755)
    monkeypatch.setattr(api, "dcm2bids_env", lambda: env)
    parent = tmp_path / "studies"
    parent.mkdir()
    return parent, raw, license_file


def _create(dicom_study, name="mf"):
    parent, raw, license_file = dicom_study
    return api.create_dicom_project(name, parent / "BIDS_MoonFlower", raw / "moon", raw / "flower", license_file)


def test_create_dicom_project_scaffolds_and_links(dicom_study):
    parent, raw, _ = dicom_study
    ok, message = _create(dicom_study)
    assert ok, message
    bids = parent / "BIDS_MoonFlower" / "bids_project"
    assert (bids / "dataset_description.json").is_file()

    project = api.load_project("mf")
    conversion = project.config["bids_conversion"]
    assert project.bids_dir == bids and conversion["enabled"] is True
    assert conversion["moon_source"] == str((raw / "moon").resolve())
    assert project.config["test_subjects"] == ["101"]
    assert "# " in project.config_file.read_text()  # template's explanations kept

    moon_links = sorted(p.name for p in (bids / "sourcedata" / "MoonReward").iterdir())
    assert moon_links == ["101", "102", "103"]
    link = bids / "sourcedata" / "FlowerThreat" / "104"
    assert link.is_symlink() and link.resolve() == (raw / "flower" / "104").resolve()


def test_create_dicom_project_needs_existing_folder_above_parent(dicom_study):
    parent, raw, license_file = dicom_study
    ok, message = api.create_dicom_project("mf", parent / "typo" / "BIDS_MoonFlower", raw / "moon",
                                           raw / "flower", license_file)
    assert not ok and "doesn't exist" in message and not (parent / "typo").exists()


def test_create_dicom_project_refuses_existing_folder(dicom_study):
    parent, _, _ = dicom_study
    (parent / "BIDS_MoonFlower" / "bids_project").mkdir(parents=True)
    (parent / "BIDS_MoonFlower" / "bids_project" / "keep.txt").write_text("mine")
    ok, message = _create(dicom_study)
    assert not ok and "already exists" in message
    assert "mf" not in api.list_projects()


def test_choose_subjects_updates_links_and_never_touches_real_folders(dicom_study):
    parent, raw, _ = dicom_study
    _create(dicom_study)
    project = api.load_project("mf")
    moon_dir = project.bids_dir / "sourcedata" / "MoonReward"
    (moon_dir / "notes").mkdir()                      # a real folder someone put there

    ok, _ = api.set_conversion_subjects(project, {"moon": ["102"], "flower": []})
    assert ok
    project = api.load_project("mf")
    assert api.conversion_selection(project) == {"moon": (["101", "102", "103"], ["102"]),
                                                 "flower": (["101", "104"], [])}
    assert sorted(p.name for p in moon_dir.iterdir()) == ["102", "notes"]
    assert not any((project.bids_dir / "sourcedata" / "FlowerThreat").iterdir())
    assert (raw / "moon" / "101" / "IM0001.dcm").is_file()   # originals untouched
    assert project.config["test_subjects"] == ["102"]

    ok, message = api.set_conversion_subjects(project, {"moon": [], "flower": []})
    assert not ok and "at least one" in message


def test_conversion_status_lists_subjects_not_converted_yet(dicom_study):
    _create(dicom_study)
    project = api.load_project("mf")
    api.set_conversion_subjects(project, {"moon": ["101", "102"], "flower": []})
    project = api.load_project("mf")
    logs = project.output_root / "logs" / "bids_conversion"
    logs.mkdir(parents=True)
    (logs / "all.done").write_text("")
    (logs / "all.report.json").write_text(json.dumps({"success": True, "conversions": [
        {"session": "Moon", "subject": "101", "success": True}]}))
    status = api.conversion_status(project)
    assert status["pending"] == [("Moon", "102")] and not status["done"]

    api.set_conversion_subjects(project, {"moon": ["101"], "flower": []})
    assert api.conversion_status(api.load_project("mf"))["done"]


def test_subject_picker_select_and_deselect_all(dicom_study):
    _create(dicom_study)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["project"] = "mf"
    at.session_state["step"] = 3
    at.run()
    assert not at.exception, at.exception
    assert [c.label for c in at.checkbox if c.key.startswith("conv_mf_moon")] == ["101", "102", "103"]

    next(b for b in at.button if b.key == "none_mf_moon").click().run()
    next(b for b in at.button if b.key == "none_mf_flower").click().run()
    assert "Choose at least one subject to convert." in [w.value for w in at.warning]

    next(c for c in at.checkbox if c.key == "conv_mf_flower_104").check().run()
    assert api.conversion_selection(api.load_project("mf"))["flower"][1] == ["104"]
    assert api.conversion_selection(api.load_project("mf"))["moon"][1] == []

    next(b for b in at.button if b.key == "all_mf_moon").click().run()
    assert api.conversion_selection(api.load_project("mf"))["moon"][1] == ["101", "102", "103"]
    assert not at.exception, at.exception


def test_new_dicom_project_form_defaults_to_desktop(dicom_study, monkeypatch, tmp_path):
    home = tmp_path / "home"
    (home / "Desktop").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["step"] = 2
    at.run()
    next(r for r in at.radio if r.label == "What would you like to do?").set_value("Start a new project").run()
    next(r for r in at.radio if r.label == "Your data").set_value("Start from raw DICOMs").run()
    box_b = next(t for t in at.text_input if t.key == "dicom_location")
    assert box_b.value == "" and box_b.disabled            # A is the default; B is locked

    # A) a typed name goes on the Desktop
    next(t for t in at.text_input if t.key == "dicom_folder_name").input("BIDS_MoonFlower").run()
    shown = " ".join(i.value for i in at.info)
    assert str(home / "Desktop" / "BIDS_MoonFlower" / "bids_project") in shown and "is new" in shown

    next(t for t in at.text_input if t.key == "dicom_folder_name").input("bad name").run()
    assert any("no spaces" in e.value for e in at.error)

    # switching to B clears and locks A; a chosen folder is the parent itself
    next(r for r in at.radio if r.key == "dicom_where").set_value("B) Choose a parent folder").run()
    box_a = next(t for t in at.text_input if t.key == "dicom_folder_name")
    assert box_a.value == "" and box_a.disabled
    elsewhere = tmp_path / "lab"
    elsewhere.mkdir()
    next(t for t in at.text_input if t.key == "dicom_location").input(str(elsewhere)).run()
    assert str(elsewhere / "bids_project") in " ".join(i.value for i in at.info)

    # and back to A: B is cleared
    next(r for r in at.radio if r.key == "dicom_where").set_value("A) Type a parent folder name").run()
    assert next(t for t in at.text_input if t.key == "dicom_location").value == ""
    assert not at.info or "lab" not in " ".join(i.value for i in at.info)
    assert not at.exception, at.exception


def test_both_new_project_forms_use_the_same_fields(fake_pipeline, tmp_path):
    root, _ = fake_pipeline
    license_file = tmp_path / "license.txt"
    license_file.write_text("x")
    bids = api.load_project("demo").bids_dir
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["step"] = 2
    at.run()
    next(r for r in at.radio if r.label == "What would you like to do?").set_value("Start a new project").run()

    labels = {}
    for kind in ("My data is already BIDS", "Start from raw DICOMs"):
        next(r for r in at.radio if r.label == "Your data").set_value(kind).run()
        labels[kind] = [t.label for t in at.text_input]
    for shared in ("Project name: shown in this app's project list (letters, digits, _ or -)",
                   "FreeSurfer license file (license.txt)"):
        assert all(shared in found for found in labels.values()), shared

    next(r for r in at.radio if r.label == "Your data").set_value("My data is already BIDS").run()
    next(t for t in at.text_input if t.key == "new_name").input("demo2").run()
    next(t for t in at.text_input if t.key == "new_bids_path").input(str(bids)).run()
    next(t for t in at.text_input if t.key == "new_license_path").input(str(license_file)).run()
    assert any(f"Will use: `{bids}`" in i.value for i in at.info)
    assert not next(b for b in at.button if b.key == "create_bids").disabled
    assert not at.exception, at.exception


def test_remove_project_keeps_data_and_can_be_restored(fake_pipeline, monkeypatch):
    root, _ = fake_pipeline
    bids = api.load_project("demo").bids_dir
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["step"], at.session_state["project"] = 2, "demo"
    at.run()
    next(b for b in at.button if b.key == "remove_project").click().run()
    assert any("Remove \"demo\" from this list?" in m.value for m in at.markdown)
    next(b for b in at.button if b.key == "remove_cancel").click().run()
    assert api.list_projects() == ["demo"]

    next(b for b in at.button if b.key == "remove_project").click().run()
    next(b for b in at.button if b.key == "remove_confirm").click().run()
    assert not at.exception, at.exception
    assert api.list_projects() == [] and at.session_state["project"] is None
    assert any("Removed 'demo'" in s.value for s in at.success)
    assert (bids / "dataset_description.json").is_file()                     # data untouched
    kept = list((root / "projects" / ".removed").glob("demo-*/config.yaml"))
    assert len(kept) == 1                                                     # settings recoverable


def test_running_project_cannot_be_removed(fake_pipeline, monkeypatch):
    monkeypatch.setattr(api, "run_alive", lambda record: True)
    ok, message = api.remove_project("demo")
    assert not ok and "running" in message and api.list_projects() == ["demo"]
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["step"], at.session_state["project"] = 2, "demo"
    at.run()
    assert next(b for b in at.button if b.key == "remove_project").disabled


def test_creating_dicom_project_moves_on_to_conversion(dicom_study):
    parent, raw, lic = dicom_study
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["step"] = 2
    at.run()
    next(r for r in at.radio if r.label == "What would you like to do?").set_value("Start a new project").run()
    next(r for r in at.radio if r.label == "Your data").set_value("Start from raw DICOMs").run()
    next(t for t in at.text_input if t.key == "new_name").input("mf").run()
    next(r for r in at.radio if r.key == "dicom_where").set_value("B) Choose a parent folder").run()
    for key, value in (("dicom_location", parent / "S"), ("dicom_moon", raw / "moon"),
                       ("dicom_flower", raw / "flower"), ("new_license_path", lic)):
        next(t for t in at.text_input if t.key == key).input(str(value)).run()
    next(b for b in at.button if b.key == "create_dicom").click().run()
    assert not at.exception, at.exception
    assert at.title[0].value == "3. BIDS Conversion" and at.session_state["project"] == "mf"
    assert any("Project 'mf' created" in s.value for s in at.success)


def test_finished_conversion_shows_summary_not_raw_json(dicom_study):
    _create(dicom_study)
    project = api.load_project("mf")
    api.set_conversion_subjects(project, {"moon": ["101"], "flower": []})
    logs = api.load_project("mf").output_root / "logs" / "bids_conversion"
    logs.mkdir(parents=True)
    (logs / "all.done").write_text("")
    (logs / "all.log").write_text("Renaming fmap ...\n")
    (logs / "all.report.json").write_text(json.dumps({
        "success": True, "conversion_success": True, "fieldmap_success": True, "fieldmap_error": "",
        "conversions": [{"session": "Moon", "subject": "101", "success": True, "returncode": 0,
                         "elapsed_seconds": 257.3, "subject_dir": "/raw/moon/101",
                         "stdout": "\x1b[38;5;39mINFO    | --- dcm2bids start ---\x1b[0m\n", "stderr": ""}]}))
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["project"], at.session_state["step"] = "mf", 3
    at.run()
    assert not at.exception, at.exception
    assert not at.json                                                  # no raw report
    table = at.dataframe[0].value                                        # By subject (default)
    assert table.iloc[0].to_dict() == {"Subject": "sub-101", "Moon": "✅ 4.3 min"}
    shown = " ".join(c.value for c in at.code)
    assert "dcm2bids start" in shown and "\x1b" not in shown           # colour codes removed
    assert [t.label for t in at.tabs] == ["Fieldmaps ⚠️", "dcm2bids output", "Full log"]  # stub log: no fmap lines
    assert at.expander[0].label == "✅ Results: Moon: 1 converted · none failed"
    fmap = at.dataframe[1].value                                         # fieldmaps, by subject
    assert list(fmap.columns) == ["Subject", "Moon"] and fmap.iloc[0]["Moon"].startswith("⚠️ no fieldmaps")
    assert [b.label for b in at.selectbox][-2:] == ["Subject (type to search)", "Session"]
    next(r for r in at.radio if r.key == "conversion_view").set_value("By session").run()
    assert at.dataframe[0].value.iloc[0].to_dict() == {"Subject": "sub-101", "Result": "✅ 4.3 min"}
    assert not at.exception, at.exception


def test_fieldmap_summary_flags_sessions_that_need_a_look():
    log = "\n".join([
        "2026 - MainThread - /x/bids/sub-1/ses-moon: sub-1_ses-moon_acq-reward_dir-AP_run-01_epi.json -> acq-rest dir-AP IntendedFor=['a']",
        "2026 - MainThread - /x/bids/sub-1/ses-moon: sub-1_ses-moon_acq-reward_dir-PA_run-01_epi.json -> acq-rest dir-PA IntendedFor=['a']",
        "2026 - MainThread - /x/bids/sub-1/ses-moon: sub-1_ses-moon_acq-reward_dir-AP_run-02_epi.json -> acq-reward dir-AP IntendedFor=['b']",
        "2026 - MainThread - No rest func found in /x/bids/sub-2/ses-flower",
    ])
    conversions = [{"subject": "1", "session": "Moon", "success": True},
                   {"subject": "2", "session": "Flower", "success": True},
                   {"subject": "3", "session": "Moon", "success": True},
                   {"subject": "4", "session": "Moon", "success": False}]
    rows = {r["Subject"]: r for r in api.fieldmap_summary(log, conversions)}
    assert rows["sub-1"]["Fieldmaps relabeled"] == "rest: AP+PA · reward: AP" and rows["sub-1"]["Check"] == "✅"
    assert rows["sub-2"]["Check"].startswith("⚠️ no rest scan found")
    assert rows["sub-3"]["Check"].startswith("⚠️ no fieldmaps were relabeled")
    assert "sub-4" not in rows                                       # failed conversions are listed above instead
