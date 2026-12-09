#!/usr/bin/env bash
# ============================================================================
# tools/pipeline_env.sh — find conda, Snakemake, Docker and MATLAB without relying
# on your shell's startup files (~/.zshrc, ~/.bash_profile).
#
# Why: Claude Code, Slurm jobs, cron and some terminals (VS Code, "bash-3.2$" windows)
# start shells that never read those files, so `conda init`'s setup never runs:
# "conda: command not found", "snakemake: command not found",
# "CondaError: Run 'conda init' before 'conda activate'". This file finds the tools by
# their full paths instead. It never edits your startup files.
#
# Usage (LOCAL or HPC, from anywhere):
#     source tools/pipeline_env.sh          # sets CONDA_BASE, SNAKEMAKE, ENV_PY, DOCKER, MATLAB
#     bash tools/pipeline_env.sh --doctor   # checklist; exit code 1 if something is missing
#
# Found paths are saved in .pipeline_env in the pipeline folder (this computer only; not
# in git). If something is found in the wrong place, edit that file, or delete it to
# search again. Works with macOS's bash 3.2.
# ============================================================================

# This file's folder, whether it was started by bash or sourced from zsh (the Mac default).
if [ -n "${BASH_SOURCE[0]:-}" ]; then _PIPE_SELF="${BASH_SOURCE[0]}"; else _PIPE_SELF="${(%):-%x}"; fi
_PIPE_DIR="$(cd "$(dirname "$_PIPE_SELF")/.." && pwd)"
_CACHE="$_PIPE_DIR/.pipeline_env"
PIPELINE_CONDA_ENV="${PIPELINE_CONDA_ENV:-snakemake}"   # the environment tools/setup.sh creates

_find_conda_base() {
    local c
    # 1) conda already set up in this shell (normal Terminal windows)
    if [ -n "${CONDA_EXE:-}" ] && [ -x "$CONDA_EXE" ]; then dirname "$(dirname "$CONDA_EXE")"; return 0; fi
    if command -v conda >/dev/null 2>&1; then conda info --base 2>/dev/null && return 0; fi
    # 2) common install locations (Apple Silicon + Intel Macs, Linux, clusters)
    for c in "$HOME/miniforge3" "$HOME/mambaforge" "$HOME/miniconda3" "$HOME/anaconda3" \
             "$HOME/opt/miniconda3" "$HOME/opt/anaconda3" \
             /opt/homebrew/Caskroom/miniforge/base /usr/local/Caskroom/miniforge/base \
             /opt/miniconda3 /opt/anaconda3 /opt/conda; do
        [ -x "$c/bin/conda" ] && { echo "$c"; return 0; }
    done
    return 1
}

# The environment can live inside the conda folder, or in ~/.conda/envs when the conda
# folder isn't writable for this account (seen on a lab computer with /opt/miniconda3).
_find_env_dir() {
    local d
    for d in "$CONDA_BASE/envs/$PIPELINE_CONDA_ENV" "$HOME/.conda/envs/$PIPELINE_CONDA_ENV"; do
        [ -x "$d/bin/snakemake" ] && { echo "$d"; return 0; }
    done
    # last resort: ask conda where it keeps environments
    [ -x "$CONDA_BASE/bin/conda" ] && "$CONDA_BASE/bin/conda" env list 2>/dev/null \
        | awk -v n="$PIPELINE_CONDA_ENV" '$1 == n {print $NF; found=1} END {exit !found}'
}

_find_first() { local p; for p in "$@"; do [ -x "$p" ] && { echo "$p"; return 0; }; done; return 1; }

