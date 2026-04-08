#!/bin/bash
# ============================================================
# Medial Demons SLURM Batch Job
# Edit the USER CONFIGURATION section before submitting
# ============================================================

# --- SLURM SETTINGS ---
#SBATCH --job-name=medial_demons
#SBATCH --partition=standard
#SBATCH --ntasks=1
#SBATCH --time=5-00:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=<path/to/your/logs/directory>/medial_demons_%j.log
# Example: #SBATCH --output=/scratch/yourname/MyProject/logs/medial_demons_%j.log

# ============================================================
# USER CONFIGURATION — Edit all variables in this section
# ============================================================

# --- MODULE VERSIONS ---
FREESURFER_VERSION="7.4.1"                        # Match your cluster's available version

# --- PATHS ---
FREESURFER_HOME="/software/freesurfer/${FREESURFER_VERSION}"   # FreeSurfer install location on your cluster
FS_DIR="<path/to/your/FreeSurfer/output/directory>"           # Directory containing subject folders
OUT_DIR="<path/to/your/MedialDemons/output/directory>"        # Where Medial Demons output will be saved
PERL_SCRIPT="<path/to/Medial_Demons_shared.pl>"               # Full path to the Medial Demons Perl script
MEDIAL_PKG="<path/to/MedialDemonsShared/directory>"           # Root directory of the MedialDemonsShared package
FS_BIN="${FREESURFER_HOME}/bin"                                # FreeSurfer bin — usually auto-set from FREESURFER_HOME

# Example paths:
# FS_DIR="/scratch/yourname/MyProject/Freesurfer_Output"
# OUT_DIR="/scratch/yourname/MyProject/MedialDemons_Output"
# PERL_SCRIPT="/scratch/yourname/ENIGMA_shape/MedialDemonsShared/bin/Medial_Demons_shared.pl"
# MEDIAL_PKG="/scratch/yourname/ENIGMA_shape/MedialDemonsShared"

# --- SUBCORTICAL LABELS ---
# Default: standard ENIGMA subcortical ROIs
# Edit this list if you want to run only a subset of structures
LABELS="10 11 12 13 17 18 26 49 50 51 52 53 54 58"
# FreeSurfer label reference:
# 10=L-Thalamus  11=L-Caudate    12=L-Putamen    13=L-Pallidum
# 17=L-Hippo     18=L-Amygdala   26=L-AccumbensArea
# 49=R-Thalamus  50=R-Caudate    51=R-Putamen    52=R-Pallidum
# 53=R-Hippo     54=R-Amygdala   58=R-AccumbensArea

# ============================================================
# RUN — No edits needed below this line
# ============================================================

# Load required modules
module load matlab
module load freesurfer/${FREESURFER_VERSION}

# Set up FreeSurfer environment
export FREESURFER_HOME=${FREESURFER_HOME}
source ${FREESURFER_HOME}/SetUpFreeSurfer.sh
export SUBJECTS_DIR=${FS_DIR}

# Create output directory if it doesn't exist
mkdir -p ${OUT_DIR}

echo "Starting Medial Demons batch job"
echo "Start time: $(date)"

# Loop through each subject
for SUBJECT_DIR in ${FS_DIR}/*/; do
    SUBJECT=$(basename ${SUBJECT_DIR})
    ASEG=${FS_DIR}/${SUBJECT}/mri/aseg.mgz

    if [ ! -f ${ASEG} ]; then
        echo "WARNING: No aseg.mgz found for ${SUBJECT}, skipping"
        continue
    fi

    echo "--------------------------------------"
    echo "Running subject: ${SUBJECT}"
    echo "Time: $(date)"

    mkdir -p ${OUT_DIR}/${SUBJECT}

    perl ${PERL_SCRIPT} \
        ${ASEG} \
        ${LABELS} \
        ${OUT_DIR}/${SUBJECT} \
        ${MEDIAL_PKG} \
        ${FS_BIN}

    if [ $? -ne 0 ]; then
        echo "ERROR: ${SUBJECT} failed"
    else
        echo "SUCCESS: ${SUBJECT} completed"
    fi

done

echo "All subjects completed"
echo "End time: $(date)"
