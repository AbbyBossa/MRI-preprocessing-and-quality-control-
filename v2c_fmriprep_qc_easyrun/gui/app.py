"""
gui/app.py — the pipeline's step-by-step screen (wizard): one step at a time, with Back / Next.

  1 Setup check     2 Project     3 BIDS Conversion     4 Processing     5 Review subjects     6 Clinical data     7 Analysis

Open it with:  ./pipeline gui     (shown in your web browser; runs on THIS computer only, 127.0.0.1)
This file only shows things and collects choices. The work is done by tested modules:
pipeline_api.py (checks, projects, runs, progress), qc_decisions.py (include/exclude), reports.py
(fMRIPrep report, ENIGMA images), workbook.py (clinical workbook), analysis_view.py + stats_engine.py
(statistics), results.py (saving). Runs keep going if the browser or this screen is closed.
"""

import re
import sys
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analysis_view  # noqa: E402
import pipeline_api as api  # noqa: E402
import qc_decisions  # noqa: E402
import reports  # noqa: E402
import workbook as wb  # noqa: E402

STEPS = ["Setup check", "Project", "BIDS Conversion", "Processing", "Review subjects", "Clinical data", "Analysis"]
TEMPLATE = api.PIPE_DIR / "resources" / "templates" / "clinical_workbook.xlsx"

st.set_page_config(page_title="Neuroimaging pipeline", layout="wide")
state = st.session_state
qp = st.query_params
state.setdefault("step", int(qp.get("step", 1)))
state.setdefault("project", qp.get("project", ""))


def go(step: int) -> None:
    state.step = step
    qp["step"] = str(step)
    if state.project:
        qp["project"] = state.project


def open_project(name: str, message: str = "") -> None:
    """Select a project and move on: raw-DICOM projects to BIDS Conversion, BIDS projects to Processing.
    The message (e.g. 'Project created') is shown at the top of that step."""
    state.project = name
    if message:
        state.flash = message
    go(3 if api.conversion_status(api.load_project(name))["enabled"] else 4)
    st.rerun()


def nav(next_ok: bool = True, why_not: str = "") -> None:
    """Back / Next buttons at the bottom of every step."""
    st.divider()
    left, _, right = st.columns([1, 4, 1])
    if state.step > 1 and left.button("← Back", width="stretch"):
        go(state.step - 1); st.rerun()
    if state.step < len(STEPS):
        if right.button("Next →", type="primary", width="stretch", disabled=not next_ok):
            go(state.step + 1); st.rerun()
        if not next_ok and why_not:
            right.caption(why_not)


# ---- sidebar: where am I ------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### Steps")
    for i, name in enumerate(STEPS, start=1):
        marker = "▶" if i == state.step else ("✓" if i < state.step else "·")
        if st.button(f"{marker}  {i}. {name}", key=f"nav{i}", width="stretch", disabled=i > state.step and not state.project):
            go(i); st.rerun()
    if state.project:
        st.caption(f"Project: **{state.project}**")
    st.caption("Runs on this computer only. Closing this window doesn't stop a run.")

st.title(f"{state.step}. {STEPS[state.step - 1]}")
if state.get("flash"):
    st.success(state.pop("flash"))


# ---- 1. Setup check -------------------------------------------------------------------------------
@st.fragment(run_every="5s")
def setup_output_panel() -> None:
    setup = api.setup_status()
    if setup["running"]:
        st.info(f"Setup is running (process {setup['pid']}). It may download software and can take several minutes.")
    elif setup["log"]:
        if "Setup complete" in setup["log"]:
            st.success("Setup finished successfully.")
        elif "Still to do" in setup["log"]:
            st.warning("Setup finished with items left to do.")
        elif setup["pid"]:
            st.warning("Setup stopped before completion.")
    if setup["log"]:
        with st.expander("Setup output"):
            st.code(setup["log"][-16000:] or "No output yet.")


