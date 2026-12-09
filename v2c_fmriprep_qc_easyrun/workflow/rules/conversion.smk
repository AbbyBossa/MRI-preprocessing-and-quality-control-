# =============================================================================
#  Optional DICOM to BIDS conversion stage.
#  This stage is only required when bids_conversion.enabled is true.
# =============================================================================

rule bids_conversion:
    """Convert selected Moon/Flower subjects, relabel fieldmaps, and validate BIDS."""
    output:
        CONVERSION_MARKER,
    log:
        f"{LOG_DIR}/bids_conversion/all.log",
    threads: int(CONVERSION.get("workers", 1))
    resources:
        mem_mb=2000,
        runtime=int(CONVERSION.get("timeout", 3600)) // 60,
    params:
        wrapper=CONVERSION_WRAPPER,
        python=sys.executable,
        bids_dir=BIDS_DIR,
        moon_source=CONVERSION.get("moon_source", ""),
        flower_source=CONVERSION.get("flower_source", ""),
        mapping_config=CONVERSION.get("mapping_config", ""),
        dcm2bids=CONVERSION.get("dcm2bids", ""),
        bids_validator=CONVERSION.get("bids_validator", ""),
        validate=bool(CONVERSION.get("validate", True)),
        workers=int(CONVERSION.get("workers", 1)),
        timeout=int(CONVERSION.get("timeout", 3600)),
        validation_timeout=int(CONVERSION.get("validation_timeout", 1800)),
        moon_subjects=" ".join(shlex.quote(str(s).removeprefix("sub-")) for s in (CONVERSION.get("subjects", {}).get("moon") or [])),
        flower_subjects=" ".join(shlex.quote(str(s).removeprefix("sub-")) for s in (CONVERSION.get("subjects", {}).get("flower") or [])),
        report=f"{LOG_DIR}/bids_conversion/all.report.json",
    shell:
        """
        set -e
        mkdir -p "$(dirname {output:q})" "$(dirname {params.report:q})"
        args=(
          --bids-root {params.bids_dir:q}
          --mapping-config {params.mapping_config:q}
          --moon-source {params.moon_source:q}
          --flower-source {params.flower_source:q}
          --sessions Moon Flower
          --workers {params.workers}
          --timeout {params.timeout}
          --validation-timeout {params.validation_timeout}
          --report {params.report:q}
        )
        if [ -n {params.dcm2bids:q} ]; then args+=(--dcm2bids {params.dcm2bids:q}); fi
        if [ -n {params.bids_validator:q} ]; then args+=(--bids-validator {params.bids_validator:q}); fi
        if [ "{params.validate}" = "True" ]; then args+=(--validate); fi
        if [ -n "{params.moon_subjects}" ]; then
          read -r -a moon_subjects <<< "{params.moon_subjects}"
          args+=(--moon-subjects "${{moon_subjects[@]}}")
        fi
        if [ -n "{params.flower_subjects}" ]; then
          read -r -a flower_subjects <<< "{params.flower_subjects}"
          args+=(--flower-subjects "${{flower_subjects[@]}}")
        fi
        {params.python:q} {params.wrapper:q} "${{args[@]}}" >> {log:q} 2>&1
        touch {output:q}
        """

rule bids_conversion_only:
    """Run only the optional DICOM conversion stage."""
    input:
        CONVERSION_MARKER,
