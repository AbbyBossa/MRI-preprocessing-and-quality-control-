#!/bin/bash
# ============================================================
# run_autoqa_batch_shape.sh
# Sequential two-phase AutoQA batch script
# Edit the USER CONFIGURATION section before submitting
# ============================================================

# --- SLURM SETTINGS ---
#SBATCH --job-name=shape_autoqa
#SBATCH --output=<path/to/your/logs/directory>/slurm_%j.out
#SBATCH --error=<path/to/your/logs/directory>/slurm_%j.err
#SBATCH --time=4-00:00:00
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --partition=standard
# Example: #SBATCH --output=/scratch/yourname/MyProject/AutoQA_Outputs/logs/slurm_%j.out

# =============================================================================
# USER CONFIGURATION — Edit all variables in this section
# =============================================================================

# --- PATHS ---
DEMONS_DIR="<path/to/your/MedialDemons/output/directory>"     # Output from Medial Demons step
FS_DIR="<path/to/your/FreeSurfer/output/directory>"           # Directory containing subject FreeSurfer folders
CONFORMED_DIR="<path/to/your/conformed/output/directory>"     # Where conformed subject folders will be saved
AUTOQA_OUT="<path/to/your/AutoQA/output/directory>"           # Root output directory for AutoQA results
AUTOQA_SH="<path/to/AutoQA.sh>"                               # Full path to the AutoQA shell script
GROUP_CSV="<path/to/your/group/file.csv>"                     # Group CSV file for AutoQA

# Example paths:
# DEMONS_DIR="/scratch/yourname/MyProject/MedialDemons_Output"
# FS_DIR="/scratch/yourname/MyProject/Freesurfer_Output"
# CONFORMED_DIR="/scratch/yourname/MyProject/Freesurfer_Conformed"
# AUTOQA_OUT="/scratch/yourname/MyProject/AutoQA_Outputs"
# AUTOQA_SH="/scratch/yourname/ENIGMA_shape/AutoQA_prep/AutoQA.sh"
# GROUP_CSV="/scratch/yourname/MyProject/Shape_Volume_GroupFile.csv"

# --- SUBJECT COUNT (used in final summary only) ---
TOTAL_SUBJECTS=100                                             # Update to match your cohort size

# =============================================================================
# RUN — No edits needed below this line
# =============================================================================

# --- DERIVED PATHS ---
LOG_DIR="${AUTOQA_OUT}/logs"
mkdir -p "$AUTOQA_OUT" "$LOG_DIR"

MASTER_LOG="${LOG_DIR}/autoqa_batch_${SLURM_JOB_ID}.log"
FAIL_LOG="${LOG_DIR}/failed_subjects_${SLURM_JOB_ID}.log"

echo "=============================================" | tee -a "$MASTER_LOG"
echo " Shape Volume AutoQA Batch — $(date)"         | tee -a "$MASTER_LOG"
echo " SLURM Job ID : $SLURM_JOB_ID"               | tee -a "$MASTER_LOG"
echo "=============================================" | tee -a "$MASTER_LOG"

# --- LOAD FREESURFER ---
module load freesurfer

# =============================================================================
# PHASE 1: Conform all subjects sequentially
# - mri_convert --conform
# - verify 256x256x256
# - create Freesurfer_Conformed/sub-XX/mri/orig.mgz
# Runtime estimate: ~1 min per subject
# Only need to run this section if voxels are not 1x1x1
# mri_convert command not needed if voxels are 1x1x1 (can run AutoQA script solo)
# =============================================================================
echo "" | tee -a "$MASTER_LOG"
echo "─── PHASE 1: Conforming all subjects — $(date) ───" | tee -a "$MASTER_LOG"

CONFORM_SUCCESS=0
CONFORM_FAIL=0

for SUBJ_PATH in "$DEMONS_DIR"/sub-*; do
    [ -d "$SUBJ_PATH" ] || continue
    SUBJ=$(basename "$SUBJ_PATH")
    SUBJ_LOG="${LOG_DIR}/${SUBJ}.log"

    ORIG_MGZ="${FS_DIR}/${SUBJ}/mri/orig.mgz"
    CONFORMED_MGZ="${FS_DIR}/${SUBJ}/mri/orig_conformed.mgz"
    CONFORMED_SUBJ_DIR="${CONFORMED_DIR}/${SUBJ}/mri"
    CONFORMED_DEST="${CONFORMED_SUBJ_DIR}/orig.mgz"

    echo "[$(date +%H:%M:%S)] Conforming $SUBJ..." | tee -a "$MASTER_LOG"

    if [ ! -f "$ORIG_MGZ" ]; then
        echo "  [ERROR] orig.mgz not found" | tee -a "$MASTER_LOG" "$SUBJ_LOG"
        echo "$SUBJ — missing orig.mgz" >> "$FAIL_LOG"
        (( CONFORM_FAIL++ ))
        continue
    fi

    mri_convert "$ORIG_MGZ" "$CONFORMED_MGZ" --conform >> "$SUBJ_LOG" 2>&1
    if [ $? -ne 0 ]; then
        echo "  [ERROR] mri_convert failed" | tee -a "$MASTER_LOG" "$SUBJ_LOG"
        echo "$SUBJ — mri_convert failed" >> "$FAIL_LOG"
        (( CONFORM_FAIL++ ))
        continue
    fi

    DIMS=$(mri_info "$CONFORMED_MGZ" 2>/dev/null | grep "dimensions:" | awk '{print $2, $3, $4, $5, $6, $7}')
    if ! echo "$DIMS" | grep -q "256 x 256 x 256"; then
        echo "  [ERROR] Wrong dimensions: $DIMS" | tee -a "$MASTER_LOG" "$SUBJ_LOG"
        echo "$SUBJ — wrong dimensions: $DIMS" >> "$FAIL_LOG"
        (( CONFORM_FAIL++ ))
        continue
    fi

    mkdir -p "$CONFORMED_SUBJ_DIR"
    cp "$CONFORMED_MGZ" "$CONFORMED_DEST" >> "$SUBJ_LOG" 2>&1
    if [ $? -ne 0 ]; then
        echo "  [ERROR] cp failed" | tee -a "$MASTER_LOG" "$SUBJ_LOG"
        echo "$SUBJ — cp failed" >> "$FAIL_LOG"
        (( CONFORM_FAIL++ ))
        continue
    fi

    echo "  [DONE] $SUBJ conformed successfully" | tee -a "$MASTER_LOG"
    (( CONFORM_SUCCESS++ ))