def step_setup() -> None:
    st.write("Checks that everything the pipeline needs is installed and running on this computer.")

    setup = api.setup_status()
    setup_cols = st.columns([1, 1, 1, 2])
    if setup_cols[0].button("Test setup (dry run)", disabled=setup["running"]):
        ok, message = api.start_setup(dry_run=True)
        (st.success if ok else st.warning)(message)
        st.rerun()
    if setup_cols[1].button("Check again"):
        st.rerun()

    confirm_setup = setup_cols[2].checkbox("I understand setup may install software", value=False)
    if setup_cols[2].button("Run setup", type="primary", disabled=setup["running"] or not confirm_setup):
        ok, message = api.start_setup()
        (st.success if ok else st.warning)(message)
        st.rerun()

    setup_output_panel()

    with st.spinner("Checking…"):
        checks = api.system_checks()
    current_section = ""
    for i, c in enumerate(checks):
        if c.name == "Snakemake (the pipeline's engine)":
            section = "Pipeline engine"
        elif "DICOM conversion" in c.name or c.name == "dcm2bids and dcm2niix":
            section = "DICOM → BIDS conversion"
        elif c.name.startswith("Docker") or c.name.startswith("Memory") or c.name.startswith("fMRIPrep"):
            section = "fMRIPrep processing"
        elif c.name.startswith("MATLAB"):
            section = "ENIGMA QC"
        elif c.name == "Free disk space":
            section = "Disk & workspace"
        else:
            section = "Other requirements"

        if section != current_section:
            st.markdown(f"#### {section}")
            current_section = section

        box = st.container(border=True)
        icon = "✅" if c.ok else ("❌" if c.required else "⚠️")
        box.markdown(f"{icon} **{c.name}**" + (f" — {c.detail}" if c.detail else "") + ("" if c.required else "  *(optional)*"))
        if not c.ok:
            box.write(f"What to do: {c.fix}")
            if c.action and box.button({"open_docker": "Open Docker Desktop", "open_matlab": "Open MATLAB",
                                        "pull_image": "Download fMRIPrep now",
                                        "setup_bids": "Set up BIDS converter"}[c.action], key=f"act{i}"):
                box.info(api.do_action(c.action))
    missing = [c.name for c in checks if c.required and not c.ok]
    if missing:
        st.warning("Fix the items marked ❌, then press 'Check again'. (⚠️ items are optional or can wait.)")
    else:
        st.success("Everything required is ready.")
    nav(not missing, "Fix the ❌ items first")


# ---- 2. Project --------------------------------------------------------------------------------------
def step_project() -> None:
    projects = api.list_projects()
    if state.get("removed_message"):
        st.success(state.pop("removed_message"))
    mode = st.radio("What would you like to do?", ["Open an existing project", "Start a new project"],
                    index=0 if projects else 1, horizontal=True)
    if mode.startswith("Open"):
        if not projects:
            st.info("No projects yet: start a new one.")
        else:
            pick = st.selectbox("Project", projects, index=projects.index(state.project) if state.project in projects else 0)
            project = api.load_project(pick)
            subjects, problems, notes = api.check_bids_folder(project.bids_dir)
            st.write(f"BIDS folder: `{project.bids_dir}`  \nResults and logs: `{project.output_root}`")
            for p in problems:
                st.error(p)
            if subjects:
                st.write(f"{len(subjects)} subjects: " + ", ".join(f"sub-{s}" for s in subjects))
            if st.button("Use this project", type="primary"):
                open_project(pick)
            remove_project_box(pick, project)
    else:
        st.write("A project = one study: its BIDS data, its settings, and where its results go.")
        kind = st.radio("Your data", ["My data is already BIDS", "Start from raw DICOMs"], horizontal=True, key="new_kind")
        if kind.startswith("Start"):
            new_dicom_project()
        else:
            new_bids_project()
    if state.project:
        st.info(f"Current project: **{state.project}**")
    # In "new project" mode, Next waits until the new project exists, so a previously opened
    # project can't be used by mistake.
    new_mode_unfinished = mode.startswith("Start") and state.get("created_project") != state.project
    nav(bool(state.project) and not new_mode_unfinished,
        "Create the new project first" if new_mode_unfinished else "Open or create a project first")


def remove_project_box(pick: str, project) -> None:
    """'Remove project…' for the selected project, with a confirmation that says what is (not) deleted."""
    st.divider()
    running = api.run_alive(api.run_record(pick))
    if state.get("confirm_remove") != pick:
        if st.button("Remove project…", key="remove_project", disabled=running):
            state.confirm_remove = pick; st.rerun()
        st.caption("Removes the selected project from this list, e.g. a test or a study you won't continue. "
                   "Your data and results are not deleted." if not running else
                   f"'{pick}' is running right now, so it can't be removed. Stop the run on the Processing step first.")
        return
    with st.container(border=True):
        st.markdown(f"**Remove \"{pick}\" from this list?**")
        st.write("This only removes the project from this app. Nothing below is deleted:")
        st.markdown(f"- BIDS folder: `{project.bids_dir}` stays\n- Results and logs: `{project.output_root}` stay")
        st.caption(f"The project's settings are moved to `projects/.removed/`, so it can be restored later "
                   f"by moving its folder back into `projects/`.")
        cols = st.columns([1, 1, 3])
        if cols[0].button(f"Remove \"{pick}\"", key="remove_confirm"):
            ok, message = api.remove_project(pick)
            state.confirm_remove = None
            if ok:
                state.removed_message = message
                if state.project == pick:
                    state.project = None
            else:
                st.error(message); return
            st.rerun()
        if cols[1].button("Cancel", key="remove_cancel"):
            state.confirm_remove = None; st.rerun()


def _clean(text: str) -> Path | None:
    text = text.strip().strip("'\"").replace("\\ ", " ")
    return Path(text).expanduser() if text else None


