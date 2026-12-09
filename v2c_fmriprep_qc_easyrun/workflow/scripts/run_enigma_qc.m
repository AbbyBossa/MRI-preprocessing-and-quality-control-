function run_enigma_qc()
%RUN_ENIGMA_QC  Make the ENIGMA QC images for one subject, without editing ENIGMA code.
%
%   Called by the enigma_subcortical_pngs / enigma_cortical_pngs rules
%   (workflow/rules/enigma_qc.smk) as:
%       matlab -sd <temporary folder> -batch "addpath(<this folder>); run_enigma_qc"
%
%   Inputs come from environment variables, so paths with spaces or quotes are safe:
%     ENIGMA_QC_MODULE        subcortical | cortical
%     ENIGMA_QC_SCRIPTS_DIRS  ENIGMA script folders separated by ':' (first listed wins)
%     ENIGMA_QC_OUT_DIR       the module's QC folder; images go in <out>/<subject>/
%     ENIGMA_QC_SUBJECT       FreeSurfer subject folder name, e.g. sub-13
%     ENIGMA_QC_T1            <freesurfer>/<subject>/mri/orig_nu.mgz
%     ENIGMA_QC_LABELS        <freesurfer>/<subject>/mri/aparc+aseg.mgz
%
%   Outputs: PNG images in <out>/<subject>/ (exact names are listed in enigma_qc.smk).
%   Any problem raises an error, so MATLAB exits non-zero and the Snakemake job fails
%   (the old manual loop used try without catch, which hid failed subjects).

module  = required_env('ENIGMA_QC_MODULE');
outDir  = required_env('ENIGMA_QC_OUT_DIR');
subject = required_env('ENIGMA_QC_SUBJECT');
t1      = required_env('ENIGMA_QC_T1');
labels  = required_env('ENIGMA_QC_LABELS');
add_enigma_dirs(required_env('ENIGMA_QC_SCRIPTS_DIRS'));

% The ENIGMA functions silently draw "FS failed to output labels" placeholder
% images when they cannot open an input, so check the inputs first.
check_readable(t1, 'T1 image (mri/orig_nu.mgz)');
check_readable(labels, 'FreeSurfer labels (mri/aparc+aseg.mgz)');

fprintf('ENIGMA %s QC for %s\n  T1:     %s\n  labels: %s\n  output: %s\n', ...
        module, subject, t1, labels, fullfile(outDir, subject));

switch module
    case 'subcortical'
        func_make_subcorticalFS_ENIGMA_QC(outDir, subject, t1, labels);
    case 'cortical'
        func_make_corticalpngs_ENIGMA_QC(outDir, subject, t1, labels);
    otherwise
        error('run_enigma_qc:module', 'Unknown ENIGMA QC module "%s" (use subcortical or cortical).', module);
end
close all;
fprintf('Done with subject: %s (%s QC)\n', subject, module);
end


function value = required_env(name)
value = getenv(name);
if isempty(value)
    error('run_enigma_qc:env', 'Environment variable %s is not set. Run this through Snakemake.', name);
end
end


function add_enigma_dirs(dirList)
% addpath puts each folder first, so add in reverse to keep the listed order.
dirs = strsplit(dirList, ':');
for k = numel(dirs):-1:1
    if ~isfolder(dirs{k})
        error('run_enigma_qc:dir', 'ENIGMA scripts folder not found: %s', dirs{k});
    end
    addpath(dirs{k});
end
end


function check_readable(file, description)
fid = fopen(file, 'r');
if fid < 0
    error('run_enigma_qc:input', ...
          ['%s not found or not readable:\n  %s\n' ...
           'Check that fMRIPrep/FreeSurfer finished for this subject.'], description, file);
end
fclose(fid);
end
