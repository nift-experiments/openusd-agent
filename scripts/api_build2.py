#!/usr/bin/env python3
"""Incremental normalised-API-JSON -> Nift route/page contexts (Round 3).

Only changed compounds are read/normalised; source stats and metadata are
cached in a pickle; index pages and tracked list are rebuilt only when API
metadata changes; HTML bodies are pre-rendered for the thin Nift shell.
"""
from __future__ import annotations
import argparse, json, os, pickle, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r2lib import read_json, write_json_if_changed, write_text_if_changed, sha256_file, sha256_bytes
from api_render import render_main, render_main_faithful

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


def struct_sig(data):
    ids = []
    for sec in data.get('sections', []):
        for m in sec.get('members', []):
            ids.append([m.get('id',''), m.get('alias_id',''), m.get('name',''), m.get('kind','')])
            for e in m.get('enumvalues', []):
                ids.append(['enum', e.get('alias_id',''), e.get('name','')])
    return sha256_bytes(json.dumps({'name': data.get('name',''), 'kind': data.get('kind',''), 'bases': [b.get('name','') for b in data.get('bases',[])], 'members': ids}, ensure_ascii=False, separators=(',',':')).encode())



_PAR_BUILD = {}

def _par_build_one(cid):
    src, prefix, label, routes, pages, renderer, sigs = (_PAR_BUILD[k] for k in ('src','prefix','label','routes','pages','renderer','sig'))
    sv = sigs.get(cid)
    route_id = 'index' if cid == 'indexpage' else cid
    data_src = json.loads((src/(cid + '.json')).read_text(encoding='utf-8'))
    data, raw = normalize(data_src, prefix, label)
    wrote = write_text_if_changed(routes/(route_id + '.json'), raw)
    page_json = {'name': data.get('name',''), 'kind': data.get('kind',''), 'location': data.get('location',{}) or {}, 'label': label, 'html': renderer(data)}
    write_json_if_changed(pages/(route_id + '.json'), page_json, compact=True)
    bases = [b.get('name','') for b in data.get('bases',[]) if isinstance(b, dict)]
    return {'cid':cid,'route_id':route_id,'wrote':wrote,'name':data.get('name',''),'kind':data.get('kind',''),'brief':plain_brief(data.get('brief','')),'bases':bases,'ss':struct_sig(data),'sv':sv or []}