def path_field(label: str, key: str, prompt: str, file: bool = False, help: str | None = None,
               start_in: Path | None = None, placeholder: str | None = None, disabled: bool = False) -> Path | None:
    """A text box for a path with a 'Choose…' button that opens the Mac's file/folder window."""
    cols = st.columns([4, 1])
    if cols[1].button("Choose file…" if file else "Choose folder…", key=f"pick_{key}", disabled=disabled):
        chosen = api.choose_file_dialog(prompt) if file else api.choose_folder_dialog(prompt, start_in)
        if chosen:
            state[key] = chosen
    return _clean(cols[0].text_input(label, key=key, help=help, placeholder=placeholder, disabled=disabled))


def _desktop() -> Path:
    desktop = Path.home() / "Desktop"
    return desktop if desktop.is_dir() else Path.home()


def project_name_field() -> str:
    return st.text_input("Project name: shown in this app's project list (letters, digits, _ or -)", key="new_name",
                         placeholder="MoonFlower").strip()


def license_field() -> Path | None:
    """FreeSurfer license, same field in both new-project forms. Shows a problem if the file isn't usable."""
    path = path_field("FreeSurfer license file (license.txt)", "new_license_path", "Choose your FreeSurfer license.txt",
                      file=True, placeholder="(not chosen)",
                      help="Free from https://surfer.nmr.mgh.harvard.edu/registration.html")
    if path and not (path.is_file() and path.stat().st_size > 0):
        st.error("License file not found (or empty).")
        return None
    return path


def _project_created(ok: bool, message: str, name: str) -> None:
    (st.success if ok else st.error)(message)
    if ok:
        state.created_project = name
        open_project(name, message)


def new_dicom_project() -> None:
    """Raw DICOMs: make <parent>/bids_project (dcm2bids_scaffold) and a project that converts into it."""
    name = project_name_field()
    desktop = _desktop()

    where = st.radio("Where should the study go? (`bids_project` is created inside the parent folder)",
                     ["A) Type a parent folder name", "B) Choose a parent folder"], horizontal=True, key="dicom_where")
    use_a = where.startswith("A")
    state["dicom_location" if use_a else "dicom_folder_name"] = ""   # the unused option is cleared and locked
    folder_name = st.text_input(f"A) Parent folder name: it is created on your {desktop.name}",
                                key="dicom_folder_name", placeholder="BIDS_MoonFlower", disabled=not use_a).strip()
    chosen = path_field("B) Parent folder anywhere (the window opens on your Desktop; New Folder makes a new one)",
                        "dicom_location", "Choose the parent folder for bids_project", start_in=desktop,
                        placeholder="(not chosen)", disabled=use_a)
    parent = None
    if folder_name:
        if api.valid_name(folder_name):
            parent = desktop / folder_name
        else:
            st.error("Use only letters, digits, _ and - in the parent folder name (no spaces or slashes).")
    elif chosen:
        if chosen.is_dir() or chosen.parent.is_dir():
            parent = chosen
        else:
            st.error(f"Folder not found, and the folder it would go in doesn't exist either: {chosen}")
    moon = path_field("Moon (MoonReward) DICOM folder: one folder per subject", "dicom_moon",
                      "Choose the Moon DICOM folder (one folder per subject)",
                      start_in=desktop, placeholder="(not chosen)")
    flower = path_field("Flower (FlowerThreat) DICOM folder: one folder per subject", "dicom_flower",
                        "Choose the Flower DICOM folder (one folder per subject)",
                      start_in=desktop, placeholder="(not chosen)")
    license_file = license_field()

    ready = bool(name and parent and moon and flower and license_file)
    if parent and api.dicom_project_root(parent).is_dir() and any(api.dicom_project_root(parent).iterdir()):
        st.error(f"`{api.dicom_project_root(parent)}` already exists and has files in it. Choose another parent "
                 "folder name, or if it's already a BIDS dataset, use 'My data is already BIDS'.")
        ready = False
    elif parent:
        root = api.dicom_project_root(parent)
        st.info(f"Will create: `{root}`"
                + ("" if parent.is_dir() else f"  \n(`{parent.name}` is new and will be created in `{parent.parent}`)")
                + f"  \nResults will go to `{root / 'derivatives'}`. The DICOMs are not copied or moved: "
                "sourcedata/ gets links to the subjects you choose.")
        if " " in str(root):
            st.warning("The folder path contains a space; ENIGMA QC can't handle that. Renaming folders avoids it.")
    for label, folder in (("Moon", moon), ("Flower", flower)):
        if folder:
            found = api.raw_subjects(folder)
            if not folder.is_dir():
                st.error(f"{label} folder not found."); ready = False
            elif not found:
                st.error(f"No subject folders inside the {label} folder."); ready = False
            else:
                st.write(f"{label}: {len(found)} subject folders found. You choose which to convert on the next steps.")
    if st.button("Create project", type="primary", disabled=not ready, key="create_dicom"):
        ok, message = api.create_dicom_project(name, parent, moon, flower, license_file)
        _project_created(ok, message, name)
    if state.project and state.get("created_project") != state.project:
        st.caption(f"(Project '{state.project}' is still selected from before; create the new one to use it instead.)")


