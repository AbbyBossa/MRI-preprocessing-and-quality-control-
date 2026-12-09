# =============================================================================
#  Preprocessing stage: fMRIPrep (one job per subject) and optional cleanup.
#  Stage documentation: docs/stages/fmriprep.md
# =============================================================================


def fsaverage_copy_cmd() -> str:
    """Copy FreeSurfer's fsaverage template out of the fMRIPrep container (once per project)."""
    image = FMRIPREP.get("apptainer_image") if FMRIPREP["container_engine"] == "apptainer" else f"nipreps/fmriprep:{FMRIPREP['version']}"
    copy = "cp -R /opt/freesurfer/subjects/fsaverage /out/.fsaverage_copy && mv /out/.fsaverage_copy /out/fsaverage"
    if FMRIPREP["container_engine"] == "apptainer":
        return f"apptainer exec --bind {shlex.quote(FMRIPREP_FS_DIR)}:/out {shlex.quote(image)} sh -c {shlex.quote(copy)}"
    platform = f"--platform {shlex.quote(FMRIPREP['docker_platform'])} " if FMRIPREP.get("docker_platform") else ""
    return (f"docker run --rm {platform}-v {shlex.quote(FMRIPREP_FS_DIR)}:/out --entrypoint sh "
            f"{shlex.quote(image)} -c {shlex.quote(copy)}")


rule fsaverage:
    """Once per project, before any subject: put FreeSurfer's fsaverage template in place.
    Otherwise subjects starting at the same second both try to copy it, and fMRIPrep then skips
    FreeSurfer for one of them while still reporting success."""
    output:
        FSAVERAGE_MARKER,
    log:
        f"{LOG_DIR}/fmriprep/fsaverage.log",
    threads: 1
    resources:
        mem_mb=1000,
        runtime=30,
    params:
        fs_dir=FMRIPREP_FS_DIR,
        cmd=fsaverage_copy_cmd(),
    shell:
        """
        mkdir -p {params.fs_dir:q}
        rm -rf {params.fs_dir:q}/.fsaverage_copy
        # Snakemake creates fsaverage/surf/ (the output's folder) before this step: remove it, and any
        # incomplete copy, so the template is copied whole.
        if [ -n "$(find {params.fs_dir:q}/fsaverage -type f 2>/dev/null | head -1)" ]; then
            echo "fsaverage folder exists but is incomplete (no surf/lh.white); replacing it" > {log:q}
        fi
        rm -rf {params.fs_dir:q}/fsaverage
        {params.cmd} >> {log:q} 2>&1
        """


def fmriprep_inputs(wildcards) -> dict:
    inputs = {}
    if CONVERSION_ENABLED:
        inputs["bids_conversion"] = ancient(CONVERSION_MARKER)
    else:
        inputs["subject_dir"] = f"{BIDS_DIR}/sub-{wildcards.subject}"
    if FREESURFER_IN_FMRIPREP:
        inputs["fsaverage"] = ancient(FSAVERAGE_MARKER)      # must exist; its date never triggers reruns
    return inputs


rule fmriprep:
    """Run fMRIPrep on one subject (all of its sessions) inside a container."""
    input:
        unpack(fmriprep_inputs),
    output:
        report=REPORT,
    log:
        f"{LOG_DIR}/fmriprep/sub-{{subject}}.log",
    threads: int(FMRIPREP["threads"])
    resources:
        mem_mb=int(FMRIPREP["mem_mb"]),
        runtime=int(FMRIPREP["runtime"]),
    params:
        script=f"{workflow.basedir}/scripts/fmriprep_general_v2.sh",
        engine=FMRIPREP["container_engine"],
        version=FMRIPREP["version"],
        # Optional settings are passed only when set, so an empty value can't swallow the next option.
        engine_options=container_options(FMRIPREP),
        license=config["freesurfer_license"],
        bids_dir=BIDS_DIR,
        output_dir=OUTPUT_DIR,
        work_dir=WORK_DIR,
        output_spaces=FMRIPREP["output_spaces"],
        extra_args=FMRIPREP.get("extra_args") or "",
        clean_marker=CLEAN_MARKER,
        recon_done=lambda wc: RECON_DONE.format(subject=wc.subject) if FREESURFER_IN_FMRIPREP else "",
    shell:
        # A new run recreates the work folder, so an old "cleaned" marker no longer applies.
        # extra_args is left unquoted on purpose so it splits into separate fMRIPrep options.
        """
        rm -f {params.clean_marker:q}
        echo "[$(date)] Starting fMRIPrep for sub-{wildcards.subject}" > {log:q}
        bash {params.script:q} \
            --engine {params.engine:q} \
            --version {params.version:q} \
            {params.engine_options} \
            --license {params.license:q} \
            --bids {params.bids_dir:q} \
            --out {params.output_dir:q} \
            --work {params.work_dir:q} \
            --participant {wildcards.subject:q} \
            --nprocs {threads} \
            --mem-mb {resources.mem_mb} \
            --output-spaces {params.output_spaces:q} \
            -- {params.extra_args} \
            >> {log:q} 2>&1
        # fMRIPrep can say "finished successfully" with FreeSurfer skipped; never accept that.
        if [ -n {params.recon_done:q} ] && [ ! -f {params.recon_done:q} ]; then
            echo "ERROR: fMRIPrep reported success, but FreeSurfer did not finish for sub-{wildcards.subject}" \
                 "(no {params.recon_done}). Look for 'Error on' lines above. The subject is redone on the next run." >> {log:q}
            exit 1
        fi
        echo "[$(date)] Finished fMRIPrep for sub-{wildcards.subject}" >> {log:q}
        """


rule freesurfer_check:
    """Confirm FreeSurfer finished for a subject (its recon-all.done marker) before QC and brain stats
    use it. Seconds; for subjects processed earlier it never re-runs fMRIPrep."""
    input:
        report=REPORT,
    output:
        ok=FREESURFER_OK,
    log:
        f"{LOG_DIR}/fmriprep/sub-{{subject}}.freesurfer_check.log",
    threads: 1
    resources:
        mem_mb=100,
        runtime=5,
    params:
        recon_done=lambda wc: RECON_DONE.format(subject=wc.subject),
    shell:
        """
        if [ -f {params.recon_done:q} ]; then
            echo "FreeSurfer finished: $(tail -1 "$(dirname {params.recon_done:q})/recon-all-status.log" 2>/dev/null)" > {output.ok:q}
            cp {output.ok:q} {log:q}
        else
            echo "FreeSurfer did not finish for sub-{wildcards.subject}: {params.recon_done} is missing, although fMRIPrep's" \
                 "report exists. Redo this subject: ./pipeline run -- --forcerun fmriprep --config 'subjects={{\"include\":[\"{wildcards.subject}\"]}}'" > {log:q}
            cat {log:q} >&2
            exit 1
        fi
        """


rule clean_work:
    """Opt-in: delete one finished subject's fMRIPrep work folder (see clean_work.py for safeguards)."""
    output:
        marker=CLEAN_MARKER,
    log:
        f"{LOG_DIR}/clean_work/sub-{{subject}}.log",
    threads: 1
    resources:
        mem_mb=500,
        runtime=30,
    params:
        # Passed as params, not inputs, so asking for cleanup never triggers fMRIPrep.
        report=REPORT,
        work_dir=WORK_DIR,
        work_root=WORK_ROOT,
        bids_dir=BIDS_DIR,
    script:
        "../scripts/clean_work.py"
