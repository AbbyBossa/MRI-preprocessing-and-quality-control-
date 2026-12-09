import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
import logging
import threading
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(threadName)s - %(message)s')

# Source Data Directory
# Note which local directory in your computer corresponds to the Moon and Flower directories.
# Add the Moon and Flower directories to the base_dirs dictionary below.
base_dirs = {
    "Moon": "/Users/caponte2/Desktop/BIDS_CHECK/bids_project/sourcedata/MoonReward",
    "Flower": "/Users/caponte2/Desktop/BIDS_CHECK/bids_project/sourcedata/FlowerThreat"
}

# Config File Directory
# Note which local directory in your computer corresponds to the config.json file.
config_file = "/Users/caponte2/Desktop/BIDS_CHECK/bids_project/code/config.json"

summary = {}

def alphaNum_folder_name(name):
    match = re.match(r"^[A-Za-z0-9]+", name)
    return match.group(0) if match else ""

def merge_folders(source_dir, target_dir):
    """Merge contents of source_dir into target_dir using rsync"""
    import subprocess
    rsync_command = f'rsync -av "{source_dir}/" "{target_dir}/"'
    logging.info(f"Merging folders with command: {rsync_command}")
    result = subprocess.run(rsync_command, shell=True, capture_output=True, text=True)
    if result.returncode == 0:
        logging.info(f"Successfully merged {source_dir} into {target_dir}")
        return True
    else:
        logging.error(f"Failed to merge folders: {result.stderr}")
        return False

def rename_subject_folders(base_dir):
    """Process subject folders directly in the base directory (MoonReward/FlowerThreat)"""
    logging.info(f"Processing subject folders in: {base_dir}")
    
    for entry in os.listdir(base_dir):
        current_path = os.path.join(base_dir, entry)
        if os.path.isdir(current_path):
            new_name = alphaNum_folder_name(entry)
            if new_name and new_name != entry:
                new_path = os.path.join(base_dir, new_name)
                if not os.path.exists(new_path):
                    logging.info(f"Renaming folder: '{entry}' -> '{new_name}'")
                    os.rename(current_path, new_path)
                else:
                    logging.info(f"Target folder '{new_name}' already exists.")
                    logging.info(f"Merging contents of '{entry}' into existing '{new_name}'")
                    
                    # Merge the contents of the current folder into the existing target folder
                    if merge_folders(current_path, new_path):
                        # Remove the source folder after successful merge
                        import shutil
                        shutil.rmtree(current_path)
                        logging.info(f"Successfully merged and removed '{entry}' folder")
                    else:
                        logging.error(f"Failed to merge '{entry}' into '{new_name}'. Keeping original folder.")
            else:
                logging.info(f"No change needed for folder: '{entry}'")

def run_dcm2bids(subject_dir, session, base_dir):
    subject_path = os.path.join(base_dir, subject_dir)
    if os.path.isdir(subject_path):
        start_time = datetime.now()
        thread_name = threading.current_thread().name
        logging.info(f"Starting dcm2bids for {subject_dir}, session {session}")
        command = [
            "dcm2bids",
            "-d", subject_path,
            "-p", subject_dir,
            "-s", session.lower(),
            "-c", config_file,
            "--auto_extract_entities",
            #"--skip_dcm2niix", # Uncomment this line if necessary.
            #"--force_dcm2bids" #skip this line
        ]
        subprocess.run(command)
        finish_time = datetime.now()
        logging.info(f"Finished dcm2bids for {subject_dir}, session {session}")
        summary[(subject_dir, session)] = (thread_name, start_time, finish_time)


import json
from pathlib import Path
from datetime import datetime

# --- Begin: time-based fmap relabeling logic ---
def get_jsons(folder):
    return sorted(Path(folder).glob("*.json"))