def new_bids_project() -> None:
    """Existing BIDS data: the project only reads it; results go to <bids>/derivatives."""
    name = project_name_field()
    bids_path = path_field("BIDS project folder: your existing bids_project (has dataset_description.json and sub-* folders)",
                           "new_bids_path", "Choose the BIDS project folder (the one with dataset_description.json)",
                           start_in=_desktop(), placeholder="(not chosen)")
    license_file = license_field()

    ready = False
    if bids_path:
        subjects, problems, notes = api.check_bids_folder(bids_path)
        for p in problems:
            st.error(p)
        for n in notes:
            st.warning(n)
        if subjects and not problems:
            st.info(f"Will use: `{bids_path}` ({len(subjects)} subjects: " + ", ".join(f"sub-{s}" for s in subjects)
                    + f")  \nResults will go to `{bids_path / 'derivatives'}`. The data itself is only read, never changed.")
            ready = True
    if st.button("Create project", type="primary", disabled=not (ready and name and license_file), key="create_bids"):
        ok, message = api.create_project(name, bids_path, license_file)
        _project_created(ok, message, name)
    if state.project and state.get("created_project") != state.project:
        st.caption(f"(Project '{state.project}' is still selected from before; create the new one to use it instead.)")


# ---- 3. BIDS Conversion -----------------------------------------------------------------------------------
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def log_box(text: str, height: int = 320) -> None:
    """Log text in a fixed-height box that scrolls up/down and wraps long lines (no sideways scrolling).
    Terminal colour codes are removed."""
    st.code(_ANSI.sub("", text).strip() or "(empty)", language=None, wrap_lines=True, height=height)


def _subject_order(subject: str) -> tuple:
    """Sort 9 before 10 (numbers as numbers), then by text."""
    return (0, int(subject), "") if str(subject).isdigit() else (1, 0, str(subject))


def _result_cell(c: dict | None) -> str:
    if c is None:
        return "–"
    minutes = f"{float(c.get('elapsed_seconds') or 0) / 60:.1f} min"
    return f"✅ {minutes}" if c.get("success") else f"❌ failed (exit {c.get('returncode')})"


def _table(rows: list[dict]) -> None:
    """Fixed-height table: grows with the rows up to ~8, then scrolls."""
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=min(38 + 35 * max(len(rows), 1), 320))


def _by_subject_or_session(key: str, sessions: list[str], subjects: list[str], cells: dict, column: str) -> None:
    """Radio 'By subject' (one row per subject, a column per session) or 'By session' (one table per
    session, side by side). cells maps (session, subject) -> text."""
    view = st.radio("Show", ["By subject", "By session"], horizontal=True, key=key, label_visibility="collapsed")
    if view == "By subject":
        _table([{"Subject": f"sub-{s}", **{name: cells.get((name, s), "–") for name in sessions}} for s in subjects])
        return
    for col, name in zip(st.columns(len(sessions)), sessions):
        with col:
            st.markdown(f"**{name}**")
            _table([{"Subject": f"sub-{s}", column: cells[(name, s)]} for s in subjects if (name, s) in cells])