done

echo "" | tee -a "$MASTER_LOG"
echo "─── PHASE 1 complete — $(date) ───"           | tee -a "$MASTER_LOG"
echo "  ✓ Conformed : $CONFORM_SUCCESS"             | tee -a "$MASTER_LOG"
echo "  ✗ Failed    : $CONFORM_FAIL"                | tee -a "$MASTER_LOG"

# =============================================================================
# PHASE 2: Run AutoQA across all subjects
# Runtime estimate: ~2-3 min per subject
# =============================================================================
echo "" | tee -a "$MASTER_LOG"
echo "─── PHASE 2: Running AutoQA — $(date) ───"    | tee -a "$MASTER_LOG"

bash "$AUTOQA_SH" \
    -s "${DEMONS_DIR}/SUBJID/resliced_mesh_ROI.m" \
    -f "$CONFORMED_DIR" \
    -g "$GROUP_CSV" \
    -o "$AUTOQA_OUT" \
    -n All \
    -r 1 \
    -m >> "${LOG_DIR}/autoqa_${SLURM_JOB_ID}.log" 2>&1

if [ $? -ne 0 ]; then
    echo "  [ERROR] AutoQA failed — check ${LOG_DIR}/autoqa_${SLURM_JOB_ID}.log" | tee -a "$MASTER_LOG"
else
    echo "  [DONE] AutoQA completed — $(date)" | tee -a "$MASTER_LOG"
fi

# =============================================================================
# PHASE 3: Organize quickcheck PNGs into ROI subfolders
# Before: quickcheck/sub-03_surface_10.png
# After:  quickcheck/ROI_10/sub-03_surface_10.png
# =============================================================================
echo "" | tee -a "$MASTER_LOG"
echo "─── PHASE 3: Organizing PNGs into ROI folders — $(date) ───" | tee -a "$MASTER_LOG"

QUICKCHECK_DIR="${AUTOQA_OUT}/quickcheck"
PNG_COUNT=0

if [ -d "$QUICKCHECK_DIR" ]; then
    cd "$QUICKCHECK_DIR"
    for f in sub-*_surface_*.png; do
        [ -f "$f" ] || continue
        ROI=$(echo "$f" | sed 's/.*_surface_\([0-9]*\)\.png/\1/')
        mkdir -p "ROI_${ROI}"
        mv "$f" "ROI_${ROI}/"
        (( PNG_COUNT++ ))
    done
    echo "  [DONE] Moved $PNG_COUNT PNG files into ROI folders" | tee -a "$MASTER_LOG"
else
    echo "  [WARN] Quickcheck directory not found — skipping" | tee -a "$MASTER_LOG"
fi

# --- FINAL SUMMARY ---
echo "" | tee -a "$MASTER_LOG"
echo "=============================================" | tee -a "$MASTER_LOG"
echo " ALL DONE — $(date)"                          | tee -a "$MASTER_LOG"
echo "  Phase 1 conformed : $CONFORM_SUCCESS / ${TOTAL_SUBJECTS}" | tee -a "$MASTER_LOG"
echo "  Phase 1 failed    : $CONFORM_FAIL"          | tee -a "$MASTER_LOG"
echo "  Phase 3 PNGs moved: $PNG_COUNT"             | tee -a "$MASTER_LOG"
if [ -f "$FAIL_LOG" ]; then
echo "  Failed subjects   : $FAIL_LOG"              | tee -a "$MASTER_LOG"
fi
echo "  AutoQA log        : ${LOG_DIR}/autoqa_${SLURM_JOB_ID}.log" | tee -a "$MASTER_LOG"
echo "  Quickcheck dir    : $QUICKCHECK_DIR"        | tee -a "$MASTER_LOG"
echo "=============================================" | tee -a "$MASTER_LOG"