def parse_time(timestr):
    """Handles dcm2niix AcquisitionTime strings like HH:MM:SS.ssssss or HH:MM:S.ssssss."""
    if not timestr:
        return None
    try:
        return datetime.strptime(timestr, "%H:%M:%S.%f")
    except ValueError:
        # Some sidecars can write single-digit seconds, e.g. 13:08:1.800000
        parts = timestr.split(":")
        if len(parts) == 3:
            seconds = parts[2]
            if "." in seconds:
                sec, frac = seconds.split(".", 1)
                fixed = f"{parts[0]}:{parts[1]}:{int(sec):02d}.{frac}"
                return datetime.strptime(fixed, "%H:%M:%S.%f")
        raise

def matching_nifti(json_path):
    """Return the .nii.gz or .nii file belonging to a JSON sidecar."""
    gz = json_path.with_suffix("").with_suffix(".nii.gz")
    nii = json_path.with_suffix(".nii")
    if gz.exists():
        return gz
    if nii.exists():
        return nii
    return gz

def intendedfor_path(func_json):
    """BIDS IntendedFor path relative to the subject folder, e.g. ses-moon/func/file.nii.gz."""
    nifti = matching_nifti(func_json)
    ses_dir = func_json.parents[1]
    sub_dir = func_json.parents[2]
    return str(nifti.relative_to(sub_dir))

def extract_info(json_path):
    with open(json_path) as f:
        data = json.load(f)

    return {
        "path": json_path,
        "data": data,
        "AcquisitionTime": parse_time(data.get("AcquisitionTime")),
        "SeriesDescription": data.get("SeriesDescription"),
        "ProtocolName": data.get("ProtocolName"),
        "PhaseEncodingDirection": data.get("PhaseEncodingDirection"),
        "TaskName": data.get("TaskName"),
    }

def dir_from_phase(phase_encoding_direction):
    if phase_encoding_direction == "j-":
        return "AP"
    if phase_encoding_direction == "j":
        return "PA"
    return None

def relabel_fmap_base(old_base, acq_label, dir_label):
    """Build a clean fmap base name without run labels."""
    new_base = re.sub(r"_run-\d+", "", old_base)

    if re.search(r"_acq-[^_]+", new_base):
        new_base = re.sub(r"_acq-[^_]+", f"_acq-{acq_label}", new_base)
    else:
        new_base = new_base.replace("_epi", f"_acq-{acq_label}_epi")

    if dir_label:
        if re.search(r"_dir-[^_]+", new_base):
            new_base = re.sub(r"_dir-[^_]+", f"_dir-{dir_label}", new_base)
        else:
            new_base = new_base.replace("_epi", f"_dir-{dir_label}_epi")

    return new_base

def rename_file_pair(old_base_path, new_base_path):
    """Rename JSON/NIfTI pairs sharing the same base name."""
    for ext in [".json", ".nii.gz", ".nii"]:
        old_file = old_base_path.parent / f"{old_base_path.name}{ext}"
        new_file = new_base_path.parent / f"{new_base_path.name}{ext}"

        if not old_file.exists():
            continue

        if old_file == new_file:
            continue

        if new_file.exists():
            logging.warning(f"Target exists, skipping rename: {new_file}")
            continue

        logging.info(f"Renaming {old_file} -> {new_file}")
        old_file.rename(new_file)