def conversion_summary(report: dict, log_text: str, open_failures: bool = False) -> None:
    """Results (by subject or by session, scrollable), then one expandable Output section with tabs:
    fieldmap relabeling, each subject's dcm2bids output (pick one), and the full log."""
    conversions = report.get("conversions") or []
    sessions = sorted({c.get("session", "") for c in conversions}, key=lambda x: (x != "Moon", x))
    failed = [c for c in conversions if not c.get("success")]

    if conversions:
        counts = [f"{name}: {sum(1 for c in conversions if c.get('session') == name and c.get('success'))} converted"
                  for name in sessions]
        with st.expander(f"{'❌' if failed else '✅'} Results: " + " · ".join(counts)
                         + (f" · {len(failed)} failed" if failed else " · none failed"), expanded=True):
            by_key = {(c.get("session"), str(c.get("subject"))): _result_cell(c) for c in conversions}
            subjects = sorted({str(c.get("subject")) for c in conversions}, key=_subject_order)
            _by_subject_or_session("conversion_view", sessions, subjects, by_key, "Result")
            st.caption("✅ shows how long that session took; – means not converted.")

    fieldmap_rows, flagged, fieldmap_crashed = [], 0, False
    if report.get("conversion_success"):
        fieldmap_crashed = not report.get("fieldmap_success")
        fieldmap_rows = [] if fieldmap_crashed else api.fieldmap_summary(log_text, conversions)
        flagged = sum(r["Check"] != "✅" for r in fieldmap_rows)
    if not (conversions or log_text.strip()):
        return
    needs_look = bool(failed or flagged or fieldmap_crashed)
    title = ("⚠️ Output: some items need a look" if needs_look else "Output") + \
            ": fieldmap relabeling, dcm2bids output per subject, full log"
    with st.expander(title, expanded=open_failures or needs_look):
        tabs = st.tabs(["Fieldmaps" + (" ⚠️" if flagged or fieldmap_crashed else ""),
                        "dcm2bids output" + (" ❌" if failed else ""), "Full log"])
        with tabs[0]:
            if fieldmap_crashed:
                st.error(f"❌ Fieldmap relabeling failed: {report.get('fieldmap_error') or 'see the Full log tab'}")
            elif fieldmap_rows:
                st.write(f"{'⚠️' if flagged else '✅'} Fieldmaps relabeled (rest / reward / threat) and IntendedFor added: "
                         f"{len(fieldmap_rows)} session(s)" + (f", {flagged} need a look" if flagged else ""))
                st.caption("acq-rest fieldmaps point to the rest scan, the others to that session's reward or threat "
                           "scan. AP+PA = both phase-encoding directions.")
                cells = {(r["Session"], r["Subject"][4:]):
                         (f"✅ {r['Fieldmaps relabeled']}" if r["Check"] == "✅" else f"{r['Check']}  ({r['Fieldmaps relabeled']})")
                         for r in fieldmap_rows}
                flagged_subjects = {r["Subject"][4:] for r in fieldmap_rows if r["Check"] != "✅"}
                subjects = sorted({r["Subject"][4:] for r in fieldmap_rows},
                                  key=lambda x: (x not in flagged_subjects, _subject_order(x)))
                _by_subject_or_session("fieldmap_view", sessions, subjects, cells, "Fieldmaps relabeled")
            else:
                st.caption("Fieldmaps are relabeled after every chosen subject converts successfully.")
        with tabs[1]:
            if conversions:
                per_subject: dict[str, dict[str, dict]] = {}
                for c in conversions:
                    per_subject.setdefault(str(c.get("subject")), {})[c.get("session", "")] = c
                has_failure = {s: any(not c.get("success") for c in runs.values()) for s, runs in per_subject.items()}
                subjects = sorted(per_subject, key=lambda s: (not has_failure[s], _subject_order(s)))
                cols = st.columns([3, 2])
                subject = cols[0].selectbox("Subject (type to search)", subjects, key="conversion_output_subject",
                                            format_func=lambda s: f"{'❌' if has_failure[s] else '✅'} sub-{s}",
                                            help="Subjects with a failed conversion are listed first.")
                runs = per_subject[subject]
                session_names = sorted(runs, key=lambda x: (x != "Moon", x))
                session = cols[1].selectbox("Session", session_names, key=f"conversion_output_session_{subject}",
                                            format_func=lambda x: f"{'✅' if runs[x].get('success') else '❌'} {x}")
                c = runs[session]
                st.caption(f"DICOM folder: {c.get('subject_dir', '')}")
                log_box("\n".join(part for part in (c.get("stdout", ""), c.get("stderr", "")) if part.strip()))
            else:
                st.caption("No subject was converted in the last attempt; see the Full log tab.")
        with tabs[2]:
            log_box(log_text or "No log output.")


def subject_picker(project, converted: set[tuple[str, str]]) -> None:
    """Per session, a bordered box: count, Select all / Deselect all, and a 4-across grid of checkboxes
    (numeric order; already converted subjects marked). Changes are saved straight away."""
    st.markdown("#### 2. Subjects to convert")
    st.caption("Tick the subjects to convert for each session. Chosen subjects are linked into the BIDS folder's "
               "sourcedata/ (no copies). ✓ = already converted; unticking it later keeps its BIDS files.")
    selection = api.conversion_selection(project)
    chosen = {}
    for col, (key, (available, selected)) in zip(st.columns(len(selection)), selection.items()):
        session = api.SESSIONS[key][0]
        subjects = sorted(available, key=_subject_order)
        boxes = {s: f"conv_{project.name}_{key}_{s}" for s in subjects}
        for s, box in boxes.items():
            state.setdefault(box, s in selected)
        with col, st.container(border=True):
            count = sum(bool(state[box]) for box in boxes.values())
            st.markdown(f"**{session}** ({api.SESSIONS[key][1]}): {count} of {len(subjects)} selected")
            if not subjects:
                st.caption("No subject folders found in this session's DICOM folder.")
            buttons = st.columns(2)
            if buttons[0].button("Select all", key=f"all_{project.name}_{key}", disabled=not subjects, width="stretch"):
                for box in boxes.values():
                    state[box] = True
                st.rerun()
            if buttons[1].button("Deselect all", key=f"none_{project.name}_{key}", disabled=not subjects, width="stretch"):
                for box in boxes.values():
                    state[box] = False
                st.rerun()
            with st.container(height=220 if len(subjects) > 16 else "content", border=False):
                grid = st.columns(4)
                for i, (s, box) in enumerate(boxes.items()):
                    done = (session, s) in converted
                    grid[i % 4].checkbox(f"{s} ✓" if done else s, key=box,
                                         help="Already converted" if done else None)
            chosen[key] = [s for s, box in boxes.items() if state[box]]
            missing = [s for s in selected if s not in available]
            if missing:
                st.warning("Chosen before but no longer in the DICOM folder: " + ", ".join(missing))
    if not any(chosen.values()):
        st.warning("Choose at least one subject to convert.")
    elif any(sorted(chosen[key], key=_subject_order) != sorted([s for s in selection[key][1] if s in selection[key][0]],
                                                               key=_subject_order) for key in chosen):
        ok, message = api.set_conversion_subjects(project, chosen)
        if not ok:
            st.error(message)


