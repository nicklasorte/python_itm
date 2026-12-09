function export_fixtures_rev1(out_root)
%EXPORT_FIXTURES_REV1 Stage S0b: write the MATLAB fixtures python_itm compares against.
%   EXPORT_FIXTURES_REV1() writes, under tests/fixtures/ of this repository:
%     matlab/core_cases.csv          itm_p2p_rev1 / itm_area_rev1 on every reference case
%     matlab/core_grid.csv           50 reference links x 7 reliabilities x 3 confidences
%     matlab/profile_points.csv      geodesic sample points for three links
%     matlab/profile_dc_baltimore.csv  the Washington to Baltimore profile
%     matlab/links.csv               itm_pathloss_rev1 on the fidelity links, the
%                                    README example, and 250 transmitters
%     links/tiles.sha256             every terrain tile those runs read
%   Each CSV starts with a line "# matlab_itm=<commit> release=<release>".
%
%   Run it in MATLAB R2025b with matlab_itm (pinned commit a59880a) on the
%   path and network access for terrain tiles. Fill in
%   tests/fixtures/links/fidelity_links.csv first (PLAN.md, S0b).
%
%   This script was written without MATLAB available (stage S0) and hasn't
%   been run. Expect to fix small errors on the first run.

if nargin < 1
    out_root = fullfile(fileparts(fileparts(mfilename('fullpath'))), 'fixtures');
end
ref_dir = fullfile(fileparts(out_root), 'reference');
mat_dir = fullfile(out_root, 'matlab');
if ~isfolder(mat_dir), mkdir(mat_dir); end

itm_dir = fileparts(which('itm_p2p_rev1'));
assert(~isempty(itm_dir), 'Add matlab_itm to the MATLAB path first.');
% Commit without system(), which hung MATLAB on the Mac: a COMMIT file
% beside the code (written when matlab_itm is copied without .git), else
% MATLAB's own gitrepo.
commit = 'unknown';
if isfile(fullfile(itm_dir, 'COMMIT'))
    commit = strtrim(fileread(fullfile(itm_dir, 'COMMIT')));
else
    try
        r = gitrepo(itm_dir);
        commit = char(r.LastCommit.ID);
        commit = commit(1:7);
    catch
    end
end
header = sprintf('# matlab_itm=%s release=%s', commit, version('-release'));
if ~strcmp(commit, 'a59880a')
    warning('export:commit', 'matlab_itm is at %s, not the pinned a59880a.', commit);
end

rel_grid = [0.1 1 10 50 90 99 99.9];
conf_grid = [10 50 90];

%% 1. Core: every reference case, TLS inputs (S4, RT-07)
rows = {};
for name = ["rand", "edge", "branch"]
    C = readmatrix(fullfile(ref_dir, name + "_cases.csv"));
    P = read_pfls(fullfile(ref_dir, name + "_pfls.csv"));
    for k = 1:size(C, 1)
        c = C(k, :);
        A = NaN;
        try
            A = itm_p2p_rev1(c(1), c(2), P{c(13) + 1}, c(5), c(10), 'confidence', c(12), ...
                'location', c(11), 'climate', c(3), 'N_0', c(4), 'polarization', c(6), ...
                'epsilon', c(7), 'sigma', c(8), 'mdvar', c(9), 'validity', 'off');
        catch
        end
        rows(end + 1, :) = {char(name), k - 1, A}; %#ok<AGROW>
    end
end
C = readmatrix(fullfile(ref_dir, 'area_cases.csv'));
for k = 1:size(C, 1)
    c = C(k, :);
    A = NaN;
    try
        A = itm_area_rev1(c(1), c(2), c(5), c(6), c(9), c(14), 'tx_siting', c(3), ...
            'rx_siting', c(4), 'confidence', c(16), 'location', c(15), 'climate', c(7), ...
            'N_0', c(8), 'polarization', c(10), 'epsilon', c(11), 'sigma', c(12), ...
            'mdvar', c(13), 'validity', 'off');
    catch
    end
    rows(end + 1, :) = {'area', k - 1, A}; %#ok<AGROW>
end
write_rows(fullfile(mat_dir, 'core_cases.csv'), header, 'set,case,A_db', rows, '%s,%d,%.17g');

%% 2. Core grid: first 50 successful rand cases x reliability x confidence (S4)
C = readmatrix(fullfile(ref_dir, 'rand_cases.csv'));
E = readmatrix(fullfile(ref_dir, 'rand_expected.csv'));
P = read_pfls(fullfile(ref_dir, 'rand_pfls.csv'));
ok = find(E(:, 2) < 1000, 50);
rows = {};
for k = ok'
    c = C(k, :);
    A = itm_p2p_rev1(c(1), c(2), P{c(13) + 1}, c(5), rel_grid(:), 'confidence', conf_grid, ...
        'climate', c(3), 'N_0', c(4), 'polarization', c(6), 'epsilon', c(7), 'sigma', c(8), ...
        'mdvar', c(9), 'validity', 'off');
    for i = 1:numel(rel_grid)
        for j = 1:numel(conf_grid)
            rows(end + 1, :) = {k - 1, rel_grid(i), conf_grid(j), A(i, j)}; %#ok<AGROW>
        end
    end
end
write_rows(fullfile(mat_dir, 'core_grid.csv'), header, 'case,reliability,confidence,A_db', rows, ...
    '%d,%.17g,%.17g,%.17g');

