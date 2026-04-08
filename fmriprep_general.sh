#!/bin/bash
# ============================================================
# fMRIPrep Docker Runner
# Edit the variables below to match your system before running
# ============================================================

# --- PATHS ---
LICENSE_FILE="/path/to/your/license.txt"         # FreeSurfer license file
BIDS_DIR="/path/to/your/bids_project"            # Root BIDS directory
OUTPUT_DIR="/path/to/your/output_directory"      # fMRIPrep derivatives output

# --- PARTICIPANT ---
PARTICIPANT_LABEL="sub-001"                       # e.g. input subjectId sub-464

# --- RESOURCES ---
N_CPUS=8                                          # Number of CPUs to allocate
MEM_MB=16000                                      # Memory in MB (e.g. 16000 = 16GB)

# --- fMRIPrep / DOCKER SETTINGS ---
FMRIPREP_VERSION="25.1.1"                        # fMRIPrep image version
DOCKER_VERSION="27.5.1"                          # Docker engine version
OUTPUT_SPACES="fsaverage"                         # Output spaces (space-separated if multiple)

# --- OPTIONS (uncomment or remove as needed) ---
IGNORE_FLAGS="--ignore slicetiming"              # Remove line if not needed
ANAT_ONLY="--anat-only"                          # Remove line for full fMRIPrep run

# ============================================================
# Run fMRIPrep — no edits needed below this line
# ============================================================

docker run --rm --platform linux/amd64 \
  -e DOCKER_VERSION_8395080871="${DOCKER_VERSION}" \
  -e KMP_AFFINITY=disabled \
  -it \
  -v "${LICENSE_FILE}":/opt/freesurfer/license.txt:ro \
  -v "${BIDS_DIR}":/data:ro \
  -v "${OUTPUT_DIR}":/out \
  nipreps/fmriprep:"${FMRIPREP_VERSION}" \
  /data /out participant \
  --participant-label "${PARTICIPANT_LABEL}" \
  ${IGNORE_FLAGS} \
  --n_cpus "${N_CPUS}" \
  --mem "${MEM_MB}" \
  ${ANAT_ONLY} \
  --output-spaces "${OUTPUT_SPACES}"
