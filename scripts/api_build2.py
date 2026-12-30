#!/usr/bin/env python3
"""Incremental normalised-API-JSON -> Nift route contexts (Round 2).

Only changed compounds are read/normalised; index metadata is cached; index
pages and tracked list are written only when their content changes.
"""
from __future__ import annotations
import argparse, json, os, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r2lib import read_json, write_json_if_changed, write_text_if_changed, sha256_file

ROOT = Path(__file__).resolve().parents[1]

def plain_brief(s):
    return ' '.join(re.sub(r'<[^>]+>', ' ', s or '').split())[:240]

def normalize(data, prefix, label):
    data = dict(data)
    data['api_prefix'] = prefix; data['label'] = label
    for key, default in [('title', data.get('name','')), ('brief',''), ('detail',''), ('includes',[]), ('bases',[]), ('derived',[]), ('inner',[]), ('templateparams',[]), ('sections',[]), ('source_href','')]:
        data.setdefault(key, default)
    for sec in data.get('sections',[]):
        sec.setdefault('kind',''); sec.setdefault('header',''); sec.setdefault('description',''); sec.setdefault('members',[])
        for m in sec.get('members',[]):
            for k, dv in [('id',''),('alias_id',''),('kind',''),('name',''),('qualifiedname',''),('type',''),('definition',''),('argsstring',''),('signature',''),('brief',''),('detail',''),('params',[]),('return_doc',''),('enumvalues',[]),('attrs',{}),('location',{}),('source_href',''),('initializer','')]:
                m.setdefault(k, dv)
            for pp in m.get('params',[]):
                for k in ('type','name','default','dir'): pp.setdefault(k,'')
            for e in m.get('enumvalues',[]):
                for k in ('alias_id','name','value','brief','detail'): e.setdefault(k,'')
    for k in ('bases','derived','inner','includes'):
        for x in data.get(k,[]):
            for kk in ('href','name','file','kind','prot','virt','local','refid'): x.setdefault(kk,'')
    for t in data.get('templateparams',[]):
        for k in ('type','name','default'): t.setdefault(k,'')
    data.setdefault('location',{})
    raw = json.dumps(data, ensure_ascii=False, separators=(',',':')).replace('indexpage.html', 'index.html')
    return data, raw

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--api-json', required=True)
    ap.add_argument('--prefix', default='docs/api')
    ap.add_argument('--label', default='MaterialX')
    ap.add_argument('--tracked-out', default=str(ROOT/'generated'/'api-tracked.json'))
    ap.add_argument('--manifest', default=str(ROOT/'generated'/'api-build-manifest.json'))
    args = ap.parse_args()
    t0 = time.perf_counter(); src = Path(args.api_json); prefix = args.prefix.strip('/')
    idx = json.loads((src/'_index.json').read_text())['compounds']
    routes = ROOT/'generated'/'routes'/prefix
    old_manifest = read_json(args.manifest, {}) or {}
    impl_hash = sha256_file(__file__)
    if old_manifest.get('impl_hash') != impl_hash or old_manifest.get('api_json') != str(src.resolve()):
        old_manifest = {'cache': {}}
    cache = old_manifest.get('cache', {})
    new_cache = {}; tracked = []; changed = 0; unchanged = 0; read_count = 0; changed_routes = []
    current_cids = set(idx)
    # 1) compound route contexts: read/normalise only changed source records
    for cid, meta in idx.items():
        sp = src/(cid + '.json'); st = sp.stat(); sig = [st.st_size, st.st_mtime_ns]
        ce = cache.get(cid)
        if ce and ce.get('sig') == sig and ce.get('routes_exist') and (routes/(('index' if cid=='indexpage' else cid)+'.json')).exists():
            new_cache[cid] = ce; unchanged += 1
            tracked.append({'name': f'{prefix}/{"index" if cid=="indexpage" else cid}', 'title': ce.get('name') or cid, 'template': 'templates/api-compound.html'})
            continue
        data_src = json.loads(sp.read_text(encoding='utf-8'))
        data, raw = normalize(data_src, prefix, args.label)
        read_count += 1
        route_id = 'index' if cid == 'indexpage' else cid
        wrote = write_text_if_changed(routes/(route_id + '.json'), raw)
        if wrote:
            changed += 1; changed_routes.append(f'{prefix}/{route_id}')
        else: unchanged += 1
        bases = [b.get('name','') for b in data.get('bases',[]) if isinstance(b, dict)]
        new_cache[cid] = {'sig': sig, 'kind': meta.get('kind', data.get('kind','')), 'name': meta.get('name', data.get('name','')),
                          'brief': plain_brief(data.get('brief','')), 'bases': bases, 'routes_exist': True}
        tracked.append({'name': f'{prefix}/{route_id}', 'title': meta.get('name') or cid, 'template': 'templates/api-compound.html'})
    # remove stale compound routes
    for cid in list(cache):
        if cid not in current_cids:
            rid = 'index' if cid=='indexpage' else cid
            p = routes/(rid+'.json')
            try:
                p.unlink(); changed_routes.append(f'{prefix}/{rid}')
            except FileNotFoundError: pass
            pub = ROOT/'public'/prefix/(rid+'.html')
            try: pub.unlink()
            except FileNotFoundError: pass
    # 2) index contexts from cached metadata
    def item(cid, meta):
        ce = new_cache.get(cid, {})
        return {'name': ce.get('name', meta.get('name','')), 'href': cid + '.html', 'kind': meta.get('kind',''), 'brief': ce.get('brief','')}
    classes = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] in ('class','struct','union')], key=lambda x: x['name'].lower())
    namespaces = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'namespace'], key=lambda x: x['name'].lower())
    files = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'file'], key=lambda x: x['name'].lower())
    dirs = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'dir'], key=lambda x: x['name'].lower())
    groups = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'group'], key=lambda x: x['name'].lower())
    pages = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'page' and cid != 'indexpage'], key=lambda x: x['name'].lower())
    index_written = 0
    def write_idx(name, title, index_type, items, extra=None):
        nonlocal index_written
        rec = {'index_type': index_type, 'title': title, 'items': items, 'api_prefix': prefix, 'label': args.label}
        if extra: rec.update(extra)
        if write_json_if_changed(routes/(name + '.json'), rec, compact=True):
            index_written += 1; changed_routes.append(f'{prefix}/{name}')
        tracked.append({'name': f'{prefix}/{name}', 'title': title, 'template': 'templates/api-index.html'})
    write_idx('annotated', 'Class List', 'annotated', classes)
    letters = {}
    for it in classes:
        ch = it['name'][:1].upper()
        if not ch.isalpha(): ch = '_'
        letters.setdefault(ch, []).append(it)
    write_idx('classes', 'Class Index', 'classes', [{'letter': k, 'items': letters[k]} for k in sorted(letters)])
    write_idx('namespaces', 'Namespace List', 'namespaces', namespaces)
    write_idx('files', 'File List', 'files', files + dirs)
    write_idx('modules', 'Module List', 'modules', groups)
    write_idx('pages', 'Related Pages', 'pages', pages)
    cids = {m['name']: cid for cid, m in idx.items() if m['kind'] in ('class','struct','union')}
    children = {n: [] for n in cids}; roots = []
    for cid, m in idx.items():
        if m['kind'] not in ('class','struct','union'): continue
        name = m['name']; ce = new_cache.get(cid, {})
        based = [b for b in ce.get('bases', []) if b in cids]
        if based:
            for b in based[:1]: children[b].append(name)
        else: roots.append(name)
    flat = []
    def walk(n, depth):
        flat.append({'name': n, 'href': cids[n] + '.html', 'depth': depth})
        for ch in sorted(children.get(n, []), key=lambda x: x.lower()): walk(ch, depth + 1)
    for r in sorted(set(roots), key=lambda x: x.lower()): walk(r, 0)
    write_idx('hierarchy', 'Class Hierarchy', 'hierarchy', flat)
    write_idx('inherits', 'Class Hierarchy', 'hierarchy', flat)
    write_json_if_changed(Path(args.tracked_out), tracked)
    write_json_if_changed(args.manifest, {'impl_hash': impl_hash, 'api_json': str(src.resolve()), 'cache': new_cache})
    print(json.dumps({'api_pages': len(tracked), 'compounds': len(idx), 'prefix': prefix, 'changed': changed, 'unchanged': unchanged, 'index_written': index_written, 'read': read_count, 'changed_routes': changed_routes, 'seconds': round(time.perf_counter()-t0, 3)}))

if __name__ == '__main__': main()
