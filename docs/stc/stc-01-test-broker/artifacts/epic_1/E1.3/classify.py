"""Run on Hermes (read-only): python3 -I classify.py > empty_guest_runs.tsv
Takes the first 170 codex door result files with host=local and an empty guests map (by start time) and gives each a cause."""
import glob, json, os, re
rows = sorted((json.load(open(f)) for f in glob.glob(os.path.expanduser('~/.local/state/codex-run-tests/results/*.json'))), key=lambda r: r['start'])
empty = [r for r in rows if r['host'] == 'local' and not r['guests']][:170]
def cause(c):
    if c.strip() == 'true': return 'probe'
    if re.search(r'ui-smoke|run_with_keyring|dbus-run-session', c): return 'smoke-no-display'
    if re.search(r'pcg_import|PCG_|scratch_dump|CODEX_PACK_A_DIR|packs-full|codex-pack|formula-sheet|codex-ingest|_census|census|MULTICLASS_MEMBERS_OUT|CODEX_REPO_ROOT|verify\.sh --release|slow_tier|pack_a_|packs::character|real_pull_of_a_private_pack|packaged_resources', c): return 'local-only-input'
    return 'forced-no-named-input'
print('start\tpackage\texit\tcause\ttree\tcommand')
for r in empty:
    c = ' '.join(r['command']); t = os.path.basename(r['tree'])
    pk = re.match(r'(stc4\d)', t); pk = pk.group(1) if pk else 'other'
    print('\t'.join([r['start'], pk, str(r['exit']), cause(c), t, re.sub(r'\s+', ' ', c)[:110].replace('\t', ' ')]))
