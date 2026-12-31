#!/usr/bin/env python3
"""Fingerprint external OpenUSD inputs for Nift v4.25 task cache keys."""
from __future__ import annotations
import hashlib, json, os, subprocess
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def sha_file(p: Path):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''): h.update(chunk)
    return h.hexdigest()

def tree(root: Path, patterns=None, exclude_dirs=('.git', '__pycache__', 'doxy_xml', 'include')):
    out = {}
    if not root.exists(): return out
    for p in sorted(root.rglob('*')):
        if not p.is_file(): continue
        rel = p.relative_to(root).as_posix()
        if any(part in exclude_dirs for part in Path(rel).parts): continue
        if patterns and not any(p.match(x) for x in patterns): continue
        out[rel] = [p.stat().st_size, sha_file(p)]
    return out

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    return {'command': cmd, 'returncode': p.returncode, 'output': (p.stdout + p.stderr).strip()[:4000]}

def main():
    docs = Path(os.environ.get('OPENUSD_DOCS_ROOT', '/data/upstream/OpenUSD/docs'))
    api = Path(os.environ.get('OPENUSD_API_JSON', '/data/work/api/openusd-r5'))
    py = os.environ.get('OPENUSD_PYTHON', '/data/venvs/usd/bin/python')
    manifest = {
        'schema': 'openusd-external-inputs-v1',
        'docs_root': {'path': str(docs), 'files': tree(docs)},
        'api_json': {'path': str(api), 'files': tree(api)},
        'toolchains': [run([py, '--version']), run([py, '-c', 'import docutils, bs4, lxml, markdown; print(docutils.__version__, lxml.__version__)'])],
        'env': {k: os.environ.get(k, '') for k in ('OPENUSD_API_JOBS',)},
    }
    data = json.dumps(manifest, sort_keys=True, separators=(',', ':')).encode()
    target = ROOT / '.task-inputs.json'
    if target.exists() and target.read_bytes() == data:
        print(json.dumps({'changed': False, 'bytes': len(data)}))
    else:
        tmp = target.with_suffix('.tmp'); tmp.write_bytes(data); os.replace(tmp, target)
        print(json.dumps({'changed': True, 'bytes': len(data)}))
if __name__ == '__main__':
    main()