%% 3. Profiles (S6)
rx = [38.8895, -77.0353];
links3 = [38.8895 -77.0353 39.0458 -76.6413; 38.90 -77.03 39.0458 -76.6413; 39.20 -76.70 38.8895 -77.0353];
rows = {};
tiles = strings(0, 1);
for k = 1:size(links3, 1)
    [~, info] = itm_terrain_profile_rev1(links3(k, 1), links3(k, 2), links3(k, 3), links3(k, 4));
    tiles = [tiles; string(info.tiles(:))]; %#ok<AGROW>
    for i = 1:numel(info.lat_deg)
        rows(end + 1, :) = {k - 1, i - 1, info.lat_deg(i), info.lon_deg(i)}; %#ok<AGROW>
    end
end
write_rows(fullfile(mat_dir, 'profile_points.csv'), header, 'link,point,lat_deg,lon_deg', rows, ...
    '%d,%d,%.17g,%.17g');
[pfl, info] = itm_terrain_profile_rev1(38.8895, -77.0353, 39.0458, -76.6413);
rows = num2cell([(0:numel(info.lat_deg) - 1)', info.lat_deg, info.lon_deg, pfl(3:end), double(info.source_code)]);
write_rows(fullfile(mat_dir, 'profile_dc_baltimore.csv'), ...
    sprintf('%s spacing_m=%.17g', header, pfl(2)), 'point,lat_deg,lon_deg,elevation_m,source_code', ...
    rows, '%d,%.17g,%.17g,%.17g,%d');

%% 4. End-to-end links (S7)
links = zeros(0, 7);      % tx lat lon h, rx lat lon h ; frequency below
freqs = zeros(0, 1);
labels = strings(0, 1);
fl = fullfile(out_root, 'links', 'fidelity_links.csv');
if isfile(fl)
    T = readtable(fl, 'CommentStyle', '#');
    for k = 1:height(T)
        links(end + 1, :) = [T.tx_lat(k) T.tx_lon(k) T.tx_h_m(k) T.rx_lat(k) T.rx_lon(k) T.rx_h_m(k) 0]; %#ok<AGROW>
        freqs(end + 1, 1) = T.f_mhz(k); %#ok<AGROW>
        labels(end + 1, 1) = "fidelity:" + string(T.name(k)); %#ok<AGROW>
    end
else
    warning('export:links', 'No %s: the five fidelity links are skipped (RT-01).', fl);
end
links(end + 1, :) = [38.8895 -77.0353 30 39.0458 -76.6413 10 0];
freqs(end + 1, 1) = 2700;
labels(end + 1, 1) = "readme";
g = -0.3:0.04:0.3;
[dla, dlo] = meshgrid(g, g);
tx = [rx(1) + dla(:), rx(2) + dlo(:), repmat(30, numel(dla), 1)];
d_km = distance(rx(1), rx(2), tx(:, 1), tx(:, 2), wgs84Ellipsoid('km'));
tx = tx(d_km > 1, :);
tx = tx(1:250, :);
for k = 1:250
    links(end + 1, :) = [tx(k, :) rx 10 0]; %#ok<AGROW>
    freqs(end + 1, 1) = 2700; %#ok<AGROW>
    labels(end + 1, 1) = "grid250:" + (k - 1); %#ok<AGROW>
end
rows = {};
for k = 1:size(links, 1)
    [L, info] = itm_pathloss_rev1(links(k, 1:3), links(k, 4:6), freqs(k), rel_grid);
    if isfield(info, 'profile') && isfield(info.profile, 'tiles')
        tiles = [tiles; string(info.profile.tiles(:))]; %#ok<AGROW>
    end
    for i = 1:numel(rel_grid)
        rows(end + 1, :) = {char(labels(k)), links(k, 1), links(k, 2), links(k, 3), links(k, 4), ...
            links(k, 5), links(k, 6), freqs(k), rel_grid(i), L(i)}; %#ok<AGROW>
    end
end
write_rows(fullfile(mat_dir, 'links.csv'), header, ...
    'label,tx_lat,tx_lon,tx_h_m,rx_lat,rx_lon,rx_h_m,f_mhz,reliability,A_db', rows, ...
    '%s,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g,%.17g');

%% 5. Tile hashes
tiles = unique(tiles(tiles ~= ""));
fid = fopen(fullfile(out_root, 'links', 'tiles.sha256'), 'w');
fprintf(fid, '%s\n', header);
for k = 1:numel(tiles)
    [~, n, e] = fileparts(tiles(k));
    fprintf(fid, '%s  %s\n', sha256_file(tiles(k)), n + e);
end
fclose(fid);
fprintf('S0b fixtures written to %s\n', out_root);
end

function P = read_pfls(path)
lines = splitlines(strtrim(fileread(path)));
P = cell(numel(lines), 1);
for k = 1:numel(lines)
    v = str2double(split(strip(lines{k}, 'right', ','), ','));
    P{k} = v(~isnan(v));
end
end

function write_rows(path, header, cols, rows, fmt)
fid = fopen(path, 'w');
fprintf(fid, '%s\n%s\n', header, cols);
for k = 1:size(rows, 1)
    fprintf(fid, [fmt '\n'], rows{k, :});
end
fclose(fid);
end

function h = sha256_file(path)
md = java.security.MessageDigest.getInstance('SHA-256');
fid = fopen(path, 'r');
bytes = fread(fid, Inf, '*uint8');
fclose(fid);
md.update(bytes);
d = typecast(md.digest(), 'uint8');
h = lower(reshape(dec2hex(d, 2)', 1, []));
end
