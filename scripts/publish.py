#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, re, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
NIFT = '/root/bin/nift' if Path('/root/bin/nift').exists() else '/home/nick/.local/bin/nift'
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--source-root'); ap.add_argument('--api-json'); ap.add_argument('--nift', default=NIFT); ap.add_argument('--all', action='store_true'); ap.add_argument('--stage', default='all'); ap.add_argument('--api-jobs', type=int, default=None)
    a = ap.parse_args(); t0 = time.perf_counter()
    import prepare2
    prep = prepare2.prepare(a.source_root, a.api_json, a.stage, api_jobs=a.api_jobs)
    p = subprocess.run([a.nift, 'build'] + (['--all'] if a.all else []), cwd=ROOT, text=True, capture_output=True)
    if p.returncode != 0:
        sys.stderr.write(p.stdout + p.stderr); raise SystemExit(p.returncode)
    m = re.search(r'📦 (\d+) files? (?:re)?built', p.stdout)
    print(json.dumps({'ok': True, 'prep': prep, 'rebuilt': int(m.group(1)) if m else 0, 'seconds': round(time.perf_counter()-t0, 3)}))
if __name__ == '__main__': main()
