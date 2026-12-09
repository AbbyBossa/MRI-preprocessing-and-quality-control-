# CTSI Pilot — fMRIPrep + ENIGMA QC pipeline

A Snakemake workflow that runs fMRIPrep (with FreeSurfer) on every subject of a BIDS dataset,
locally with Docker (cluster support with Apptainer is in progress), then makes ENIGMA structural
QC pictures and webpages with MATLAB and tables of FreeSurfer brain measures. A step-by-step
screen in your browser takes you from setup to QC review and clinical statistics. The only manual
step is reviewing the QC.

**First time? Start with [docs/getting-started.md](docs/getting-started.md)** — what you
need, how your data must be organized, and what to run, on one page.

## Quick start (LOCAL, in Terminal, from the pipeline folder)

1. Get a FreeSurfer license, install MATLAB (R2022b or newer), and have your data in BIDS format.
2. Run `bash tools/setup.sh`. It installs conda/Snakemake, starts or downloads Docker,
   downloads fMRIPrep, asks where your data and license are, creates your project
   (`projects/<name>/config.yaml`), and checks everything
   ([required_tools/](required_tools/README.md) lists who provides what).
3. Easiest: open the step-by-step screen and follow it ([docs/gui.md](docs/gui.md)):
   ```bash
   ./pipeline gui
   ```
   Or use Terminal commands ([docs/running.md](docs/running.md)); no `conda activate` needed:
   ```bash
   ./pipeline dryrun
   ./pipeline run --subjects 01
   ./pipeline run
   ./pipeline status
   ```
   (`dryrun` shows what would run and runs nothing; `--subjects 01` processes one subject first,
   a few hours; `run` processes everyone in the background; `status` says how it's going.)
4. Review the QC in the screen's **Review subjects** step — or open each
   `derivatives/fmriprep/sub-<ID>.html` report and the ENIGMA webpages in
   `derivatives/enigma_qc/subcortical/` and `derivatives/enigma_qc/cortical/`.

Full documentation: [docs/index.md](docs/index.md). Changes: [CHANGELOG.md](CHANGELOG.md).