def build(api_json, prefix='docs/api', label='MaterialX', tracked_out=None, manifest=None, sig=None, jobs=None):
    t0 = time.perf_counter(); src = Path(api_json); prefix = prefix.strip('/')
    idx = json.loads((src/'_index.json').read_text())['compounds']
    routes = ROOT/'generated'/'routes'/prefix
    pages = ROOT/'generated'/'api-pages'/prefix
    pages.mkdir(parents=True, exist_ok=True)
    mode = json.loads((ROOT/'mode.json').read_text()).get('mode','agent') if (ROOT/'mode.json').exists() else 'agent'
    renderer = render_main_faithful if mode == 'faithful' else render_main
    tracked_out = Path(tracked_out or ROOT/'generated'/'api-tracked.json')
    manifest = Path(manifest or ROOT/'generated'/'api-build-cache.pkl')
    old_manifest = {}
    if manifest.exists():
        try:
            if manifest.suffix == '.pkl': old_manifest = pickle.loads(manifest.read_bytes()) or {}
            else: old_manifest = read_json(manifest, {}) or {}
        except Exception: old_manifest = {}
    impl_hash = sha256_file(__file__)
    if old_manifest.get('impl_hash') != impl_hash or old_manifest.get('api_json') != str(src.resolve()):
        old_manifest = {'cache': {}}
    cache = old_manifest.get('cache', {})
    if sig is None:
        sig = {}
        with os.scandir(src) as it:
            for e in it:
                if e.name.endswith('.json') and e.is_file():
                    st = e.stat(); sig[e.name] = [st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    new_cache = {}; tracked = []; changed = 0; unchanged = 0; read_count = 0; changed_routes = []
    meta_changed = False; structural = False
    current_cids = set(idx)
    pending = []
    for cid, meta in idx.items():
        route_id = 'index' if cid == 'indexpage' else cid
        sv = sig.get(cid + '.json')
        ce = cache.get(cid)
        if ce and sv is not None and ce.get('sig') == sv and ce.get('routes_exist') and (routes/(route_id+'.json')).exists() and (pages/(route_id+'.json')).exists():
            new_cache[cid] = ce; unchanged += 1
            tracked.append({'name': f'{prefix}/{route_id}', 'title': ce.get('name') or cid, 'template': 'templates/api-compound.html'})
        else:
            pending.append((cid, meta, sv))
    results = []
    if jobs is None:
        jobs = int(os.environ.get('OPENUSD_API_JOBS', str(min(4, os.cpu_count() or 1))))
    jobs = max(1, int(jobs))
    if len(pending) > 16 and jobs > 1:
        global _PAR_BUILD
        _PAR_BUILD = {'src':src,'prefix':prefix,'label':label,'routes':routes,'pages':pages,'renderer':renderer,'sig':dict((cid,sv) for cid,meta,sv in pending)}
        import multiprocessing as mp
        with mp.get_context('fork').Pool(processes=min(jobs,len(pending)), maxtasksperchild=200) as pool:
            for rr in pool.imap_unordered(_par_build_one, [cid for cid,meta,sv in pending], chunksize=8):
                results.append(rr)
            pending_order = {cid: i for i, (cid, _meta, _sv) in enumerate(pending)}
            results.sort(key=lambda rr: pending_order.get(rr['cid'], 0))
    else:
        for cid, meta, sv in pending:
            route_id = 'index' if cid == 'indexpage' else cid
            data_src = json.loads((src/(cid + '.json')).read_text(encoding='utf-8'))
            data, raw = normalize(data_src, prefix, label)
            wrote = write_text_if_changed(routes/(route_id + '.json'), raw)
            page_json = {'name': data.get('name',''), 'kind': data.get('kind',''), 'location': data.get('location',{}) or {}, 'label': label, 'html': renderer(data)}
            write_json_if_changed(pages/(route_id + '.json'), page_json, compact=True)
            bases = [b.get('name','') for b in data.get('bases',[]) if isinstance(b, dict)]
            results.append({'cid':cid,'route_id':route_id,'wrote':wrote,'name':data.get('name',''),'kind':data.get('kind',''),'brief':plain_brief(data.get('brief','')),'bases':bases,'ss':struct_sig(data),'sv':sv or []})
    for r in results:
        cid=r['cid']; route_id=r['route_id']; ce=cache.get(cid)
        read_count += 1
        if r['wrote']:
            changed += 1; changed_routes.append(f'{prefix}/{route_id}')
        else: unchanged += 1
        bases=r['bases']; ss=r['ss']; name=r['name']; kind=r['kind']; brief=r['brief']
        if ce is None or ce.get('struct_sig') != ss: structural = True
        if (ce is None or ce.get('name') != name or ce.get('kind') != kind or ce.get('brief') != brief or ce.get('bases') != bases): meta_changed = True
        new_cache[cid] = {'sig': r['sv'], 'kind': kind, 'name': name, 'brief': brief, 'bases': bases, 'routes_exist': True, 'struct_sig': ss}
        tracked.append({'name': f'{prefix}/{route_id}', 'title': name or cid, 'template': 'templates/api-compound.html'})
    for cid in list(cache):
        if cid not in current_cids:
            rid = 'index' if cid=='indexpage' else cid
            p = routes/(rid+'.json')
            try:
                p.unlink(); changed_routes.append(f'{prefix}/{rid}')
            except FileNotFoundError: pass
            for extra in (pages, ROOT/'public'/prefix):
                try: (extra/(rid+('.json' if extra is pages else '.html'))).unlink()
                except FileNotFoundError: pass
            structural = True; meta_changed = True
    if not all((routes/(n+'.json')).exists() for n in ('annotated','classes','namespaces','files','modules','pages','hierarchy','inherits')):
        meta_changed = True
    index_written = 0
    if meta_changed:
        def item(cid, meta):
            ce = new_cache.get(cid, {})
            return {'name': ce.get('name', meta.get('name','')), 'href': cid + '.html', 'kind': meta.get('kind',''), 'brief': ce.get('brief','')}
        classes = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] in ('class','struct','union')], key=lambda x: x['name'].lower())
        namespaces = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'namespace'], key=lambda x: x['name'].lower())
        files = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'file'], key=lambda x: x['name'].lower())
        dirs = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'dir'], key=lambda x: x['name'].lower())
        groups = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'group'], key=lambda x: x['name'].lower())
        pages_l = sorted([item(cid, m) for cid, m in idx.items() if m['kind'] == 'page' and cid != 'indexpage'], key=lambda x: x['name'].lower())
        def write_idx(name, title, index_type, items, extra=None):
            nonlocal index_written
            rec = {'index_type': index_type, 'title': title, 'items': items, 'api_prefix': prefix, 'label': label}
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
        write_idx('pages', 'Related Pages', 'pages', pages_l)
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
        write_json_if_changed(tracked_out, tracked)
        write_json_if_changed(ROOT/'generated'/'api-build-manifest.json', {'impl_hash': impl_hash, 'api_json': str(src.resolve()), 'cache': new_cache})
    cache_obj = {'impl_hash': impl_hash, 'api_json': str(src.resolve()), 'cache': new_cache}
    if manifest.suffix == '.pkl':
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_bytes(pickle.dumps(cache_obj, protocol=4))
    else:
        write_json_if_changed(manifest, cache_obj)
    return {'api_pages': len(tracked) if meta_changed else len(idx) + 8, 'compounds': len(idx), 'prefix': prefix,
            'changed': changed, 'unchanged': unchanged, 'index_written': index_written, 'read': read_count,
            'changed_routes': changed_routes, 'structural': structural, 'meta_changed': meta_changed,
            'tracked_changed': meta_changed, 'seconds': round(time.perf_counter()-t0, 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--api-json', required=True)
    ap.add_argument('--prefix', default='docs/api')
    ap.add_argument('--label', default='MaterialX')
    ap.add_argument('--tracked-out', default=str(ROOT/'generated'/'api-tracked.json'))
    ap.add_argument('--manifest', default=str(ROOT/'generated'/'api-build-cache.pkl'))
    ap.add_argument('--jobs', type=int, default=None)
    args = ap.parse_args()
    print(json.dumps(build(args.api_json, args.prefix, args.label, args.tracked_out, args.manifest, jobs=args.jobs)))


if __name__ == '__main__': main()
