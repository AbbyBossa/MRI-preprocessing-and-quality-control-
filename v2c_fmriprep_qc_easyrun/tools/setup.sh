#!/usr/bin/env bash
# ============================================================================
# tools/setup.sh — set up everything the pipeline needs, in one command.
#
# Usage (LOCAL, in Terminal, from the pipeline folder):
#     bash tools/setup.sh              # asks before each install or download
#     bash tools/setup.sh --yes        # answer "yes" to every question
#     bash tools/setup.sh --dry-run    # only show what would be done; changes nothing
#     bash tools/setup.sh --gui        # GUI-driven setup; skips project-specific settings
#
# What it does (each step is skipped if already done, so it's safe to run again):
#   1. conda      — installs Miniforge (free conda, no admin password) if no conda is found
#   2. Snakemake  — creates the "snakemake" environment from workflow/envs/snakemake.yaml
#   3. DICOM → BIDS — creates the dcm2bids/dcm2niix Conda environment
#   4. Docker     — starts Docker Desktop, or downloads and opens its installer (Mac)
#   5. fMRIPrep   — downloads the fMRIPrep container version set in the project config
#   6. MATLAB     — checks it is installed (needed for ENIGMA QC; install it yourself)
#   7. Settings   — asks for your BIDS folder and FreeSurfer license and fills in
#                   projects/<name>/config.yaml (tools/fill_config.py)
#   8. Check      — runs tools/check_requirements.py and says what, if anything, is left
#
# Inputs:  your answers; workflow/envs/snakemake.yaml; projects/<name>/config.yaml
# Outputs: installed software (Miniforge in ~/miniforge3, the conda environment, the
#          fMRIPrep image) and a filled-in projects/<name>/config.yaml (backup: config.yaml.bak).
#          Nothing is installed without asking unless you use --yes.
# ============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

ASSUME_YES=0
DRY_RUN=0
GUI_MODE=0
for arg in "$@"; do
    case "$arg" in
        --yes|-y) ASSUME_YES=1 ;;
        --dry-run) DRY_RUN=1 ;;
        --gui|-g) ASSUME_YES=1; GUI_MODE=1 ;;
        -h|--help) sed -n '2,25p' "$0"; exit 0 ;;
        *) echo "Unknown option: $arg (use --yes, --dry-run or --help)"; exit 2 ;;
    esac
done

ENV_NAME="snakemake"
ENV_FILE="workflow/envs/snakemake.yaml"
SNAKEMAKE_VERSION="9.20.0"
MINIFORGE_DIR="$HOME/miniforge3"
TODO=()      # things the user still has to do, printed at the end

say()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
ok()   { printf '   ✓ %s\n' "$*"; }
info() { printf '   • %s\n' "$*"; }
warn() { printf '   ⚠ %s\n' "$*"; }
todo() { printf '   ✗ %s\n' "$*"; TODO+=("$*"); }

# Ask a yes/no question; default yes. With --dry-run nothing is done, so answer "no".
confirm() {
    if [[ $DRY_RUN -eq 1 ]]; then
        info "(dry run) would ask: $1 — skipping"
        return 1
    fi
    [[ $ASSUME_YES -eq 1 ]] && return 0
    local reply
    read -r -p "   $1 [Y/n] " reply
    [[ -z "$reply" || "$reply" =~ ^[Yy] ]]
}

OS="$(uname -s)"      # Darwin (Mac) or Linux
ARCH="$(uname -m)"    # arm64 (Apple Silicon), x86_64 (Intel/AMD)

# --- 1. conda ------------------------------------------------------------------
say "1/8  conda (installs and manages Python software)"
CONDA=""
for candidate in "$(command -v conda 2>/dev/null || true)" \
                 "$MINIFORGE_DIR/bin/conda" "$HOME/miniconda3/bin/conda" "$HOME/anaconda3/bin/conda" \
                 /opt/anaconda3/bin/conda /opt/miniconda3/bin/conda /opt/homebrew/Caskroom/miniforge/base/bin/conda; do
    if [[ -n "$candidate" && -x "$candidate" ]]; then CONDA="$candidate"; break; fi
done
# `conda` on the PATH can be a shell function; use the real program.
if [[ -z "$CONDA" && -n "${CONDA_EXE:-}" && -x "${CONDA_EXE}" ]]; then CONDA="$CONDA_EXE"; fi

if [[ -n "$CONDA" ]]; then
    ok "conda found: $CONDA"