def step_bids_conversion() -> None:
    project = api.load_project(state.project)
    status = api.conversion_status(project)

    if not status["enabled"]:
        st.success("This project uses an existing BIDS dataset. Conversion is skipped.")
        nav(True)
        return

    st.write("Convert the chosen Moon/Flower DICOM folders into this project's BIDS dataset and relabel fieldmaps.")
    conversion = project.config.get("bids_conversion") or {}

    mapping, _ = api.resolve_mapping_config(project)  # problems are shown in the checks below
    st.markdown("#### 1. Sequence mapping")
    st.caption("The mapping tells dcm2bids which DICOM series is T1w, rest, reward, threat or a fieldmap. "
               "Most projects use the shared one; choose a project mapping only if this study's scan names differ.")
    st.write("Shared default:" if not (conversion.get("mapping_config") or "") else "Project mapping:")
    st.code(str(mapping), language=None)
    mapping_cols = st.columns([1, 1, 2])
    if mapping_cols[0].button("Use shared mapping"):
        state.flash = api.use_shared_mapping(project)
        st.rerun()
    if mapping_cols[1].button("Choose project mapping"):
        chosen = api.choose_file_dialog("Choose a dcm2bids mapping JSON")
        if chosen:
            ok, message = api.set_project_mapping(project, Path(chosen))
            if ok:
                state.flash = message
                st.rerun()
            st.error(message)

    converted = {(c.get("session"), str(c.get("subject"))) for c in status["report"].get("conversions") or []
                 if c.get("success")}
    subject_picker(project, converted)
    status = api.conversion_status(project)

    st.markdown("#### 3. Convert")
    requirements = api.conversion_requirements(project)
    for check in requirements:
        icon = "✅" if check.ok else "❌"
        st.write(f"{icon} **{check.name}**" + (f" — `{check.detail}`" if check.detail else "") )
        if not check.ok:
            st.caption(check.fix)

    requirements_ok = all(check.ok for check in requirements)

    log_text = status["log"].read_text(errors="replace") if status["log"].is_file() else ""
    if status["done"]:
        st.success("DICOM conversion completed successfully. Processing can continue.")
        conversion_summary(status["report"], log_text)
    elif status["running"]:
        st.info("⏳ Conversion is running. This can take several minutes per subject; "
                "click Refresh to see how it's going.")
        if st.button("Refresh", key="conversion_refresh"):
            st.rerun()
        st.markdown("**Log so far** (newest at the bottom)")
        log_box(log_text or "No log output yet.")
    else:
        if log_text.strip() or status["report"]:
            st.error("The last conversion attempt did not finish. Its results and log are below; "
                     "fix the problem they name, then start the conversion again.")
            conversion_summary(status["report"], log_text, open_failures=True)
        else:
            st.warning("Conversion has not run yet.")
        if status["pending"] and status["report"].get("conversions"):
            st.info(f"{len(status['pending'])} chosen subject(s) not converted yet: "
                    + ", ".join(f"{session} {s}" for session, s in status["pending"]))
        if st.button("Start DICOM conversion", type="primary", disabled=not (requirements_ok and status["pending"])):
            ok, message = api.start_conversion(project.name)
            if ok:
                state.flash = "Conversion started. " + message
                st.rerun()
            st.error(message)

    nav(status["done"] and status["report"].get("success", False),
        "Complete conversion successfully before Processing")


# ---- 4. Processing -----------------------------------------------------------------------------------
def hours_text(h: float | None) -> str:
    if h is None:
        return "—"
    return f"{int(h)} h {int(round((h - int(h)) * 60)):02d} min" if h >= 1 else f"{int(round(h * 60))} min"


