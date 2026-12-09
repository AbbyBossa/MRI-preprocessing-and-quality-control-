# Bundled ENIGMA QC scripts

These are the exact third-party files the ENIGMA QC stage runs, bundled so users don't
have to find and download them. The pipeline uses this folder automatically
(`enigma_qc.scripts_dirs` empty in `config/config.yaml`).

**Do not edit these files.** The pipeline passes paths as arguments and runs the webpage
scripts from temporary cleaned copies, so no changes are ever needed. To use different
versions, put them in your own folder and list it in `enigma_qc.scripts_dirs`.

## Files

| File | Author / origin | What the pipeline uses it for | MD5 |
|---|---|---|---|
| `func_make_subcorticalFS_ENIGMA_QC.m` | ENIGMA consortium (N. Jahanshad, USC), unmodified; identical to the official download | subcortical QC images | `52e34013ee45aa1bbe8d5eaf345f09fe` |
| `make_subcortical_ENIGMA_QC_webpage.sh` | ENIGMA consortium, unmodified (lab copy was named `make_subcortical_ENIGMA_QC_webpage.sh .txt`) | subcortical webpages | `041d88825caf46a3521e8f0c85379c1f` |
| `func_make_corticalpngs_ENIGMA_QC.m` | ENIGMA Cortical QC 2.0 (N. Jahanshad, USC), **lab-modified version** (marked "AFM": 8 slices at 10–90% instead of the official 4–5, plus an `imadjust` call) | cortical QC images | `ff85bb11f8c87e6f84b490f557a6758c` |
| `make_ENIGMA_QC_webpage.sh` | ENIGMA Cortical QC 2.0, **lab version** matching the 8-slice function above | cortical webpage | `459fb620b7a2bdf427f637cb3677340e` |
| `FScortical_RGB.txt` | ENIGMA Cortical QC 2.0 (FreeSurfer cortical color table) | cortical image colors | `a0f3f426ef9640484c6c9b4134977cb2` |
| `load_mgh.m` | FreeSurfer (Bruce Fischl, MGH), shipped inside ENIGMA Cortical QC 2.0 | reads FreeSurfer `.mgz` images | `c9dcb4051d9ad01232f74e2e6d2dd460` |
| `strlen.m` | FreeSurfer (Bruce Fischl, MGH), shipped inside ENIGMA Cortical QC 2.0 | helper called by `load_mgh.m` | `b205c4dcf2b38c712e2fd8aedeac95ae` |

This is the complete set: MATLAB's `matlab.codetools.requiredFilesAndProducts` lists exactly these
files plus the lab folder's `quantile.m`/`prctile.m` (MathWorks copies, not bundled; MATLAB R2022b+
has `quantile` built in, giving identical results).

Copied 2026-09-28 from the lab's ENIGMA_QC folders (`ENIGMA_Cortical_QC_2.0`,
`Enigmashape_scripts`); these are the versions the pipeline was tested with.

Official sources:
- <http://enigma.ini.usc.edu/wp-content/uploads/CORTEX/QC_ENIGMA_Cortex.zip>
- <http://enigma.ini.usc.edu/wp-content/uploads/scripts/func_make_subcorticalFS_ENIGMA_QC.m>
- <http://enigma.ini.usc.edu/wp-content/uploads/scripts/make_subcortical_ENIGMA_QC_webpage.sh>

Note: the official cortical download (checked 2026-09-28) draws only 4 slices but its
webpage links 5, so one image per row would be broken; that's one reason the lab
versions are bundled.

## Licenses

- **ENIGMA scripts:** free downloads from enigma.ini.usc.edu with no license file. Bundled
  here for convenience; if you share this pipeline outside the lab, credit ENIGMA and
  consider confirming redistribution with enigma@ini.usc.edu.
- **`load_mgh.m`, `strlen.m`:** FreeSurfer, covered by the FreeSurfer license
  (<https://surfer.nmr.mgh.harvard.edu/fswiki/FreeSurferOpenSourceLicense>); its copyright
  header is kept intact.
- **MATLAB** is commercial software and is **not** included — see `../README.md`.

If you use these QC outputs in a publication, cite the ENIGMA protocols
(<https://enigma.ini.usc.edu/protocols/imaging-protocols/>).