def update_fmap_json(json_path, intended_for):
    if not json_path.exists():
        logging.warning(f"Cannot update missing JSON: {json_path}")
        return

    with open(json_path) as f:
        data = json.load(f)

    # Fieldmaps should not carry functional TaskName labels.
    data.pop("TaskName", None)

    data["IntendedFor"] = intended_for

    with open(json_path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")

def rename_fmaps(bids_root):
    """
    Classify fmap pairs by acquisition time.

    Logic:
    - The two fmaps closest before task-rest become acq-rest and IntendedFor task-rest.
    - The remaining fmaps in that session become acq-reward or acq-threat based on the non-rest task.
    - No folder/series numbers are used.
    """
    bids_root = Path(bids_root)

    for sub in sorted(bids_root.glob("sub-*")):
        for ses in sorted(sub.glob("ses-*")):
            func_dir = ses / "func"
            fmap_dir = ses / "fmap"

            if not func_dir.exists() or not fmap_dir.exists():
                continue

            func_jsons = [extract_info(j) for j in get_jsons(func_dir)]
            fmap_jsons = [extract_info(j) for j in get_jsons(fmap_dir)]

            func_jsons = [f for f in func_jsons if f["AcquisitionTime"] is not None]
            fmap_jsons = [f for f in fmap_jsons if f["AcquisitionTime"] is not None]

            if not func_jsons or not fmap_jsons:
                continue

            rest_funcs = [
                f for f in func_jsons
                if f["TaskName"] and f["TaskName"].lower() == "rest"
            ]

            task_funcs = [
                f for f in func_jsons
                if f["TaskName"] and f["TaskName"].lower() in ["reward", "threat"]
            ]

            if not rest_funcs:
                logging.warning(f"No rest func found in {ses}")
                continue

            if not task_funcs:
                logging.warning(f"No reward/threat func found in {ses}")
                continue

            # Expected: one rest and one task per session.
            rest_func = sorted(rest_funcs, key=lambda x: x["AcquisitionTime"])[0]
            task_func = sorted(task_funcs, key=lambda x: x["AcquisitionTime"])[0]
            task_label = task_func["TaskName"].lower()

            rest_time = rest_func["AcquisitionTime"]

            preceding_fmaps = sorted(
                [f for f in fmap_jsons if f["AcquisitionTime"] < rest_time],
                key=lambda x: x["AcquisitionTime"]
            )

            rest_fmap_paths = {f["path"] for f in preceding_fmaps[-2:]}

            logging.info(f"{ses}: rest func = {rest_func['path'].name} at {rest_time.time()}")
            logging.info(f"{ses}: task func = {task_func['path'].name} ({task_label}) at {task_func['AcquisitionTime'].time()}")

            for fmap in sorted(fmap_jsons, key=lambda x: x["AcquisitionTime"]):
                old_json = fmap["path"]
                old_base = old_json.with_suffix("")
                dir_label = dir_from_phase(fmap["PhaseEncodingDirection"])

                if old_json in rest_fmap_paths:
                    acq_label = "rest"
                    intended_for = [intendedfor_path(rest_func["path"])]
                else:
                    acq_label = task_label
                    intended_for = [intendedfor_path(task_func["path"])]

                new_base_name = relabel_fmap_base(old_base.name, acq_label, dir_label)
                new_base = old_base.parent / new_base_name

                logging.info(
                    f"{ses}: {old_json.name} -> acq-{acq_label}"
                    f" dir-{dir_label or 'unknown'} IntendedFor={intended_for}"
                )

                rename_file_pair(old_base, new_base)
                update_fmap_json(new_base.with_suffix(".json"), intended_for)

# --- End: time-based fmap relabeling logic ---

num_processors = 4

if __name__ == "__main__":
    # First, rename subject folders in each base directory
    for session, base_dir in base_dirs.items():
        logging.info(f"Renaming subject folders in {session} directory: {base_dir}")
        rename_subject_folders(base_dir)

    # Create tasks AFTER renaming is complete
    tasks = []
    for session, base_dir in base_dirs.items():
        for subject_dir in os.listdir(base_dir):
            if os.path.isdir(os.path.join(base_dir, subject_dir)):
                tasks.append((subject_dir, session, base_dir))
                logging.info(f"Added task for subject: {subject_dir} in session: {session}")
    
    logging.info(f"Total tasks created: {len(tasks)}")
    
    with ThreadPoolExecutor(max_workers=num_processors) as executor:
        executor.map(lambda args: run_dcm2bids(*args), tasks)

    logging.info("Summary of dcm2bids processes:")
    for (subject, session), (thread_name, start_time, finish_time) in summary.items():
        logging.info(f"Subject: {subject}, Session: {session}, Processor: {thread_name}, Start Time: {start_time}, Finish Time: {finish_time}")

    logging.info("All dcm2bids processes have completed.")

    # --- Call rename_fmaps after all dcm2bids are done ---
    bids_root = "/Users/caponte2/Desktop/BIDS_MoonFlower_CarliAponte/bids_project"
    logging.info("Starting fmap renaming after dcm2bids...")
    rename_fmaps(bids_root)
    logging.info("fmap renaming completed.")

