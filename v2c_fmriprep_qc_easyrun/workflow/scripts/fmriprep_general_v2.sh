#!/usr/bin/env bash
# ============================================================================
# fmriprep_general_v2.sh — run fMRIPrep for ONE participant in a container.
#
# Called by the `fmriprep` rule in workflow/rules/preproc.smk. It can also be
# run by hand for debugging (see --print-only).
#
# This is a parameterized version of fmriprep_general.sh (kept unchanged next
# to this file for reference), which hard-coded paths, the participant, and
# resources, and could only run interactively.
#
# Inputs (all required unless marked optional):
#   --engine         docker | apptainer
#   --version        fMRIPrep version tag, e.g. 25.1.1 (used for the Docker image)
#   --image          path to a .sif file (required for apptainer, ignored for docker)
#   --platform       Docker platform, e.g. linux/amd64 (optional, docker only)
#   --license        FreeSurfer license.txt
#   --bids           BIDS dataset root (mounted READ-ONLY)
#   --out            fMRIPrep output (derivatives) folder
#   --work           this participant's work folder (kept so failed runs can resume)
#   --participant    subject label, with or without "sub-" (e.g. 13 or sub-13)
#   --nprocs         CPUs fMRIPrep may use
#   --mem-mb         memory fMRIPrep may use, in MB
#   --output-spaces  value for fMRIPrep --output-spaces
#   --print-only     optional: print the container command and exit without running
#   -- ...           everything after "--" is passed to fMRIPrep unchanged
#
# Outputs (written by fMRIPrep):
#   <out>/sub-<label>.html   visual quality-control report (the pipeline's "done" marker)
#   <out>/sub-<label>/       preprocessed images, transforms, confounds
#   <work>/                  intermediate files (large; remove with the clean_work target)
#
# Restarting after an interruption (docker engine): the container is named after the
# subject and work folder. If that container is still running (e.g. left behind when
# Terminal or VS Code crashed), this script stops with a message instead of starting a
# second fMRIPrep on the same files. If it is not running, FreeSurfer's leftover
# IsRunning lock files for this subject are stale and are removed, so rerunning the
# pipeline command is enough — fMRIPrep would otherwise refuse for 24 hours.
# ============================================================================
set -euo pipefail

die() {
    echo "ERROR (fmriprep_general_v2.sh): $*" >&2
    exit 2
}

ENGINE="" VERSION="" IMAGE="" PLATFORM="" LICENSE="" BIDS="" OUT="" WORK=""
PARTICIPANT="" NPROCS="" MEM_MB="" OUTPUT_SPACES="" PRINT_ONLY=0
EXTRA_ARGS=()

while [[ $# -gt 0 ]]; do
    case "$1" in
        --engine)        ENGINE="$2"; shift 2 ;;
        --version)       VERSION="$2"; shift 2 ;;
        --image)         IMAGE="$2"; shift 2 ;;
        --platform)      PLATFORM="$2"; shift 2 ;;
        --license)       LICENSE="$2"; shift 2 ;;
        --bids)          BIDS="$2"; shift 2 ;;
        --out)           OUT="$2"; shift 2 ;;
        --work)          WORK="$2"; shift 2 ;;
        --participant)   PARTICIPANT="${2#sub-}"; shift 2 ;;
        --nprocs)        NPROCS="$2"; shift 2 ;;
        --mem-mb)        MEM_MB="$2"; shift 2 ;;
        --output-spaces) OUTPUT_SPACES="$2"; shift 2 ;;
        --print-only)    PRINT_ONLY=1; shift ;;
        --)              shift; EXTRA_ARGS=("$@"); break ;;
        *)               die "unknown option '$1'. Options for fMRIPrep itself go after '--'." ;;
    esac
done

# --- Check required inputs --------------------------------------------------
for pair in "engine:$ENGINE" "version:$VERSION" "license:$LICENSE" "bids:$BIDS" \
            "out:$OUT" "work:$WORK" "participant:$PARTICIPANT" "nprocs:$NPROCS" \
            "mem-mb:$MEM_MB" "output-spaces:$OUTPUT_SPACES"; do
    [[ -n "${pair#*:}" ]] || die "missing required option --${pair%%:*}."
done

[[ -s "$LICENSE" ]] || die "FreeSurfer license not found or empty: '$LICENSE'.
  Get a free license at https://surfer.nmr.mgh.harvard.edu/registration.html
  and set 'freesurfer_license' in your project's config (projects/<name>/config.yaml)."
[[ -d "$BIDS" ]] || die "BIDS folder not found: '$BIDS'. Check 'bids_dir' in your project's config (projects/<name>/config.yaml)."
[[ -d "$BIDS/sub-$PARTICIPANT" ]] || die "participant folder not found: '$BIDS/sub-$PARTICIPANT'."

