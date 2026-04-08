# Quality Checking Surface-Based & Subcortical Outputs from fMRIPrep / FreeSurfer

> **Before you begin:** Replace all placeholder paths (marked with `< >`) with your own directory paths before running any scripts or code.

---

## Part 1 — Quality Checking Surface-Based Cortical Outputs

### Step 1 — Download ENIGMA Cortical QC Scripts
Download the **ENIGMA Cortical QC 2.0** scripts from the [ENIGMA imaging protocols page](https://enigma.ini.usc.edu/protocols/imaging-protocols/cortical_pngs/).

---

### Step 2 — Run the MATLAB QC Script
Open the MATLAB script downloaded in Step 1 and edit the following path variables to match your system:

```matlab
% --- EDIT THESE PATHS ---
QC_output_directory = '<path/to/your/cortical/QC/output/folder>';
FS_directory        = '<path/to/your/freesurfer/output/folder>';
```

Run the script once paths are updated.

---

### Step 3 — Generate an HTML QC Webpage

For easier viewing, compile all QC images into a single HTML page.

**a) Download the shell script**

Download `make_ENIGMA_QC_webpage.sh` and place it in a convenient location.

**b) Make the script executable**
```bash
chmod 777 make_ENIGMA_QC_webpage.sh
```

**c) Run the script**, pointing it to your MATLAB QC output directory:
```bash
./make_ENIGMA_QC_webpage.sh <path/to/your/cortical/QC/output/folder>

# Example:
# ./make_ENIGMA_QC_webpage.sh /enigma/subjects/QC/
```

> **Troubleshooting:** If the script fails, fix Windows-style line endings first:
> ```bash
> sed -i -e 's/\r$//' make_ENIGMA_QC_webpage.sh
> ```

This will generate `ENIGMA_Cortical_QC.html` inside your QC output folder.

> **Tip:** To review QC on another computer, copy the entire QC output folder to that machine and open the HTML file locally — no other dependencies needed.

---

### Step 4 — Review Images Using the ENIGMA Control Guide
Use the **ENIGMA Cortical Control Guide 2.0** to evaluate cortical parcellation quality.


---

---

## Part 2 — Quality Checking Subcortical Outputs from FreeSurfer

### Step 1 — Download ENIGMA Subcortical QC Scripts

Download and unzip the ENIGMA QC package:
- [QC_ENIGMA_Cortex.zip](http://enigma.ini.usc.edu/wp-content/uploads/CORTEX/QC_ENIGMA_Cortex.zip)
- [func_make_subcorticalFS_ENIGMA_QC.m](http://enigma.ini.usc.edu/wp-content/uploads/scripts/func_make_subcorticalFS_ENIGMA_QC.m)
- [make_subcortical_ENIGMA_QC_webpage.sh](http://enigma.ini.usc.edu/wp-content/uploads/scripts/make_subcortical_ENIGMA_QC_webpage.sh)

Move all downloaded scripts into the **same folder**.

---

### Step 2 — Add the Script Folder to MATLAB's Path
In MATLAB, add your ENIGMA QC scripts folder to the path:
```matlab
addpath('<path/to/your/ENIGMA_QC/scripts/folder>');
```

---

### Step 3 — Create a QC Output Directory
Create or choose a folder to store QC output images. Pick somewhere with easy access.

---

### Step 4 — Run the Subcortical QC Script in MATLAB

Edit the two path variables below, then run the full block in MATLAB:

```matlab
% --- EDIT THESE PATHS ---
QC_output_directory = '<path/to/your/subcortical/QC/output/folder>';
FS_directory        = '<path/to/your/freesurfer/output/folder>';

% Example:
% QC_output_directory = '/Users/yourname/Desktop/MyProject_QC/';
% FS_directory        = '/Users/yourname/Desktop/bids_project/fmriprepderivatives/sourcedata/freesurfer/';

% --- DO NOT EDIT BELOW THIS LINE ---
a = dir(char(strcat(FS_directory, '/subj*'))); % Selects only subject folders with FS output

for x = 1:size(a, 1)
    [c, b, d] = fileparts(a(x,1).name); % b = subject name
    try
        func_make_subcorticalFS_ENIGMA_QC( ...
            QC_output_directory, ...
            b, ...
            [FS_directory, '/', b, '/mri/orig.mgz'], ...
            [FS_directory, '/', b, '/mri/aparc+aseg.mgz']);
    end
    display(['Done with subject: ', b, ': ', num2str(x-2), ' of ', num2str(size(a,1)-2)]);
end
```

> **Note:** The `subj*` wildcard on the `dir()` line assumes your FreeSurfer subject folders begin with `subj`. Update this pattern if your folders use a different naming convention (e.g., `sub-*`).
