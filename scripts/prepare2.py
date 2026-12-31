#!/usr/bin/env python3
"""Source-native, dependency-aware OpenUSD preparation (Round 2).

Guides are rendered directly from pinned RST/MyST sources using docutils/
Markdown (no Sphinx). The C++ API uses retained normalized Doxygen XML JSON;
unchanged compounds, guide pages, images, routes and search entries are reused.
"""
from __future__ import annotations
import argparse, json, os, re, shutil, sys, time, pickle
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r2lib import read_json, write_json_if_changed, write_text_if_changed, write_bytes_if_changed, load_manifest, save_manifest, sha256_file, sha256_bytes

ROOT = Path(__file__).resolve().parents[1]
MODE = json.loads((ROOT/'mode.json').read_text()).get('mode','faithful') if (ROOT/'mode.json').exists() else 'faithful'
PUBLIC = ROOT/'public'; GEN = ROOT/'generated'
SITE = 'Universal Scene Description'; VERSION = '27.02'; API_PREFIX = 'api'
LINKS_VERSION = 1
TITLE_SUFFIX = ' — Universal Scene Description 27.02 documentation'
EXCLUDE = {'doxygen/architecture-guides/color_programmers_guide.md'}
IMG_DIR = '_images'

SS = []
def route_for(rel: Path) -> str:
    return rel.with_suffix('').as_posix()

def read_labels(root: Path, files):
    labels = {}
    for p in files:
        rel = p.relative_to(root)
        route = route_for(rel)
        txt = p.read_text(encoding='utf-8', errors='replace')
        for m in re.finditer(r'(?m)^\s*\.\.\s+_([^:\n]+):\s*$', txt):
            labels[m.group(1).strip()] = route
        for m in re.finditer(r'(?m)^\s*\(([^()\n]+)\)=\s*$', txt):
            labels[m.group(1).strip()] = route
    return labels

def guide_sources(root: Path):
    out = []
    for p in root.rglob('*'):
        if p.is_file() and p.suffix.lower() in ('.rst','.md'):
            rel = p.relative_to(root).as_posix()
            if rel in EXCLUDE: continue
            out.append(p)
    return sorted(out)

def static_assets():
    assets = []
    for rel in ['_static/pygments.css','_static/css/theme.css','_static/sphinx-design.min.css','_static/css/pxr_custom.css',
                '_static/jquery.js','_static/_sphinx_javascript_frameworks_compat.js','_static/documentation_options.js','_static/doctools.js',
                '_static/sphinx_highlight.js','_static/design-tabs.js','_static/js/versions.js','_static/js/theme.js']:
        assets.append(f'/_static/{rel[len("_static/"):]}')
    return assets

def sidebar_html(routes):
    items = []
    for route, title in routes:
        items.append(f'<li><a href="/{route}.html">{__import__("html").escape(title)}</a></li>')
    return '<nav class="wy-nav-side" aria-label="Documentation navigation"><div class="wy-side-scroll"><div class="wy-side-nav-search"><a href="/index.html" class="icon icon-home">Universal Scene Description</a></div><div class="wy-menu wy-menu-vertical" role="navigation"><ul>' + ''.join(items) + '</ul></div></div></nav>'

def head_assets_html():
    css = ['/_static/pygments.css','/_static/css/theme.css','/_static/sphinx-design.min.css','/_static/css/pxr_custom.css']
    return '\n'.join(f'<link rel="stylesheet" href="{u}">' for u in css)

def body_scripts_html():
    js = ['/_static/jquery.js','/_static/_sphinx_javascript_frameworks_compat.js','/_static/documentation_options.js','/_static/doctools.js','/_static/sphinx_highlight.js','/_static/design-tabs.js','/_static/js/versions.js','/_static/js/theme.js']
    return '\n'.join(f'<script src="{u}"></script>' for u in js)

def topnav_html():
    return '<nav class="wy-nav-top" aria-label="Mobile navigation"><span><a href="/index.html">Universal Scene Description</a></span></nav>'

def footer_html():
    return '<footer><hr><p>Universal Scene Description 27.02 · © Pixar Animation Studios · <a href="https://openusd.org/license">Terms of Use</a> · experimental Nift migration</p></footer>'