# Docker/Apptainer need the mount points to exist. Skipped for --print-only so
# a preview never creates folders.
if [[ "$PRINT_ONLY" -eq 0 ]]; then
    mkdir -p "$OUT" "$WORK"
fi

# --- Safe restart after an interruption (docker only) -----------------------
prepare_restart() {
    local name="$1"
    docker info >/dev/null 2>&1 || die "Docker Desktop is not running. Open it, wait until it says it is running, then rerun."

    if [[ -n "$(docker ps -q --filter "name=^${name}\$")" ]]; then
        die "fMRIPrep for sub-$PARTICIPANT is still running from an earlier run (container '$name').
  Wait for it to finish, or stop it with:  docker stop $name
  then rerun the pipeline command."
    fi
    # A stopped container with this name (possible after Docker itself crashed) would
    # block the new one. It holds no results — they are in the mounted folders.
    local stale
    stale="$(docker ps -aq --filter "name=^${name}\$")"
    if [[ -n "$stale" ]]; then
        echo "[fmriprep_general_v2.sh] Removing stopped container left from an earlier run: $name"
        docker rm "$stale" >/dev/null
    fi

    # No fMRIPrep is running for this subject, so FreeSurfer lock files are leftovers.
    local fs_scripts="$OUT/sourcedata/freesurfer/sub-$PARTICIPANT/scripts" lock
    for lock in "$fs_scripts"/IsRunning*; do
        [[ -e "$lock" ]] || continue
        echo "[fmriprep_general_v2.sh] Removing FreeSurfer lock left by an interrupted run: $lock"
        rm -f -- "$lock"
    done
}

# --- fMRIPrep arguments (identical for both engines) ------------------------
# OUTPUT_SPACES is split on spaces on purpose: it may list several spaces.
read -r -a SPACES <<< "$OUTPUT_SPACES"
FMRIPREP_ARGS=(
    /data /out participant
    --participant-label "$PARTICIPANT"
    --work-dir /work
    --nprocs "$NPROCS"
    --mem-mb "$MEM_MB"
    --output-spaces "${SPACES[@]}"
)
if [[ ${#EXTRA_ARGS[@]} -gt 0 ]]; then
    FMRIPREP_ARGS+=("${EXTRA_ARGS[@]}")
fi

# --- Build the container command --------------------------------------------
case "$ENGINE" in
    docker)
        command -v docker >/dev/null || die "'docker' command not found. Install Docker Desktop and make sure it is running."
        # One name per subject and work folder, so a container left over from an
        # interrupted run can be recognised (cksum gives a short, stable number).
        CONTAINER="fmriprep_sub-${PARTICIPANT}_$(printf '%s' "$WORK" | cksum | cut -d' ' -f1)"
        if [[ "$PRINT_ONLY" -eq 0 ]]; then
            prepare_restart "$CONTAINER"
        fi
        # The label names the pipeline folder that started the container (Snakemake runs jobs
        # from there), so `./pipeline stop` / `status` find only this folder's containers.
        CMD=(docker run --rm --name "$CONTAINER" --label "pipeline.workdir=$(pwd -P)")
        if [[ -n "$PLATFORM" ]]; then
            CMD+=(--platform "$PLATFORM")
        fi
        # On Linux, run as the calling user so outputs aren't owned by root.
        # Docker Desktop on macOS already maps ownership to the host user.
        if [[ "$(uname -s)" == "Linux" ]]; then
            CMD+=(--user "$(id -u):$(id -g)")
        fi
        # No -it: Snakemake and SLURM jobs have no interactive terminal.
        CMD+=(
            -e KMP_AFFINITY=disabled
            -v "$LICENSE":/opt/freesurfer/license.txt:ro
            -v "$BIDS":/data:ro
            -v "$OUT":/out
            -v "$WORK":/work
            "nipreps/fmriprep:$VERSION"
        )
        ;;
    apptainer)
        # UNTESTED: written for BlueHive; verify on the cluster before relying on it.
        command -v apptainer >/dev/null || die "'apptainer' command not found. On the cluster, load it first (e.g. 'module load apptainer')."
        [[ -f "$IMAGE" ]] || die "Apptainer image not found: '$IMAGE'. Set 'fmriprep.apptainer_image' in your project's config (projects/<name>/config.yaml)."
        CMD=(
            apptainer run --cleanenv
            -B "$LICENSE":/opt/freesurfer/license.txt:ro
            -B "$BIDS":/data:ro
            -B "$OUT":/out
            -B "$WORK":/work
            "$IMAGE"
        )
        ;;
    *)
        die "unknown --engine '$ENGINE'. Use 'docker' or 'apptainer'."
        ;;
esac

CMD+=("${FMRIPREP_ARGS[@]}")

echo "[fmriprep_general_v2.sh] Command:"
printf '  %q' "${CMD[@]}"
echo

if [[ "$PRINT_ONLY" -eq 1 ]]; then
    exit 0
fi

exec "${CMD[@]}"
