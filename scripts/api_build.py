#!/usr/bin/env python3
"""Turn Doxygen-normalised JSON into Nift API route contexts and tracked pages."""
from __future__ import annotations
import argparse, json, os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def write_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            if path.read_text(encoding='utf-8') == text: return
        except OSError: pass
    tmp = path.with_name(path.name + '.tmp'); tmp.write_text(text, encoding='utf-8'); os.replace(tmp, path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--api-json', required=True)
    ap.add_argument('--prefix', default='docs/api')
    ap.add_argument('--label', default='MaterialX')
    ap.add_argument('--tracked-out', default=str(ROOT/'generated'/'api-tracked.json'))
    args = ap.parse_args()
    src = Path(args.api_json); prefix = args.prefix.strip('/')
    idx = json.loads((src/'_index.json').read_text())['compounds']
    routes = ROOT/'generated'/'routes'/prefix
    tracked = []
    # compound pages
    for cid, meta in idx.items():
        data = json.loads((src/(cid + '.json')).read_text())
        data['api_prefix'] = prefix
        data['label'] = args.label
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
        route_id = 'index' if cid == 'indexpage' else cid
        # normalise references to Doxygen's main page compound id
        raw = json.dumps(data, ensure_ascii=False, separators=(',',':')).replace('indexpage.html', 'index.html')
        write_text(routes/(route_id + '.json'), raw)
        tracked.append({'name': f'{prefix}/{route_id}', 'title': data.get('name') or cid, 'template': 'templates/api-compound.html'})
    # index pages
    def item(cid, meta):
        d = {'name': meta.get('name',''), 'href': cid + '.html', 'kind': meta.get('kind',''), 'brief': ''}
        try:
            rec = json.loads((src/(cid+'.json')).read_text())
            import re
            b = re.sub(r'<[^>]+>', ' ', rec.get('brief',''))
            d['brief'] = ' '.join(b.split())[:240]
        except Exception: pass
        return d
    classes = sorted([item(cid, m) for cid,m in idx.items() if m['kind'] in ('class','struct','union')], key=lambda x: x['name'].lower())
    namespaces = sorted([item(cid, m) for cid,m in idx.items() if m['kind']=='namespace'], key=lambda x: x['name'].lower())
    files = sorted([item(cid, m) for cid,m in idx.items() if m['kind']=='file'], key=lambda x: x['name'].lower())
    dirs = sorted([item(cid, m) for cid,m in idx.items() if m['kind']=='dir'], key=lambda x: x['name'].lower())
    groups = sorted([item(cid, m) for cid,m in idx.items() if m['kind']=='group'], key=lambda x: x['name'].lower())
    pages = sorted([item(cid, m) for cid,m in idx.items() if m['kind']=='page' and cid!='indexpage'], key=lambda x: x['name'].lower())
    def write_idx(name, title,index_type, items, extra=None):
        rec = {'index_type': index_type, 'title': title, 'items': items, 'api_prefix': prefix, 'label': args.label}
        if extra: rec.update(extra)
        write_text(routes/(name + '.json'), json.dumps(rec, ensure_ascii=False, separators=(',',':')))
        tracked.append({'name': f'{prefix}/{name}', 'title': title, 'template': 'templates/api-index.html'})
    write_idx('annotated', 'Class List', 'annotated', classes)
    # alphabetical class index
    letters = {}
    for it in classes:
        ch = it['name'][:1].upper()
        if not ch.isalpha(): ch = '_'
        letters.setdefault(ch, []).append(it)
    write_idx('classes', 'Class Index', 'classes', [{'letter':k,'items':letters[k]} for k in sorted(letters)])
    write_idx('namespaces', 'Namespace List', 'namespaces', namespaces)
    write_idx('files', 'File List', 'files', files + dirs)
    write_idx('modules', 'Module List', 'modules', groups)
    write_idx('pages', 'Related Pages', 'pages', pages)
    # hierarchy: flattened preorder inheritance forest
    cids = {m['name']: cid for cid,m in idx.items() if m['kind'] in ('class','struct','union')}
    children = {n: [] for n in cids}
    roots = []
    for cid,m in idx.items():
        if m['kind'] not in ('class','struct','union'): continue
        rec = json.loads((src/(cid+'.json')).read_text())
        name = m['name']
        based = [b['name'] for b in rec.get('bases',[]) if b['name'] in cids]
        if based:
            for b in based[:1]: children[b].append(name)
        else: roots.append(name)
    flat = []
    def walk(n, depth):
        flat.append({'name': n, 'href': cids[n]+'.html', 'depth': depth})
        for ch in sorted(children.get(n,[]), key=lambda x:x.lower()): walk(ch, depth+1)
    for r in sorted(set(roots), key=lambda x:x.lower()): walk(r, 0)
    write_idx('hierarchy', 'Class Hierarchy', 'hierarchy', flat)
    write_idx('inherits', 'Class Hierarchy', 'hierarchy', flat)
    write_text(Path(args.tracked_out), json.dumps(tracked, indent=1))
    print(json.dumps({'api_pages': len(tracked), 'compounds': len(idx), 'prefix': prefix}))
if __name__ == '__main__': main()