def convert_guides(source_root: Path, manifest: dict, routes_titles=None, render_all=False):
    t0 = time.perf_counter(); root = source_root
    files = guide_sources(root)
    prev = manifest.setdefault('guides', {})
    old_sig = prev.get('sig', {}); old_stats = prev.get('stats', {})
    # Cheap stat check first; hash only files whose stat changed.
    stats = {}; changed = []; sig = dict(old_sig)
    for p in files:
        rel = p.relative_to(root).as_posix(); st = p.stat(); stv = [st.st_size, st.st_mtime_ns]; stats[rel] = stv
        if old_stats.get(rel) != stv or rel not in old_sig:
            h = sha256_file(p)
            if old_sig.get(rel) != h:
                changed.append(p); sig[rel] = h
    first = not (GEN/'guide-tracked.json').exists() or not prev.get('sig')
    render_all = render_all or first
    if first: changed = list(files)
    cur_rel = {p.relative_to(root).as_posix() for p in files}
    sig = {k: v for k, v in sig.items() if k in cur_rel}
    old_files = set(prev.get('files', [])); new_files = set(sig.keys())
    deleted_rel = sorted(old_files - new_files)
    if not render_all and not changed and not deleted_rel and (GEN/'guide-tracked.json').exists():
        prev = manifest['guides']; prev['sig'] = sig; prev['stats'] = stats; prev['files'] = sorted(sig.keys())
        return {'guide_pages': len(files) + 2, 'rendered': 0, 'converted': 0, 'changed_routes': [], 'seconds': round(time.perf_counter()-t0, 3)}
    deleted_routes = []
    for rel in deleted_rel:
        route = route_for(Path(rel)); rf = GEN/'routes'/(route+'.json')
        if rf.exists():
            rf.unlink(); deleted_routes.append(route)
        out_html = PUBLIC/(route+'.html')
        if out_html.exists(): out_html.unlink()
    changed_route_set = {route_for(p.relative_to(root)) for p in changed}
    if render_all or changed or deleted_rel:
        if not render_all and prev.get('labels') is not None:
            drop = changed_route_set | set(deleted_routes)
            labels = {k: v for k, v in prev['labels'].items() if v not in drop}
            for p in changed:
                rel = p.relative_to(root); route = route_for(rel)
                txt = p.read_text(encoding='utf-8', errors='replace')
                for m in re.finditer(r'(?m)^\s*\.\.\s+_([^:\n]+):\s*$', txt):
                    labels[m.group(1).strip()] = route
                for m in re.finditer(r'(?m)^\s*\(([^()\n]+)\)=\s*$', txt):
                    labels[m.group(1).strip()] = route
        else:
            labels = read_labels(root, files)
        prev['labels'] = labels
    else:
        labels = prev.get('labels', {})
    # routes/title catalogue needed for sidebar; cached in manifest
    routes_meta = {k: v for k, v in (prev.get('routes_meta') or {}).items() if k not in set(deleted_routes)}
    for p in files:
        rel = p.relative_to(root); route = route_for(rel)
        if route in changed_route_set or route in routes_meta: continue
        rf = GEN/'routes'/(route+'.json')
        if rf.exists():
            existing = read_json(rf, {})
            routes_meta[route] = existing.get('title') or route
    # special generated routes
    specials = {
        'genindex': ('Index', '<h1>Index</h1><h2>E</h2><h2>L</h2><h2>P</h2><h2>R</h2><h2>U</h2>'),
        'search': ('Search', ''),
    }
    images_to_copy = []
    converted = []
    changed_routes = list(deleted_routes)
    for p in files:
        rel = p.relative_to(root); route = route_for(rel)
        if not render_all and p not in changed and (GEN/'routes'/(route+'.json')).exists():
            if route not in routes_meta:
                existing = read_json(GEN/'routes'/(route+'.json'), {})
                routes_meta[route] = existing.get('title') or route
            continue
        t1 = time.perf_counter()
        if 'r2doc' not in sys.modules:
            import r2doc as _r2doc; sys.modules['r2doc'] = _r2doc
        r2doc = sys.modules['r2doc']
        try:
            res = r2doc.convert_file(root, p, route_for, labels, icon='\uf0c1', image_root=IMG_DIR)
        except Exception as e:
            res = {'body': f'<p>Conversion error: {__import__("html").escape(str(e))}</p>', 'title': route, 'h1': route, 'headings': [], 'images': []}
        title = res['title']
        body = res['body']
        # First heading is h1; RST may render document title differently; ensure h1 exists
        soup = r2doc.BeautifulSoup(body, 'html.parser')
        h1 = soup.find('h1')
        desc = ''
        pp = soup.find('p')
        if pp: desc = re.sub(r'\s+',' ', pp.get_text(' ', strip=True))[:240]
        rec = {
            'name': route, 'url': '/' + route + '.html', 'title': title, 'document_title': title + TITLE_SUFFIX,
            'description': desc, 'canonical': 'https://openusd.org/release/' + rel.as_posix(),
            'body': body, 'has_math': ('class="math"' in body or 'math' in body and '\\(' in body),
            'site': SITE, 'version': VERSION,
        }
        if MODE == 'faithful':
            rec.update({'head_assets': head_assets_html(), 'sidebar': manifest.get('guides', {}).get('sidebar', ''), 'topnav': topnav_html(), 'breadcrumbs': '', 'footer': footer_html(), 'body_scripts': body_scripts_html()})
        if MODE == 'agent':
            rec.update({'head_assets': '', 'sidebar': '', 'topnav': '', 'breadcrumbs': '', 'footer': '', 'body_scripts': ''})
        if write_json_if_changed(GEN/'routes'/(route+'.json'), rec, compact=True):
            changed_routes.append(route)
        routes_meta[route] = title
        converted.append(route)
        for src, dest_rel in res.get('images', []):
            if src.exists(): images_to_copy.append((src, dest_rel))
        # make sure converter only writes images if content changed; handled below
    # specials
    for route, (title, body) in specials.items():
        rec = {'name': route, 'url': '/' + route + '.html', 'title': title, 'document_title': title + TITLE_SUFFIX,
               'description': title, 'canonical': 'https://openusd.org/release/' + route + '.html', 'body': body,
               'has_math': False, 'site': SITE, 'version': VERSION,
               'head_assets': head_assets_html() if MODE=='faithful' else '', 'sidebar': manifest.get('guides', {}).get('sidebar', '') if MODE=='faithful' else '', 'topnav': topnav_html() if MODE=='faithful' else '',
               'breadcrumbs': '', 'footer': footer_html() if MODE=='faithful' else '', 'body_scripts': body_scripts_html() if MODE=='faithful' else ''}
        if write_json_if_changed(GEN/'routes'/(route+'.json'), rec, compact=True):
            changed_routes.append(route)
        routes_meta[route] = title
    # Sidebar only needed by faithful template; compute once and embed only when changed/missing
    if MODE == 'faithful':
        # Rebuild static sidebar from all tree routes if route set changed; update route files only when content differs.
        tree = [(r, routes_meta.get(r, r)) for r in sorted(routes_meta) if r not in ('genindex','search')]
        side = sidebar_html(tree)
        # store sidebar in separate JSON? faithful template expects field; inject via route rec only if differs; Nift rebuild all guides on first build; on subsequent changes update only if changed
        prev_side = manifest.get('guides', {}).get('sidebar')
        if prev_side != side:
            for route in sorted(routes_meta):
                rf = GEN/'routes'/(route+'.json'); rec = read_json(rf)
                if not rec: continue
                rec['sidebar'] = side; write_json_if_changed(rf, rec, compact=True)
                rec['head_assets'] = head_assets_html(); rec['topnav'] = topnav_html(); rec['footer'] = footer_html(); rec['body_scripts'] = body_scripts_html()
            manifest.setdefault('guides', {})['sidebar'] = side
    # copy only changed images
    imgs = manifest.setdefault('images', {})
    for src, dest_rel in images_to_copy:
        dst = PUBLIC/IMG_DIR/dest_rel
        st = src.stat(); key = dest_rel
        old = imgs.get(key)
        if old and old.get('size') == st.st_size and old.get('mtime') == st.st_mtime_ns and dst.exists():
            continue
        write_bytes_if_changed(dst, src.read_bytes())
        imgs[key] = {'size': st.st_size, 'mtime': st.st_mtime_ns}
    # Agent navigation JSON
    if MODE == 'agent':
        sections = []
        by_top = {}
        for route in sorted(r for r in routes_meta if r not in ('genindex','search')):
            top = route.split('/',1)[0] if '/' in route else 'Documentation'
            by_top.setdefault(top, []).append({'title': routes_meta[route], 'href': '/' + route + '.html', 'children': []})
        for top in sorted(by_top):
            sections.append({'title': top.replace('_',' ').title(), 'items': by_top[top]})
        write_json_if_changed(PUBLIC/'data'/'nav.json', sections)
    # tracked guides list: home? OpenUSD tracked includes guides + specials + api
    tracked = [{'name': r, 'title': routes_meta.get(r, r), 'template': 'templates/guide.html'} for r in sorted(routes_meta)]
    tracked_changed = write_json_if_changed(GEN/'guide-tracked.json', tracked)
    prev = manifest['guides']; prev['sig'] = sig; prev['stats'] = stats; prev['files'] = sorted(sig.keys()); prev['routes_meta'] = routes_meta
    return {'guide_pages': len(files) + len(specials), 'rendered': len(converted) if not render_all else len(files), 'converted': len(converted), 'changed_routes': changed_routes, 'tracked_changed': tracked_changed, 'seconds': round(time.perf_counter()-t0, 3)}