else
    info "No conda found. Miniforge is a free conda that installs in your home folder (no admin password)."
    case "$OS-$ARCH" in
        Darwin-arm64) installer="Miniforge3-MacOSX-arm64.sh" ;;
        Darwin-x86_64) installer="Miniforge3-MacOSX-x86_64.sh" ;;
        Linux-x86_64) installer="Miniforge3-Linux-x86_64.sh" ;;
        Linux-aarch64) installer="Miniforge3-Linux-aarch64.sh" ;;
        *) installer="" ;;
    esac
    if [[ -z "$installer" ]]; then
        todo "Install conda by hand for $OS $ARCH: https://conda-forge.org/download/"
    elif confirm "Download and install Miniforge into $MINIFORGE_DIR?"; then
        tmp="$(mktemp -d)"
        if curl -fsSL -o "$tmp/$installer" "https://github.com/conda-forge/miniforge/releases/latest/download/$installer" \
           && bash "$tmp/$installer" -b -p "$MINIFORGE_DIR"; then
            CONDA="$MINIFORGE_DIR/bin/conda"
            ok "Miniforge installed in $MINIFORGE_DIR"
        else
            warn "Miniforge download or install failed (check the internet connection)."
        fi
        rm -rf "$tmp"
    fi
    if [[ "$CONDA" == "$MINIFORGE_DIR/bin/conda" ]]; then
        # Lets `conda activate` work in new Terminal windows (edits your shell's startup file).
        user_shell="$(basename "${SHELL:-/bin/bash}")"
        if confirm "Set up 'conda activate' for new Terminal windows (runs 'conda init $user_shell')?"; then
            "$CONDA" init "$user_shell" >/dev/null
            ok "Done. Open a NEW Terminal window after setup for 'conda activate' to work."
        fi
    elif [[ -z "$CONDA" ]]; then
        todo "Install conda (Miniforge): https://conda-forge.org/download/ — then run this setup again."
    fi
fi

# --- 2. Snakemake environment ---------------------------------------------------
say "2/8  Snakemake environment \"$ENV_NAME\""
ENV_PY=""
if [[ -n "$CONDA" ]]; then
    ENV_PREFIX="$("$CONDA" env list | awk -v n="$ENV_NAME" '$1 == n {print $NF}')"
    if [[ -n "$ENV_PREFIX" && -x "$ENV_PREFIX/bin/snakemake" ]]; then
        found_version="$("$ENV_PREFIX/bin/snakemake" --version 2>/dev/null || echo unknown)"
        if [[ "$found_version" == "$SNAKEMAKE_VERSION" ]]; then
            ok "Environment exists with Snakemake $found_version ($ENV_PREFIX)"
        else
            warn "Environment exists with Snakemake $found_version; the pipeline was tested with $SNAKEMAKE_VERSION."
            if confirm "Update it to the tested versions (conda env update)?"; then
                "$CONDA" env update -n "$ENV_NAME" -f "$ENV_FILE"
                ok "Updated."
            fi
        fi
        ENV_PY="$ENV_PREFIX/bin/python"
    elif confirm "Create the \"$ENV_NAME\" environment (Snakemake $SNAKEMAKE_VERSION; a few minutes)?"; then
        "$CONDA" env create -n "$ENV_NAME" -f "$ENV_FILE"
        ENV_PREFIX="$("$CONDA" env list | awk -v n="$ENV_NAME" '$1 == n {print $NF}')"
        ENV_PY="$ENV_PREFIX/bin/python"
        ok "Created ($ENV_PREFIX)"
    else
        todo "Create the environment: conda env create -f $ENV_FILE"
    fi
else
    todo "Snakemake environment: needs conda first (step 1)."
fi

