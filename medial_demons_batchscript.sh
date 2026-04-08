#!/bin/bash
#SBATCH --job-name=medial_demons
#SBATCH --partition=standard
#SBATCH --ntasks=1
#SBATCH --time=5-00:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --output=/scratch/abossa/Cortical_Metric_Project/logs/medial_demons_%j.log

# Load modules
module load matlab
module load freesurfer/7.4.1

# Set FreeSurfer environment
export FREESURFER_HOME=/software/freesurfer/7.4.1
source $FREESURFER_HOME/SetUpFreeSurfer.sh

# Define paths
FS_DIR=/scratch/abossa/Cortical_Metric_Project/Freesurfer_Output
OUT_DIR=/scratch/abossa/Cortical_Metric_Project/MedialDemons_Output
PERL_SCRIPT=/scratch/abossa/ENIGMA_shape/MedialDemonsShared/bin/Medial_Demons_shared.pl
MEDIAL_PKG=/scratch/abossa/ENIGMA_shape/MedialDemonsShared
FS_BIN=/software/freesurfer/7.4.1/bin
LABELS="10 11 12 13 17 18 26 49 50 51 52 53 54 58"

export SUBJECTS_DIR=$FS_DIR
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
