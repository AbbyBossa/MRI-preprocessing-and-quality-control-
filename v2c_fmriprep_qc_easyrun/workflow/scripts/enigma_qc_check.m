function enigma_qc_check()
%ENIGMA_QC_CHECK  Confirm MATLAB can run the ENIGMA QC functions, before any subject runs.
%
%   Called once per run by the enigma_qc_check rule (workflow/rules/enigma_qc.smk).
%
%   Inputs (environment variables):
%     ENIGMA_QC_SCRIPTS_DIRS  ENIGMA script folders separated by ':' (first listed wins)
%     ENIGMA_QC_MODULES       comma-separated modules: subcortical, cortical
%     ENIGMA_QC_REPORT        file to write the results to
%
%   Output: ENIGMA_QC_REPORT — MATLAB version and where each function was found.
%   If anything is missing it raises an error listing every problem, and the
%   QC jobs don't start.

dirList = getenv('ENIGMA_QC_SCRIPTS_DIRS');
modules = strsplit(getenv('ENIGMA_QC_MODULES'), ',');
report  = getenv('ENIGMA_QC_REPORT');

dirs = strsplit(dirList, ':');
for k = numel(dirs):-1:1
    addpath(dirs{k});
end

% Functions each module calls. quantile is built into MATLAB from R2022b (older versions
% need the Statistics toolbox); the lab's MathWorks copy is deliberately not bundled.
needed = {'load_mgh', 'strlen', 'quantile', 'textread'};   % strlen: FreeSurfer helper used by load_mgh
if any(strcmp(modules, 'subcortical'))
    needed{end+1} = 'func_make_subcorticalFS_ENIGMA_QC';
end
if any(strcmp(modules, 'cortical'))
    needed = [needed, {'func_make_corticalpngs_ENIGMA_QC', 'imadjust'}];
end

problems = {};
lines = {sprintf('MATLAB %s', version), sprintf('Modules: %s', strjoin(modules, ', ')), ''};
for k = 1:numel(needed)
    where = which(needed{k});
    if isempty(where)
        problems{end+1} = sprintf('MATLAB cannot find "%s".', needed{k}); %#ok<AGROW>
    end
    lines{end+1} = sprintf('%-36s %s', needed{k}, where); %#ok<AGROW>
end

% The cortical function calls imadjust, which needs a licensed Image Processing Toolbox.
if any(strcmp(modules, 'cortical'))
    if license('test', 'Image_Toolbox')
        lines{end+1} = 'Image Processing Toolbox: licensed';
    else
        lines{end+1} = 'Image Processing Toolbox: NOT licensed';
        problems{end+1} = ['Cortical QC needs the MATLAB Image Processing Toolbox (for imadjust), ' ...
                           'but it is not installed or licensed. Install it, or set ' ...
                           'enigma_qc.modules: [subcortical] in your project config (projects/<name>/config.yaml).'];
    end
end

if ~isempty(problems)
    error('enigma_qc_check:missing', 'ENIGMA QC cannot run:\n  - %s', strjoin(problems, '\n  - '));
end

fid = fopen(report, 'w');
if fid < 0
    error('enigma_qc_check:report', 'Cannot write %s', report);
end
fprintf(fid, '%s\n', lines{:});
fclose(fid);
fprintf('%s\n', lines{:});
end
