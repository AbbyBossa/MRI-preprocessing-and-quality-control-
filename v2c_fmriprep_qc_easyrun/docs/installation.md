# Installation

Do this once per computer.

**The quick way (LOCAL):** `bash tools/setup.sh` does steps 1–4 for you (installs Miniforge
and Snakemake, starts or downloads Docker Desktop, downloads fMRIPrep), checks MATLAB, fills
in `projects/<name>/config.yaml`, and tells you what's left — see
[getting-started.md](getting-started.md#part-b--run-the-setup-one-command). This page
describes each step by hand, and the cluster (HPC) setup.

To see what you already have: `python tools/check_requirements.py` (after `conda activate snakemake`).
Each step shows where the command runs:
**LOCAL** (your own computer's Terminal) or **HPC LOGIN NODE** (the cluster, after `ssh`).

| Software | Version | Needed for | Local | HPC |
|---|---|---|---|---|
| conda (Miniconda/Anaconda) | any recent | installs Snakemake | ✓ | ✓ |
| Snakemake | 9.20.0 | running the workflow | ✓ | ✓ |
| Docker Desktop | 27.x or newer | running fMRIPrep locally | ✓ | — |
| Apptainer | cluster-provided | running fMRIPrep on the cluster | — | ✓ |
| fMRIPrep container | 25.1.1 | the preprocessing itself | ✓ | ✓ |
| FreeSurfer license | free | required by fMRIPrep | ✓ | ✓ |
| MATLAB (R2022b or newer) + Image Processing Toolbox | tested with R2023b | ENIGMA QC images | ✓ | not yet supported |
| ENIGMA QC scripts | lab versions | ENIGMA QC images and webpages | **included** (`required_tools/enigma_qc/`) | not yet supported |
| CONN | — | not yet used by this pipeline | — | — |

---

## 1. conda

**What:** a tool that installs software into separate, self-contained "environments",
so different projects don't break each other.

**Get it:** <https://docs.conda.io/en/latest/miniconda.html> (pick your operating system).

**Verify (LOCAL or HPC LOGIN NODE):**
```bash
conda --version
```

## 2. Snakemake

**What:** the workflow manager that runs the pipeline.

**Install (LOCAL or HPC LOGIN NODE)** — from the pipeline folder, using the pinned
environment file (the same one `tools/setup.sh` uses):
```bash
conda env create -f workflow/envs/snakemake.yaml
```

**Use it:** every new Terminal window needs the environment switched on first:
```bash
conda activate snakemake
```

**Verify:**
```bash
snakemake --version     # should print 9.20.0
```

## 3. Docker Desktop (LOCAL only)

**What:** runs "containers" — pre-packaged software. fMRIPrep is distributed this way.

**Get it:** <https://www.docker.com/products/docker-desktop/>. Install, then open Docker
Desktop and leave it running (whale icon in the menu bar).

**Settings that matter** (Docker Desktop → Settings → Resources):
- **Memory**: at least 16 GB. fMRIPrep is stopped by Docker if it needs more than this
  limit — whatever `config.yaml` says. The pipeline's default asks for 16 GB.
- **CPUs**: at least 8 (matches the pipeline default).
- **Disk**: at least 100 GB free for the image plus work files.

**Apple Silicon Macs (M1/M2/M3/M4):** fMRIPrep is built for Intel/AMD processors, so
it runs through emulation (slower, but works). Turn on
Settings → General → *"Use Rosetta for x86_64/amd64 emulation on Apple Silicon"*.

**Verify (LOCAL):**
```bash
docker info > /dev/null && echo "Docker is running"
```

## 4. fMRIPrep container

**What:** the fMRIPrep software itself, version 25.1.1. The version is set in
`projects/<name>/config.yaml` (`fmriprep.version`) and must match what you download here.

**Install (LOCAL)** — a large download (several GB), do it on a good connection:
```bash
docker pull --platform linux/amd64 nipreps/fmriprep:25.1.1
```

**Verify (LOCAL):**
```bash
docker run --rm --platform linux/amd64 nipreps/fmriprep:25.1.1 --version
# should print: fMRIPrep v25.1.1
```

**Install (HPC LOGIN NODE) — not yet tested on BlueHive.** Clusters use Apptainer
instead of Docker; it turns the Docker image into a single `.sif` file. Building can be
heavy, so ask your cluster documentation whether to do it in an interactive job:
```bash
module load apptainer        # module name varies by cluster
apptainer build fmriprep-25.1.1.sif docker://nipreps/fmriprep:25.1.1
```
Then set in `projects/<name>/config.yaml`:
```yaml
fmriprep:
  container_engine: "apptainer"
  apptainer_image: "/full/path/to/fmriprep-25.1.1.sif"
```
**Verify (HPC LOGIN NODE):** `apptainer run fmriprep-25.1.1.sif --version`

## 5. FreeSurfer license

**What:** fMRIPrep uses FreeSurfer, which requires a free license file (`license.txt`).

**Get it:** register at <https://surfer.nmr.mgh.harvard.edu/registration.html>; the file
arrives by email. Save it somewhere outside this repository (it must not be shared or
committed), and put its full path in `projects/<name>/config.yaml` under `freesurfer_license`.

**Verify (LOCAL or HPC LOGIN NODE):**
```bash
test -s /path/to/license.txt && echo "license found"
```
The pipeline also checks this automatically at startup.

## 6. MATLAB (ENIGMA QC)

**What:** a programming environment; the ENIGMA QC scripts are written in it. Needed only
for the ENIGMA QC stage. Use **R2022b or newer**: the ENIGMA scripts need MATLAB's
`quantile` function, which is built in from R2022b (older versions need the Statistics and
Machine Learning Toolbox). The **Image Processing Toolbox** (an add-on) is needed for the
cortical QC; the subcortical QC works without it.

**Get it:** through your institution's MATLAB license (<https://www.mathworks.com/downloads/>).
During installation, tick *Image Processing Toolbox*. To add it later: MATLAB → Home →
Add-Ons → search "Image Processing Toolbox".

**Where the pipeline looks for it:** automatically — first `matlab` on your PATH, then the
newest `/Applications/MATLAB_R*.app` on a Mac. If yours is elsewhere, set
`enigma_qc.matlab_cmd` to the full path of the `matlab` program (inside the `.app`, e.g.
`/Applications/MATLAB_R2023b.app/bin/matlab`, not the `.app` itself).

**Verify (LOCAL):**
```bash
/Applications/MATLAB_R2023b.app/bin/matlab -batch "disp(version); disp(license('test','Image_Toolbox'))"
# prints the version, then 1 if the Image Processing Toolbox is available
```
The pipeline also runs this check itself before any QC job (`derivatives/logs/enigma_qc/matlab_check.txt`).

## 7. ENIGMA QC scripts — included

**Nothing to install.** The ENIGMA QC scripts the pipeline uses ship with it in
`required_tools/enigma_qc/` (the lab's tested versions; origin, versions and licenses in
[required_tools/enigma_qc/README.md](../required_tools/enigma_qc/README.md)). The pipeline
uses them automatically and never changes them.

To use different copies instead, list their folder(s) in `projects/<name>/config.yaml`:
```yaml
enigma_qc:
  scripts_dirs:
    - "/full/path/to/your/ENIGMA_scripts"
```
Official downloads, for reference: <https://enigma.ini.usc.edu/protocols/imaging-protocols/>.

**Verify:** `python tools/check_requirements.py` — reports each ENIGMA script, MATLAB, and the
toolboxes as OK or MISSING.

**Cluster:** ENIGMA QC isn't set up for the cluster yet (MATLAB modules differ per cluster).

## 9. Clinical statistics screen — automatic

**Nothing to install.** `./pipeline gui` creates its own Python environment the first time
(`.envs/clinical_gui/` inside the pipeline folder; about 1 GB and a few minutes, needs internet
once) from `workflow/envs/clinical_gui.yaml`, with pinned versions: pandas 3.0.6, scipy 1.18.1,
statsmodels 0.15.0, matplotlib 3.11.2, openpyxl 3.1.5, streamlit 1.65.0. Delete that folder to
remove it. The screen runs in your browser at `http://127.0.0.1:8501`, on this computer only.

**Verify (LOCAL):** `.envs/clinical_gui/bin/python -m pytest -q clinical_gui` (statistics checked
against scipy/statsmodels, the workbook rules, and every analysis clicked through).

## Check everything at once (any window, no setup needed)

```bash
bash tools/pipeline_env.sh --doctor
```
Run it from the pipeline folder, **LOCAL** or on the **HPC LOGIN NODE**. It finds conda,
the `snakemake` environment, Docker and MATLAB **by their full paths**, so it also works in
windows where `conda activate` doesn't (VS Code's terminal, `bash-3.2$` prompts, Slurm jobs,
Claude Code). It lists each one as OK or FAIL with what to do. It never changes your shell's
startup files (`~/.zshrc`, `~/.bash_profile`).

What it found is saved in `.pipeline_env` in the pipeline folder (this computer only; not
shared). If it picked the wrong MATLAB or conda, edit that file, or delete it to search again.
To switch the environment on in the current window: `source tools/pipeline_env.sh`.

## Environment variables

None are required. (Docker needs no settings beyond Docker Desktop itself; the
FreeSurfer license path, MATLAB and ENIGMA locations come from `projects/<name>/config.yaml` or are
found automatically.)