pipeline_env_detect() {
    CONDA_BASE="$(_find_conda_base)" || CONDA_BASE=""
    ENV_DIR="$(_find_env_dir)" || ENV_DIR=""
    SNAKEMAKE="${ENV_DIR:+$ENV_DIR/bin/snakemake}"
    ENV_PY="${ENV_DIR:+$ENV_DIR/bin/python}"
    # Docker Desktop's "user" install puts docker in ~/.docker/bin, which only new windows see.
    DOCKER="$(command -v docker 2>/dev/null || _find_first "$HOME/.docker/bin/docker" /usr/local/bin/docker \
              /opt/homebrew/bin/docker /Applications/Docker.app/Contents/Resources/bin/docker)" || DOCKER=""
    # Newest /Applications/MATLAB_R20xx.app wins (same order as the pipeline's own search).
    MATLAB="$(command -v matlab 2>/dev/null || ls -d /Applications/MATLAB_R*.app/bin/matlab 2>/dev/null | sort | tail -1)" || MATLAB=""
    cat > "$_CACHE" <<EOF
# Written by tools/pipeline_env.sh on $(date). Paths on THIS computer; not in git.
# Edit a line if something was found in the wrong place, or delete this file to search again.
CONDA_BASE="$CONDA_BASE"
PIPELINE_CONDA_ENV="$PIPELINE_CONDA_ENV"
ENV_DIR="$ENV_DIR"
SNAKEMAKE="$SNAKEMAKE"
ENV_PY="$ENV_PY"
DOCKER="$DOCKER"
MATLAB="$MATLAB"
EOF
}

pipeline_env_load() {
    [ -f "$_CACHE" ] && . "$_CACHE"
    # Search again if nothing is saved yet or a saved tool has gone (e.g. conda reinstalled).
    if [ -z "${SNAKEMAKE:-}" ] || [ ! -x "$SNAKEMAKE" ]; then pipeline_env_detect; fi
    # Activate the environment the proper way (conda.sh works in non-interactive shells too).
    # Only putting its bin/ folder first on PATH by hand would make Snakemake's per-rule conda
    # environments run the wrong Python (seen in v3, see docs/dev/troubleshooting-log.md).
    if [ -n "$ENV_DIR" ] && [ -f "$CONDA_BASE/etc/profile.d/conda.sh" ]; then
        . "$CONDA_BASE/etc/profile.d/conda.sh"
        conda activate "$ENV_DIR"
    elif [ -n "$ENV_DIR" ]; then
        export PATH="$ENV_DIR/bin:$PATH"
    fi
    [ -n "$DOCKER" ] && export PATH="$(dirname "$DOCKER"):$PATH"
    export CONDA_BASE ENV_DIR SNAKEMAKE ENV_PY DOCKER MATLAB
}

pipeline_doctor() {
    local bad=0
    ok()   { printf '  OK    %s\n' "$1"; }
    fail() { printf '  FAIL  %s\n        what to do: %s\n' "$1" "$2"; bad=1; }
    warn() { printf '  WARN  %s\n' "$1"; }
    echo "Pipeline check — $_PIPE_DIR"
    echo "(paths saved in .pipeline_env; delete that file to search again)"
    if [ -n "$CONDA_BASE" ]; then ok "conda: $CONDA_BASE"
    else fail "conda not found" "run: bash tools/setup.sh   (or set CONDA_BASE in .pipeline_env)"; fi
    if [ -n "$SNAKEMAKE" ] && [ -x "$SNAKEMAKE" ]; then
        ok "snakemake $("$SNAKEMAKE" --version 2>/dev/null): $SNAKEMAKE"
    else fail "the '$PIPELINE_CONDA_ENV' environment (Snakemake) was not found" \
              "run: bash tools/setup.sh   (it creates it from workflow/envs/snakemake.yaml)"; fi
    if [ -n "$DOCKER" ]; then
        # `docker info` exits 0 even when it can't reach Docker; a server version means it's really running.
        if [ -n "$("$DOCKER" info --format '{{.ServerVersion}}' 2>/dev/null)" ]; then
            ok "docker running, may use $(( $("$DOCKER" info --format '{{.MemTotal}}') / 1024 / 1024 / 1024 )) GB: $DOCKER"
        else fail "docker is installed but not running" "open Docker Desktop, wait until it says it's running, then check again"; fi
    else fail "docker not found" "install Docker Desktop (bash tools/setup.sh can download it)"; fi
    if [ -n "$MATLAB" ]; then ok "matlab: $MATLAB"
    else warn "MATLAB not found: ENIGMA QC can't run (install it, or set MATLAB=\"/full/path/to/matlab\" in .pipeline_env)"; fi
    if [ -f "$_PIPE_DIR/FROZEN" ]; then
        warn "this copy is FROZEN ($(cat "$_PIPE_DIR/VERSION" 2>/dev/null)): it can't be run; use the current version"
    fi
    return $bad
}

pipeline_env_load
if [ "${1:-}" = "--doctor" ]; then pipeline_doctor; exit $?; fi
