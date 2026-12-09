#!/usr/bin/env bash
# ============================================================================
# make_enigma_webpage.sh — run an ENIGMA QC webpage script safely, unmodified.
#
# Called by the enigma_<module>_webpage rules (workflow/rules/enigma_qc.smk).
#
# Inputs:
#   $1      the ENIGMA webpage script (make_ENIGMA_QC_webpage.sh or
#           make_subcortical_ENIGMA_QC_webpage.sh) — only read, never changed
#   $2      the module's QC folder, containing one sub-<ID>/ image folder per subject
#   $3...   the HTML files the ENIGMA script is expected to create
#
# Outputs: the HTML webpages, written by the ENIGMA script into the QC folder.
#
# Replaces the manual protocol steps (chmod 777 and sed -i on the ENIGMA script):
#   - Windows line endings are stripped into a temporary copy, which is run with bash.
#   - The ENIGMA script runs `cd $1` unquoted and without an error check, so it's run
#     from inside the QC folder with "." as its argument; paths with spaces are safe.
# ============================================================================
set -euo pipefail

die() {
    echo "ERROR (make_enigma_webpage.sh): $*" >&2
    exit 2
}

[[ $# -ge 3 ]] || die "usage: make_enigma_webpage.sh <enigma_script> <qc_dir> <expected.html>..."
enigma_script="$1"
qc_dir="$2"
shift 2
expected=("$@")

[[ -f "$enigma_script" ]] || die "ENIGMA webpage script not found: '$enigma_script'."
[[ -d "$qc_dir" ]] || die "QC folder not found: '$qc_dir'. The image step may not have run."

# The ENIGMA script treats EVERY subfolder as a subject; warn about anything unexpected.
others="$(cd "$qc_dir" && find . -mindepth 1 -maxdepth 1 -type d ! -name 'sub-*' | sed 's|^\./|  |')"
if [[ -n "$others" ]]; then
    echo "WARNING: these folders in $qc_dir are not subject folders but will appear on the webpage:"
    echo "$others"
fi

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
tr -d '\r' < "$enigma_script" > "$tmp/webpage.sh"

echo "Running (cleaned copy of) $enigma_script in $qc_dir"
(cd "$qc_dir" && bash "$tmp/webpage.sh" .)

# Check every expected page exists and shows at least one image.
for page in "${expected[@]}"; do
    [[ -s "$page" ]] || die "expected webpage was not created: $page"
    grep -q '<img' "$page" || die "webpage has no images: $page. Check the sub-*/ image folders in $qc_dir."
done
echo "Created ${#expected[@]} webpage(s) in $qc_dir"
