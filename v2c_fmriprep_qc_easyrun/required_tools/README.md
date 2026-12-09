# Required tools

Everything the pipeline needs, and who provides it. Most of it is installed for you by
one command (LOCAL, from the pipeline folder):

```bash
bash tools/setup.sh                           # installs / downloads, then checks everything
```

To only check what you have (after `conda activate snakemake`):
```bash
python tools/check_requirements.py            # add --quick to skip starting MATLAB
```

| Tool | Needed for | Who provides it | Details |
|---|---|---|---|
| conda (Miniforge) + Snakemake 9.20 | running the pipeline | **`tools/setup.sh`** | [docs/installation.md](../docs/installation.md#2-snakemake) |
| Docker Desktop | running fMRIPrep (local) | **`tools/setup.sh`** starts it, or downloads and opens the installer (you click through once) | [docs/installation.md](../docs/installation.md#3-docker-desktop-local-only) |
| fMRIPrep 25.1.1 container | preprocessing | **`tools/setup.sh`** (or automatically on the first run) | `docker pull --platform linux/amd64 nipreps/fmriprep:25.1.1` |
| FreeSurfer license | fMRIPrep | **you** (personal, free); setup asks where it is | [docs/installation.md](../docs/installation.md#5-freesurfer-license) |
| MATLAB R2022b or newer + Image Processing Toolbox | ENIGMA QC | **you** (institutional license); setup checks it | [docs/installation.md](../docs/installation.md#6-matlab-enigma-qc) |
| ENIGMA QC scripts | ENIGMA QC | **included** — [`enigma_qc/`](enigma_qc/) | nothing to do |

The bundled ENIGMA scripts are third-party code; see [`enigma_qc/README.md`](enigma_qc/README.md)
for their origin, versions, and licenses. Never edit them.
