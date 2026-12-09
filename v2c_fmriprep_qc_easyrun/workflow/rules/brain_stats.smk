# =============================================================================
#  Brain measures stage (added in v2c): FreeSurfer stats -> tables, one row per subject.
#
#    <output_root>/brain_stats/aseg_volumes.csv                 volumes + ICV (as asegstats2table)
#    <output_root>/brain_stats/{lh,rh}_<parc>_<measure>.csv     cortical measures (as aparcstats2table)
#    <output_root>/brain_stats/brain_stats_wide.csv             all on one row per subject
#    <output_root>/brain_stats/extraction_report.csv            which files each subject had
#  Every selected subject is included; QC-Fail subjects are dropped later, in the clinical
#  statistics step, so that decision stays visible and reversible.
#  Stage documentation: docs/stages/brain-stats.md
# =============================================================================

_bstats = config.get("brain_stats") or {}
BRAIN_STATS_ENABLED = str(_bstats.get("enabled", True)).strip().lower() in ("true", "yes", "1")
BRAIN_STATS_DIR = f"{OUTPUT_ROOT}/brain_stats"
BRAIN_STATS_TABLE = f"{BRAIN_STATS_DIR}/brain_stats_wide.csv"
BRAIN_STATS_PARCELLATIONS = list(_bstats.get("parcellations") or ["aparc"])


def brain_stats_outputs() -> list[str]:
    """Final outputs of this stage (empty when it is turned off)."""
    return [BRAIN_STATS_TABLE] if BRAIN_STATS_ENABLED else []


rule brain_stats:
    """Read every selected subject's FreeSurfer stats files into tables (seconds)."""
    input:
        # Wait for each subject's fMRIPrep (which runs FreeSurfer). The stats files themselves
        # aren't declared by fMRIPrep's rule, so the script checks them and names any missing.
        reports=expand(REPORT, subject=SUBJECTS),
        # FreeSurfer's "finished" marker per subject (when FreeSurfer runs inside fMRIPrep): a subject
        # whose FreeSurfer was skipped is redone before its measures are read.
        freesurfer=expand(FREESURFER_OK, subject=SUBJECTS) if FREESURFER_IN_FMRIPREP and not FREESURFER_OVERRIDDEN else [],
    output:
        wide=BRAIN_STATS_TABLE,
        aseg=f"{BRAIN_STATS_DIR}/aseg_volumes.csv",
        # extraction_report.csv is written too but not listed: Snakemake deletes a failed step's
        # outputs, and the report is what explains the failure.
    log:
        f"{LOG_DIR}/brain_stats/extract.log",
    threads: 1
    resources:
        mem_mb=1000,
        runtime=10,
    params:
        freesurfer_dir=FREESURFER_DIR,
        out_dir=BRAIN_STATS_DIR,
        subjects=SUBJECTS,
        parcellations=BRAIN_STATS_PARCELLATIONS,
    script:
        "../scripts/extract_fs_stats.py"