def api_stage(api_json: Path, manifest: dict, api_jobs=None):
    t0 = time.perf_counter(); prev = manifest.setdefault('api', {})
    sig = {}
    if api_json.exists():
        with os.scandir(api_json) as it:
            for e in it:
                if e.name.endswith('.json') and e.is_file():
                    st = e.stat(); sig[e.name] = [st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    routes_dir = GEN/'routes'/API_PREFIX
    if prev.get('sig') == sig and (GEN/'api-tracked.json').exists() and routes_dir.exists() and any(routes_dir.glob('*.json')):
        return {'changed': False, 'skipped': True, 'changed_routes': [], 'structural': False, 'tracked_changed': False, 'seconds': round(time.perf_counter()-t0, 4)}
    import api_build2
    res = api_build2.build(api_json, API_PREFIX, 'OpenUSD', GEN/'api-tracked.json', GEN/'api-build-cache.pkl', sig, jobs=api_jobs)
    prev['sig'] = sig
    return {'changed': True, **res, 'seconds': round(time.perf_counter()-t0, 3)}

def search_stage(manifest: dict, changed_routes=None):
    t0 = time.perf_counter(); cache_path = GEN/'search-cache.pkl'
    if changed_routes is not None and (PUBLIC/'search-index.json').exists() and cache_path.exists():
        if not changed_routes:
            return {'docs': manifest.get('search', {}).get('docs', 0), 'parsed': 0, 'changed': False, 'skipped': True, 'seconds': round(time.perf_counter()-t0, 4)}
        try: cache = pickle.loads(cache_path.read_bytes()) or {}
        except Exception: cache = {}
        entries = cache.get('entries', {})
        parsed = 0; removed = 0
        for route in changed_routes:
            rel = route + '.json'; p = GEN/'routes'/rel
            if not p.exists():
                if entries.pop(rel, None) is not None: removed += 1
                continue
            try: rec = json.loads(p.read_text(encoding='utf-8'))
            except Exception: continue
            parsed += 1; ent = route_entry(rec, rel)
            if ent: entries[rel] = ent
    else:
        files = sorted((GEN/'routes').rglob('*.json')); entries = {}; parsed = 0
        for p in files:
            rel = p.relative_to(GEN/'routes').as_posix()
            try: rec = json.loads(p.read_text(encoding='utf-8'))
            except Exception: continue
            parsed += 1; ent = route_entry(rec, rel)
            if ent: entries[rel] = ent
    docs = list(entries.values())
    seen = set(); out = []
    for e in sorted(docs, key=lambda x: x['u']):
        if e['u'] in seen: continue
        seen.add(e['u']); out.append(e)
    cache_path.write_bytes(pickle.dumps({'entries': entries}, protocol=4))
    write_text_if_changed(PUBLIC/'search-index.json', json.dumps({'version':1,'docs':out}, ensure_ascii=False, separators=(',',':')))
    manifest['search'] = {'docs': len(out), 'cache': str(cache_path.relative_to(ROOT))}
    return {'docs': len(out), 'parsed': parsed, 'changed': True, 'seconds': round(time.perf_counter()-t0, 3)}

def route_entry(rec, rel):
    if 'id' in rec and 'kind' in rec:
        prefix = rec.get('api_prefix','api'); cid = rec['id']; cidr = 'index' if cid == 'indexpage' else cid
        url = '/' + prefix + '/' + cidr + '.html'
        title = rec.get('name') or cid
        members = [m.get('name','') for sec in rec.get('sections',[]) for m in sec.get('members',[])]
        brief = re.sub(r'\s+',' ', re.sub(r'<[^>]+>',' ', rec.get('brief','') or '')).strip()
        return {'u': url, 't': title, 'h': members[:60], 'x': (brief + ' ' + ' '.join(members[:200]))[:4000]}
    if 'index_type' in rec:
        relno = rel[:-5]
        return {'u': '/' + relno + '.html', 't': rec.get('title',''), 'h': [], 'x': ' '.join(i.get('name','') for i in rec.get('items',[]))[:4000]}
    if 'body' in rec and 'title' in rec:
        relno = rel[:-5]; body = rec.get('body','') or ''
        url = rec.get('url') or ('/' + relno + '.html')
        text = re.sub(r'\s+',' ', re.sub(r'<[^>]+>',' ', body)).strip()
        heads = [re.sub(r'\s+',' ', re.sub(r'<[^>]+>',' ', h)).strip() for h in re.findall(r'<h[23][^>]*>(.*?)</h[23]>', body, flags=re.S)]
        return {'u': url, 't': rec.get('title',''), 'h': heads[:40], 'x': text[:15000]}
    return None

def fix_guide_api_links(route_names):
    """Repair guide -> API links against the current structured API extraction."""
    t0=time.perf_counter()
    if not route_names:
        return [], {'links': 0, 'anchors': 0, 'pages': 0, 'seconds': round(time.perf_counter()-t0, 4)}
    api_dir = GEN/'routes'/'api'
    if not api_dir.exists(): return []
    api_ids = {p.stem for p in api_dir.glob('*.json')}
    norm_map = {}
    for aid in api_ids:
        norm_map.setdefault(aid.replace('_2','_'), set()).add(aid)
    try:
        from bs4 import BeautifulSoup
    except Exception:
        return []
    id_cache = {}
    def ids_for(aid):
        if aid in id_cache: return id_cache[aid]
        p = api_dir/(aid+'.json'); ids=set()
        try:
            txt = p.read_text(encoding='utf-8')
            ids = set(re.findall(r'id=\\?"([^"\\]+)\\?"', txt))
            # unescape JSON string artifacts
            ids |= set(re.findall(r'id="([^"]+)"', txt))
            ids |= set(re.findall(r'id\\":\\"([^"\\]+)', txt))
        except Exception: pass
        id_cache[aid]=ids; return ids
    import difflib
    changed=[]; stats={'links':0,'anchors':0,'pages':0}
    for route in route_names:
        rf = GEN/'routes'/(route+'.json')
        if not rf.exists(): continue
        try: rec = json.loads(rf.read_text(encoding='utf-8'))
        except Exception: continue
        if 'body' not in rec: continue
        body = rec['body']; orig = body
        body = re.sub(r'href="/display/usddoc/alembic\+usd\+plugin"',
                      'href="https://github.com/PixarAnimationStudios/OpenUSD/blob/c90657089762f2031ee24a0f253b545c18c53840/docs/plugins_alembic.rst"', body)
        def repl(m):
            stem = m.group(1); frag = (m.group(2) or '')[1:]
            target = stem if stem in api_ids else None
            if target is None:
                cands = norm_map.get(stem.replace('_2','_')) or norm_map.get(stem)
                if cands: target = sorted(cands)[0]
            if target is None and stem == 'class_sdf_time_code':
                return 'href="https://github.com/PixarAnimationStudios/OpenUSD/blob/c90657089762f2031ee24a0f253b545c18c53840/pxr/usd/sdf/timeCode.h"'
            if target is None:
                # last-resort match by suffix/prefix among normalized IDs
                nstem = stem.replace('_2','_')
                for aid in api_ids:
                    na = aid.replace('_2','_')
                    if na.endswith(nstem) or nstem.endswith(na):
                        target = aid; break
            if target is None:
                return '/api/annotated.html'  # keep link local and valid for unknown stale refs
            stats['links'] += 1
            if frag:
                aset = ids_for(target)
                if frag not in aset:
                    nf = re.sub(r'[^a-z0-9]','',frag.lower()); cand=None
                    for a in sorted(aset):
                        na = re.sub(r'[^a-z0-9]','',a.lower())
                        if na == nf:
                            cand = a; break
                    if cand is None:
                        best=0.0
                        for a in sorted(aset):
                            r = difflib.SequenceMatcher(None, nf, re.sub(r'[^a-z0-9]','',a.lower())).ratio()
                            if r > best and r >= 0.86: best=r; cand=a
                    if cand: frag = cand; stats['anchors'] += 1
                    else: frag = ''; stats['anchors'] += 1
            return '/api/' + target + '.html' + (('#' + frag) if frag else '')
        body = re.sub(r'href="(?:\./|\.\./|/)*api/([^"#]+)\.html(#[^"]*)?"', repl, body)
        if body != orig:
            rec['body'] = body
            write_json_if_changed(rf, rec, compact=True)
            changed.append(route); stats['pages'] += 1
    stats['seconds'] = round(time.perf_counter()-t0,3)
    return changed, stats

def track_stage(manifest: dict, force=True):
    t0 = time.perf_counter()
    if not force and (ROOT/'.nift'/'tracked.json').exists():
        return {'tracked': len(read_json(ROOT/'.nift'/'tracked.json', {}).get('tracked', [])), 'skipped': True, 'seconds': 0.0}
    guide = read_json(GEN/'guide-tracked.json', [])
    api = read_json(GEN/'api-tracked.json', [])
    seen = set(); final = []
    for t in list(guide) + list(api):
        if t['name'] in seen: continue
        seen.add(t['name']); final.append(t)
    write_json_if_changed(ROOT/'.nift'/'tracked.json', {'tracked': final})
    return {'tracked': len(final), 'seconds': round(time.perf_counter()-t0, 3)}

def prepare(source_root=None, api_json=None, stages='all', manifest=None, api_jobs=None):
    source_root = Path(source_root or ROOT/'source'/'docs')
    api_json = Path(api_json or ROOT/'source'/'api')
    manifest = load_manifest(ROOT) if manifest is None else manifest
    old_cfg = manifest.get('stage_config')
    cfg = {'source_root': str(source_root), 'api_json': str(api_json)}
    if old_cfg != cfg:
        manifest.clear(); manifest['stage_config'] = cfg
    steps = ['guides','api','search','track'] if stages == 'all' else stages.split(',')
    out = {}
    changed_routes = []
    if 'guides' in steps:
        out['guides'] = convert_guides(source_root, manifest)
        changed_routes += out['guides'].get('changed_routes', [])
    if 'api' in steps:
        out['api'] = api_stage(api_json, manifest, api_jobs=api_jobs)
        changed_routes += out['api'].get('changed_routes', [])
    if 'guides' in steps or 'api' in steps:
        api_out = out.get('api', {})
        api_struct = bool(api_out.get('changed') and api_out.get('structural', True))
        guide_changed = [r for r in changed_routes if not r.startswith(API_PREFIX + '/')]
        # on first/cold or API structural changes repair all guide links; otherwise only changed guide routes
        if manifest.get('links_version') != LINKS_VERSION or api_struct or out.get('guides',{}).get('rendered',0) >= 150:
            targets = sorted(p.relative_to(GEN/'routes').with_suffix('').as_posix() for p in (GEN/'routes').rglob('*.json') if not p.relative_to(GEN/'routes').as_posix().startswith(API_PREFIX+'/'))
            manifest['links_version'] = LINKS_VERSION
        else:
            targets = guide_changed
        fixed, stats = fix_guide_api_links(targets)
        out['fix_links'] = stats
        changed_routes += [r for r in fixed if r not in changed_routes]
    if 'search' in steps:
        cr = changed_routes if ('guides' in steps or 'api' in steps) else None
        out['search'] = search_stage(manifest, cr)
    if 'track' in steps:
        dirty = bool(out.get('guides',{}).get('tracked_changed') or out.get('api',{}).get('tracked_changed'))
        out['track'] = track_stage(manifest, force=dirty or not (ROOT/'.nift'/'tracked.json').exists())
    save_manifest(ROOT, manifest)
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--source-root'); ap.add_argument('--api-json'); ap.add_argument('--stage', default='all')
    a = ap.parse_args(); print(json.dumps(prepare(a.source_root, a.api_json, a.stage), indent=2))