@st.fragment(run_every="5s")
def progress_panel(project: api.Project) -> None:
    pr = api.progress(project)
    done = sum(s.fmriprep == "done" for s in pr.subjects)
    total = len(pr.subjects)
    st.progress(done / total if total else 0.0, text=f"fMRIPrep finished for {done} of {total} subjects")
    if pr.running:
        running = [s.subject for s in pr.subjects if s.fmriprep == "running"]
        st.info(f"Running now: {', '.join('sub-' + s for s in running) or pr.summary.get('running', ['starting…'])[0]}  ·  "
                f"{sum(s.fmriprep == 'waiting' for s in pr.subjects)} waiting  ·  "
                f"estimated time left: **{hours_text(pr.hours_left)}** ({pr.estimate_basis})")
        st.caption(f"Pipeline step: {pr.summary.get('progress', 'starting')}. Up to {pr.parallel} subject(s) at once. "
                   "This page updates every 30 seconds.")
    elif pr.record:
        if pr.summary.get("done"):
            st.success("The last run finished.")
        elif pr.summary.get("failed"):
            st.error(f"The last run stopped with an error in: {', '.join(pr.summary['failed'])}. "
                     f"Details: {pr.record.get('log', '')}  ·  Fix the cause, then start again (finished steps are kept).")
        else:
            st.warning("The last run stopped before finishing. Start again to continue (finished steps are kept).")
    rows = [{"subject": f"sub-{s.subject}", "fMRIPrep": s.fmriprep, "ENIGMA QC": s.enigma,
             "took": hours_text(s.hours) if s.hours else ""} for s in pr.subjects]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    return pr


def step_processing() -> None:
    project = api.load_project(state.project)
    conversion = api.conversion_status(project)
    if conversion["enabled"] and not (conversion["done"] and conversion["report"].get("success", False)):
        st.error("DICOM conversion has not completed successfully. Return to BIDS Conversion first.")
        nav(False, "Complete BIDS Conversion before Processing")
        return

    subjects, _, _ = api.check_bids_folder(project.bids_dir)
    st.markdown(f"#### Project: {project.name}")
    st.caption(f"Data: {project.bids_dir}  ·  {len(subjects)} subjects  ·  results: {project.output_root}")
    st.write("Runs fMRIPrep (with FreeSurfer), then the ENIGMA QC pictures and the brain-measure tables, "
             "for every subject, one after another. It keeps going if you close this window; "
             "keep the computer plugged in and awake.")
    pr = progress_panel(project)
    running = api.run_alive(api.run_record(project.name))
    if running:
        st.markdown("<div style='height: 0.75rem'></div>", unsafe_allow_html=True)
        stop_col, _ = st.columns([1, 4])
        if stop_col.button("Stop the run", type="primary"):
            st.warning("Stopping the run…")
            st.info(api.stop_run(project.name)); st.rerun()
    else:
        action_cols = st.columns([1, 1, 1])
        redo = api.finished_but_planned(project)
        if redo:
            st.warning("These subjects already finished fMRIPrep, but a run would redo them (about 4–5 h each), "
                       "because the pipeline keeps its records differently than the version that made them: "
                       + ", ".join(f"sub-{s}" for s in redo) + ". If you did not change fMRIPrep settings since, keep them:")
            if action_cols[0].button("Keep the finished results (recommended)"):
                st.info(api.keep_results(project.name)); st.rerun()
        if action_cols[1].button(f"Start processing '{project.name}' ({len(subjects)} subjects)", type="primary"):
            ok, message = api.start_run(project.name)
            if ok:
                st.success("Run started. The subject table will refresh automatically and show which subjects are currently running.")
            else:
                st.error(message)
            st.rerun()
    st.caption("Finished subjects can be reviewed in the next step while the others are still running.")
    nav(True)


# ---- 5. Review -------------------------------------------------------------------------------------------
def step_review() -> None:
    project = api.load_project(state.project)
    decisions = qc_decisions.read(project.qc_decisions)
    finished = [s.subject for s in api.progress(project).subjects if s.fmriprep == "done"]
    if not finished:
        st.info("No subject has finished processing yet. Come back when the Processing step shows one as done.")
        nav(True); return
    reviewed = [s for s in finished if s in decisions]
    st.write(f"Look at each subject's fMRIPrep report and ENIGMA QC pictures, then include or exclude it. "
             f"Reviewed {len(reviewed)} of {len(finished)} finished subjects. Decisions are saved in "
             f"`{project.qc_decisions}` and can be changed any time.")
    state.setdefault("reviewer", "")
    state.reviewer = st.text_input("Your name or initials (saved with each decision)", value=state.reviewer)
    label = lambda s: f"sub-{s}  —  " + (decisions[s]["decision"].upper() if s in decisions else "not reviewed")
    first_open = next((s for s in finished if s not in decisions), finished[0])
    subject = st.selectbox("Subject", finished, index=finished.index(first_open), format_func=label)

    left, right = st.columns([2, 1])
    with left:
        report = project.output_dir / f"sub-{subject}.html"
        c = st.columns(2)
        if c[0].button("Open fMRIPrep report in the browser"):
            api.open_in_browser(report)
        show_here = c[1].toggle("Show the report here (slower)", value=False)
        if show_here:
            components.html(reports.fmriprep_report_html(project.output_dir, subject) or "Report not found.", height=900, scrolling=True)
        images = reports.enigma_images(project.enigma_dir, subject)
        if not images:
            st.warning("No ENIGMA QC pictures for this subject yet (they're made right after its fMRIPrep).")
        for i, (group, files) in enumerate(images.items()):
            with st.expander(f"ENIGMA QC — {group} ({len(files)})", expanded=i < 2):
                cols = st.columns(4)
                for j, f in enumerate(files):
                    cols[j % 4].image(str(f), caption=f.stem, width="stretch")
    with right:
        st.markdown("#### Decision")
        current = decisions.get(subject, {})
        choice = st.radio("Include this subject in the analyses?", ["include", "exclude"],
                          index=0 if current.get("decision", "include") == "include" else 1,
                          format_func={"include": "Yes, include", "exclude": "No, exclude"}.get, key=f"dec_{subject}")
        note = st.text_area("Note (e.g. what looked wrong)", value=current.get("note", ""), key=f"note_{subject}")
        if st.button("Save decision", type="primary"):
            qc_decisions.save(project.qc_decisions, subject, choice, state.reviewer, note)
            st.success(f"Saved: sub-{subject} — {choice}"); st.rerun()
        if current:
            st.caption(f"Saved: {current['decision']} by {current['reviewer'] or '—'} on {current['date']}")
    nav(True)