# Read a setting from the project config (the only project, if there is exactly one;
# otherwise the template's default).
config_value() {
    local file="resources/templates/config.yaml" found
    found=(projects/*/config.yaml)
    [[ ${#found[@]} -eq 1 && -f "${found[0]}" ]] && file="${found[0]}"
    [[ -n "$ENV_PY" ]] || { echo ""; return; }
    "$ENV_PY" -c "import yaml,sys; c=yaml.safe_load(open('$file')) or {}
for k in sys.argv[1].split('.'): c = (c or {}).get(k, '') if isinstance(c, dict) else ''
print(c if c is not None else '')" "$1"
}

# --- 3. DICOM to BIDS -------------------------------------------------------------
say "3/8  DICOM to BIDS (dcm2bids and dcm2niix)"
BIDS_ENV_NAME="dcm2bids"
BIDS_ENV_FILE="$REPO/../bids_pipeline/environment.yaml"
BIDS_ENV_PREFIX=""
if [[ -n "$CONDA" ]]; then
    BIDS_ENV_PREFIX="$("$CONDA" env list | awk -v n="$BIDS_ENV_NAME" '$1 == n {print $NF}')"
    if [[ -n "$BIDS_ENV_PREFIX" && -x "$BIDS_ENV_PREFIX/bin/dcm2bids" && -x "$BIDS_ENV_PREFIX/bin/dcm2niix" ]]; then
        ok "dcm2bids and dcm2niix found ($BIDS_ENV_PREFIX)"
    elif [[ ! -f "$BIDS_ENV_FILE" ]]; then
        todo "DICOM conversion environment file missing: $BIDS_ENV_FILE"
    elif [[ $DRY_RUN -eq 1 ]]; then
        info "(dry run) would create or update the \"$BIDS_ENV_NAME\" environment from $BIDS_ENV_FILE"
    elif confirm "Create or update the \"$BIDS_ENV_NAME\" environment (dcm2bids and dcm2niix; a few minutes)?"; then
        if [[ -n "$BIDS_ENV_PREFIX" ]]; then
            "$CONDA" env update -n "$BIDS_ENV_NAME" -f "$BIDS_ENV_FILE"
            ok "Updated ($BIDS_ENV_PREFIX)"
        else
            "$CONDA" env create -n "$BIDS_ENV_NAME" -f "$BIDS_ENV_FILE"
            BIDS_ENV_PREFIX="$("$CONDA" env list | awk -v n="$BIDS_ENV_NAME" '$1 == n {print $NF}')"
            ok "Created ($BIDS_ENV_PREFIX)"
        fi
    else
        todo "Create it: conda env create -n dcm2bids -f $BIDS_ENV_FILE"
    fi
else
    todo "DICOM conversion: needs conda first (step 1)."
fi

# --- 4. Docker --------------------------------------------------------------------
say "4/8  Docker Desktop (runs fMRIPrep)"
DOCKER_OK=0
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    ok "Docker is running"
    DOCKER_OK=1
elif [[ "$OS" == "Darwin" && -d /Applications/Docker.app ]]; then
    info "Docker Desktop is installed but not running."
    if confirm "Start Docker Desktop now?"; then
        open -a Docker
        printf '   waiting for Docker to start'
        for _ in $(seq 1 60); do
            if docker info >/dev/null 2>&1; then DOCKER_OK=1; break; fi
            printf '.'; sleep 3
        done
        echo
        if [[ $DOCKER_OK -eq 1 ]]; then ok "Docker is running"; else
            todo "Docker Desktop didn't finish starting. Open it, accept any prompts, then run this setup again."
        fi
    else
        todo "Start Docker Desktop (open it from Applications), then run this setup again."
    fi
elif [[ "$OS" == "Darwin" ]]; then
    info "Docker Desktop is not installed. Its installer needs your admin password and a license"
    info "acceptance, so you finish it by hand (Docker Desktop is free for education and small"
    info "organizations; large institutions may need a subscription — check with IT)."
    if [[ "$ARCH" == "arm64" ]]; then dmg_arch="arm64"; else dmg_arch="amd64"; fi
    if confirm "Download the Docker Desktop installer for this Mac and open it?"; then
        if curl -fL -o "$HOME/Downloads/Docker.dmg" "https://desktop.docker.com/mac/main/$dmg_arch/Docker.dmg"; then
            open "$HOME/Downloads/Docker.dmg"
            todo "Drag Docker into Applications, open it and accept its prompts, then run this setup again."
        else
            todo "Docker download failed. Install it from https://www.docker.com/products/docker-desktop/ — then run this setup again."
        fi
    else
        todo "Install Docker Desktop: https://www.docker.com/products/docker-desktop/ — then run this setup again."
    fi
else
    todo "Install Docker Engine for Linux (https://docs.docker.com/engine/install/) and start it, then run this setup again."
fi

if [[ $DOCKER_OK -eq 1 ]]; then
    # fMRIPrep plans its memory use from fmriprep.mem_mb; Docker must allow at least that much.
    need_mb="$(config_value fmriprep.mem_mb)"
    if [[ -z "$need_mb" || "$need_mb" == "auto" || ! "$need_mb" =~ ^[0-9]+$ ]]; then
        need_mb="16000"
    fi
    have_mb=$(( $(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0) / 1024 / 1024 ))
    if [[ $have_mb -gt 0 && $have_mb -lt $need_mb ]]; then
        warn "Docker may use only $have_mb MB of memory; the pipeline asks for $need_mb MB per subject."
        todo "Raise Docker's memory: Docker Desktop > Settings > Resources > Memory ≥ $(( (need_mb + 1023) / 1024 )) GB."
    else
        ok "Docker memory limit: $have_mb MB"
    fi
    if [[ "$OS" == "Darwin" && "$ARCH" == "arm64" ]]; then
        info "Apple Silicon Mac: fMRIPrep runs under emulation. For speed, turn on Docker Desktop >"
        info "Settings > General > 'Use Rosetta for x86_64/amd64 emulation on Apple Silicon'."
    fi
fi

# --- 5. fMRIPrep container ---------------------------------------------------------
say "5/8  fMRIPrep container"
FMRIPREP_VERSION="$(config_value fmriprep.version)"; FMRIPREP_VERSION="${FMRIPREP_VERSION:-25.1.1}"
IMAGE="nipreps/fmriprep:$FMRIPREP_VERSION"
if [[ $DOCKER_OK -ne 1 ]]; then
    todo "Download fMRIPrep once Docker is running (run this setup again)."
elif docker image inspect "$IMAGE" >/dev/null 2>&1; then
    ok "$IMAGE is downloaded"
elif confirm "Download $IMAGE now (about 7 GB; can take a while)?"; then
    if docker pull --platform linux/amd64 "$IMAGE"; then
        ok "$IMAGE downloaded"
    else
        warn "Download failed; it will be retried automatically the first time the pipeline runs."
    fi
else
    info "Skipped: it will download automatically the first time the pipeline runs."
fi

# --- 6. MATLAB ----------------------------------------------------------------------
say "6/8  MATLAB (needed for ENIGMA QC)"
MATLAB="$(command -v matlab 2>/dev/null || true)"
if [[ -z "$MATLAB" ]]; then
    # Newest /Applications/MATLAB_R*.app, same order the pipeline uses.
    MATLAB="$(ls -d /Applications/MATLAB_R*.app/bin/matlab 2>/dev/null | sort | tail -1 || true)"
fi
if [[ -n "$MATLAB" ]]; then
    ok "MATLAB found: $MATLAB (toolboxes are checked in step 7)"
else
    todo "Install MATLAB R2022b or newer with the Image Processing Toolbox (institutional license). The ENIGMA QC scripts themselves are included."
fi

# --- 7. Settings ------------------------------------------------------------------------
say "7/8  Settings (projects/<name>/config.yaml)"
if [[ $GUI_MODE -eq 1 ]]; then
    info "GUI mode: skips project-specific settings."
    if [[ -n "$ENV_PY" ]]; then
        ok "Project settings can be configured later in projects/*/config.yaml"
    else
        todo "Fill in the project settings: needs the Snakemake environment first (step 2)."
    fi
elif [[ -z "$ENV_PY" ]]; then
    todo "Fill in the project settings: needs the Snakemake environment first (step 2)."
elif [[ $DRY_RUN -eq 1 ]]; then
    info "(dry run) would run: python tools/fill_config.py"
else
    "$ENV_PY" tools/fill_config.py
fi

# --- 8. Final check ------------------------------------------------------------------------
say "8/8  Checking everything"
if [[ -n "$ENV_PY" ]]; then
    check_opts=""; [[ $DRY_RUN -eq 1 ]] && check_opts="--quick"
    PATH="$(dirname "$ENV_PY"):$PATH" "$ENV_PY" tools/check_requirements.py $check_opts || true
else
    info "Skipped (needs the Snakemake environment)."
fi

# --- Summary ------------------------------------------------------------------------------
echo
if [[ ${#TODO[@]} -eq 0 ]]; then
    # No "# comments" after commands: pasted into zsh they become extra words (seen in testing).
    printf '\033[1mSetup complete.\033[0m Next, in Terminal (no "conda activate" needed):\n'
    echo "   Go to the pipeline folder:"
    echo "      cd \"$REPO\""
    echo "   See what would run (runs nothing):"
    echo "      ./pipeline dryrun"
    echo "   Start the run (in the background; check on it with ./pipeline status):"
    echo "      ./pipeline run"
else
    printf '\033[1mStill to do:\033[0m\n'
    for item in "${TODO[@]}"; do echo "   - $item"; done
    echo "Then run this setup again: bash tools/setup.sh"
fi
