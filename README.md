## Developed, Adapted, and Maintained by Abigail Bossa
PhD Candidate in Translational Biomedical Science  
University of Rochester School of Medicine and Dentistry  

This repository builds upon methods and resources from the ENIGMA Consortium and was adapted by Abigail Bossa for use in the ZVR Lab.

# MRI-preprocessing-and-quality-control-
This repository contains scripts for preprocessing structural and functional MRI data, along with quality control pipelines for structural analyses, including cortical and subcortical segmentation and shape analysis. This workflow is based on the [ENIGMA](https://enigma.ini.usc.edu/) pipelines.


## Table of Contents

1. [fMRIPrep: Functional MRI Preprocessing](#1-fmriprep--mri-preprocessing)
2. [Structural QC: Cortical & Subcortical Segmentation](#2-structural-qc-cortical--subcortical-segmentation)
3. [Shape Analysis QC ](#3-shape-analysis)

--

## 1. fMRIPrep: MRI Preprocessing

[fMRIPrep](https://fmriprep.org/en/stable/) is a robust preprocessing pipeline for functional and structural MRI data.

### Installation

Full installation instructions can be found at:
https://fmriprep.org/en/stable/installation.html

Use the Docker installation for running scripts in this repository.

### Running fMRIPrep

Once installation is complete, run the following script in this repository:

```bash
fmriprep_general.sh
```

Ensure all paths and parameters within the script are updated to match your dataset and environment before running.

### Quality Checking fMRIPrep Outputs

To learn how to quality check fMRIPrep outputs, follow Andy's Brain Blog tutorial:

[fMRIPrep QC Tutorial – Andy's Brain Blog](https://www.youtube.com/watch?v=fQHEKSzFKDc)

## 2. Structural QC: Cortical & Subcortical Segmentation

This section covers quality control for structural MRI, including cortical parcellation and subcortical segmentation outputs (e.g., from FreeSurfer).

### Protocol

Follow the steps outlined in: ENIGMA_QC_Protocol.md within this repository

This document includes links to all necessary script downloads and QC instructions.

### Visual QC Guide

Use the following guide to visually quality check your structural images:
 [ENIGMA Structural QC Image Guide](https://drive.google.com/file/d/1P4z42tNPRwwX3U7-L_wsPkxsatGLZaCJ/edit)

 ## 3. Shape Analysis QC

This section covers subcortical shape analysis using the ENIGMA Shape toolbox. 

### Step 1: Download the Toolbox

Download the ENIGMA Shape toolbox from:

 [ENIGMA Shape Toolbox – Dropbox](https://www.dropbox.com/scl/fo/iu23s3cf9ma8r045ged61/AJ4CQ1N4Zx9JrfNnmKu1F0M?rlkey=hpkkd6233l784utjqfyh46efq&e=1&dl=0)

### Step 2: Run Shape Registration

Run the medial demons batch script on a **Linux machine or HPC**:

```bash
medial_demons_batchscript.sh
```

> **Note:** SLURM settings can be adjusted based on your cluster configuration and preferences.

### Step 3: Run Automated QC

After shape registration completes, run the automated QA batch script:

```bash
run_autoqa_batch_shape.sh
```

> **What to edit:** Beyond the SLURM settings, input/output paths, and number of subjects being analyzed, no other edits should be necessary.

### Step 4: Quality Check Shape Outputs

To quality check your shape analysis outputs, follow the protocol included in the downloaded toolbox: **ENIGMA_SHAPE_QC_MANUAL** 

---

## Additional Notes

- SLURM resource settings (CPUs, memory, walltime) in the batch scripts can be customized to fit your HPC environment.
- All scripts assume data has been organized in a BIDS-compatible directory structure.
- This workflow follows ENIGMA consortium protocols. For more information, visit [enigma.ini.usc.edu](https://enigma.ini.usc.edu/).