# ---- 6. Clinical data --------------------------------------------------------------------------------
def step_clinical() -> None:
    project = api.load_project(state.project)
    st.write("Your clinical workbook: one **Clinical Data** tab (one row per subject) and one **Clinical Assessments** tab.")
    with st.expander("Where's the template, and what must it contain?", expanded=not state.get("workbook_ok")):
        st.write(f"Template: `{TEMPLATE}` — or download a copy:")
        st.download_button("Download the template (clinical_workbook.xlsx)", TEMPLATE.read_bytes(), "clinical_workbook.xlsx")
        st.markdown("- **Clinical Data**: `subject_id` (BIDS number, with or without `sub-`), `age`, `sex`, `race`, "
                    "`ethnicity`, `years_of_education`, then one column per assessment score (e.g. `HAMA`, `HAMD`) "
                    "and any other variables (e.g. `learner`).\n"
                    "- **Clinical Assessments**: `assessment` (named exactly like its column), `min_score`, `max_score`, "
                    "`domain` (e.g. depression, anxiety). Severity = (score − min) / (max − min).")
    configured = str((project.config.get("clinical") or {}).get("workbook") or "")
    cols = st.columns([4, 1])
    if cols[1].button("Choose file…", key="pick_wb"):
        state.workbook_path = api.choose_file_dialog("Choose your clinical workbook (.xlsx)")
    path_text = cols[0].text_input("Workbook file (.xlsx)", value=state.get("workbook_path", configured), key="workbook_path")
    upload = st.file_uploader("…or upload it", type=["xlsx"])
    source = upload if upload is not None else (Path(path_text.strip().strip("'\"")).expanduser() if path_text.strip() else None)
    if source is None or (isinstance(source, Path) and not source.is_file()):
        if source is not None:
            st.error("File not found.")
        nav(False, "Load the workbook first"); return
    book = pd.read_excel(source, sheet_name=None, dtype=object)
    bids_subjects, _, _ = api.check_bids_folder(project.bids_dir)
    check = wb.check_workbook(book, bids_subjects)
    for p in check.problems:
        st.error(p)
    for w in check.warnings:
        st.warning(w)
    state.workbook_ok = not check.problems
    if not check.problems:
        st.success(f"Workbook format is correct: {len(check.clinical)} subjects"
                   + (f", {len(check.assessments)} assessments." if check.assessments is not None else "."))
        state.workbook_book, state.workbook_name = book, getattr(source, "name", str(source))
    nav(state.workbook_ok, "Fix the workbook problems first")


# ---- 7. Analysis ------------------------------------------------------------------------------------------
def step_analysis() -> None:
    project = api.load_project(state.project)
    if "workbook_book" not in state:
        st.info("Load the clinical workbook in step 6 first."); nav(True); return
    bids_subjects, _, _ = api.check_bids_folder(project.bids_dir)
    check = wb.check_workbook(state.workbook_book, bids_subjects)
    brain = pd.read_csv(project.brain_stats) if project.brain_stats.is_file() else None
    if brain is None:
        st.warning("No brain measures yet (they're made at the end of processing): clinical variables only.")
    include_unreviewed = st.checkbox("Include subjects that haven't been reviewed yet", value=False)
    merged = wb.merge(check, brain, qc_decisions.read(project.qc_decisions), include_unreviewed)
    report = wb.report_lines(merged.report)
    with st.expander(f"Who's in the analysis — {merged.report['final_n']} subjects", expanded=True):
        for line in report:
            (st.warning if line.startswith("Check:") else st.write)(line)
    if merged.data.empty:
        st.error("No subjects left (see above)."); nav(True); return
    analysis_view.render(merged, report, project.results_dir, state.workbook_name)
    nav(True)


if not state.project and state.step > 2:
    go(2)
[step_setup, step_project, step_bids_conversion, step_processing, step_review, step_clinical, step_analysis][state.step - 1]()
