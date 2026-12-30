#!/usr/bin/env python3
"""OpenUSD: normalise Sphinx guide HTML + Doxygen API JSON into Nift pages."""
from __future__ import annotations
import argparse, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parents[1]
MODE=json.loads((ROOT/'mode.json').read_text()).get('mode','faithful') if (ROOT/'mode.json').exists() else 'faithful'
PUBLIC=ROOT/'public'; GEN=ROOT/'generated'
SITE='Universal Scene Description'; VERSION='27.02'; API_PREFIX='api'

def write_if_changed(path: Path, data: bytes):
    if path.exists():
        try:
            if path.read_bytes()==data: return False
        except OSError: pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=path.with_name(f'.{path.name}.tmp{os.getpid()}'); tmp.write_bytes(data); os.replace(tmp,path); return True

def write_text(path, text): return write_if_changed(Path(path), text.encode('utf-8'))
def clean(s): return re.sub(r'\s+',' ',s or '').strip()

def html_name_to_name(rel: Path):
    s=rel.as_posix()
    if s=='index.html': return 'index'
    return s[:-len('.html')]

def page_url(name):
    return '/index.html' if name=='index' else f'/{name}.html'

def head_assets(soup):
    out=[]
    for el in soup.head.find_all(['link','script','style']):
        if el.name=='link':
            rel=' '.join(el.get('rel') or [])
            if rel and any(k in rel for k in ('stylesheet','icon','preload','alternate')): out.append(str(el))
        else: out.append(str(el))
    return '\n'.join(out)

def body_scripts(soup):
    # Body-level scripts only; head scripts are already emitted via head_assets.
    out=[]
    for sc in soup.body.find_all('script'):
        if sc.find_parent(['header','nav','main','footer','article']): continue
        src=sc.get('src') or ''
        if src and any(x in src for x in ('_static/','searchindex')): out.append(str(sc))
        elif not src and ('documentation_options' in (sc.string or '') or 'theme' in (sc.string or '')): out.append(str(sc))
    return '\n'.join(dict.fromkeys(out))

def extract_guides(sphinx_html: Path):
    t0=time.perf_counter(); tracked=[]; sample=None; nav=None
    files=sorted(p for p in sphinx_html.rglob('*.html') if not any(part in ('_static','_sources','_images','search') for part in p.relative_to(sphinx_html).parts))
    for p in files:
        rel=p.relative_to(sphinx_html); name=html_name_to_name(rel)
        raw=p.read_text(encoding='utf-8',errors='replace')
        soup=BeautifulSoup(raw,'html.parser')
        art=soup.select_one('div[itemprop="articleBody"]') or soup.select_one('div[role="main"]') or soup.select_one('div.document') or soup.select_one('main')
        body=''.join(str(x) for x in art.contents) if art else ''
        # repair one stale upstream cross-guide link to removed /display/usddoc path
        body=body.replace('href="/display/usddoc/alembic+usd+plugin"', 'href="https://github.com/PixarAnimationStudios/OpenUSD/blob/c90657089762f2031ee24a0f253b545c18c53840/docs/plugins_alembic.rst"')
        title=soup.title.get_text(strip=True) if soup.title else SITE
        h1=art.find('h1') if art else None
        heading=clean(h1.get_text(' ',strip=True).replace('¶','').replace('#','')) if h1 else clean(title.split('—')[0])
        ptag=art.find('p') if art else None
        desc=clean(ptag.get_text(' ',strip=True))[:240] if ptag else ''
        side=soup.select_one('nav.wy-nav-side'); top=soup.select_one('nav.wy-nav-top')
        crumbs=soup.select_one('ul.wy-breadcrumbs'); foot=soup.select_one('div.rst-content > footer') or soup.select_one('footer')
        rec={'name':name,'url':page_url(name),'title':heading or name,'document_title':title,
             'description':desc,'canonical':'https://openusd.org/release/'+rel.as_posix(),
             'body':body,'sidebar':str(side) if side else '', 'topnav':str(top) if top else '',
             'breadcrumbs':str(crumbs) if crumbs else '', 'footer':str(foot) if foot else '',
             'head_assets':head_assets(soup), 'body_scripts':body_scripts(soup),
             'has_math': bool(soup.select('.math, script[src*="mathjax"]')), 'site':SITE,'version':VERSION}
        write_text(GEN/'routes'/(name+'.json'), json.dumps(rec,ensure_ascii=False,separators=(',',':')))
        tracked.append({'name':name,'title':heading or name,'template':'templates/guide.html'})
        if name=='index' and side:
            nav=parse_rtd_nav(side, rel)
    nav=nav or []
    write_text(ROOT/'data'/'nav.json', json.dumps(nav,ensure_ascii=False,indent=1))
    if MODE=='agent': write_text(PUBLIC/'data'/'nav.json', json.dumps(nav,ensure_ascii=False,indent=1))
    write_text(GEN/'guide-tracked.json', json.dumps(tracked,indent=1))
    return {'pages':len(tracked),'nav_sections':len(nav),'seconds':round(time.perf_counter()-t0,3)}

def parse_rtd_nav(side, page_rel: Path):
    menu=side.select_one('.wy-menu-vertical') or side
    base='https://example.invalid/'+page_rel.as_posix()
    def fix(href):
        if not href or href=='#': return ''
        u=urljoin(base,href); p=urlparse(u)
        if p.hostname!='example.invalid': return u
        path=p.path
        if path.endswith('/'): path += 'index.html'
        return path
    def parse_ul(ul):
        items=[]
        for li in ul.find_all('li', recursive=False):
            a=li.find('a', recursive=False)
            if not a: continue
            href=fix(a.get('href'))
            children=[]
            sub=li.find('ul', recursive=False)
            if sub: children=parse_ul(sub)
            items.append({'title':clean(a.get_text(' ',strip=True)),'href':href,'children':children})
        return items
    sections=[]; cur=None
    for ch in menu.find_all(recursive=False):
        cls=ch.get('class') or []
        if ch.name=='p' and 'caption' in cls:
            cur={'title':clean(ch.get_text(' ',strip=True)),'items':[]}; sections.append(cur)
        elif ch.name=='ul':
            if cur is None: cur={'title':'Documentation','items':[]}; sections.append(cur)
            cur['items'].extend(parse_ul(ch))
    return [s for s in sections if s['items']]

def extract_api(api_json: Path):
    t0=time.perf_counter()
    p=subprocess.run([sys.executable, str(ROOT/'scripts'/'api_build.py'), '--api-json', str(api_json), '--prefix', API_PREFIX, '--label', 'OpenUSD', '--tracked-out', str(GEN/'api-tracked.json')], capture_output=True, text=True)
    if p.returncode!=0: raise SystemExit(p.stderr[-3000:])
    out=json.loads(p.stdout.strip().splitlines()[-1]); out['seconds']=round(time.perf_counter()-t0,3)
    fix_guide_api_links()
    return out

def fix_guide_api_links():
    # Repair guide links whose Doxygen page/anchor IDs differ between Sphinx baseline and structured XML extraction.
    import difflib
    tr=GEN/'api-tracked.json'
    if not tr.exists(): return
    api_ids=set()
    for e in json.loads(tr.read_text()):
        nm=e['name']
        if nm.startswith(API_PREFIX+'/'): api_ids.add(nm[len(API_PREFIX)+1:])
    if not api_ids: return
    alt={aid.replace('_2','_'): aid for aid in api_ids}
    anchors={}
    def collect_strings(obj, out):
        if isinstance(obj, str): out.append(obj)
        elif isinstance(obj, list):
            for x in obj: collect_strings(x, out)
        elif isinstance(obj, dict):
            for x in obj.values(): collect_strings(x, out)
    def anchors_for(aid):
        if aid in anchors: return anchors[aid]
        fp=GEN/'routes'/API_PREFIX/(aid+'.json')
        aset=set()
        if fp.exists():
            try:
                strs=[]; collect_strings(json.loads(fp.read_text(encoding='utf-8')), strs)
                for st in strs:
                    aset.update(re.findall(r'id="([^"]+)"', st))
            except Exception: pass
        anchors[aid]=aset; return aset
    changed=0; summary={'links':0,'anchors':0,'pages':0}
    rx=re.compile(r'href="api/([^"#]+?)\.html(#[^"]*)?"')
    for rp in (GEN/'routes').rglob('*.json'):
        try: rec=json.loads(rp.read_text(encoding='utf-8'))
        except Exception: continue
        if 'sections' in rec or 'index_type' in rec or 'body' not in rec: continue
        body=rec.get('body','')
        if 'href="api/' not in body: continue
        def repl(m):
            nonlocal changed
            stem=m.group(1); frag=(m.group(2) or '')[1:]
            target=stem
            if target not in api_ids:
                target=alt.get(stem) or alt.get(stem.replace('_2','_'))
            if not target:
                for k,v in alt.items():
                    if k.endswith(stem) or stem.endswith(k): target=v; break
            if not target:
                # stale upstream class link with no XML compound: point at pinned source repository page
                if stem=='class_sdf_time_code':
                    changed+=1; summary['pages']+=1
                    return 'href="https://github.com/PixarAnimationStudios/OpenUSD/blob/c90657089762f2031ee24a0f253b545c18c53840/pxr/usd/sdf/timeCode.h"'
                return m.group(0)
            if frag:
                aset=anchors_for(target)
                if frag not in aset:
                    nf=re.sub(r'[^a-z0-9]','',frag.lower())
                    cand=None
                    for a in sorted(aset):
                        na=re.sub(r'[^a-z0-9]','',a.lower())
                        if na==nf or (nf and (na.startswith(nf) or nf.startswith(na)) and abs(len(na)-len(nf))<=2):
                            cand=a; break
                    if cand is None:
                        best=0.0
                        for a in sorted(aset):
                            na=re.sub(r'[^a-z0-9]','',a.lower())
                            r=difflib.SequenceMatcher(None,nf,na).ratio()
                            if r>best and r>=0.80: best=r; cand=a
                    if cand:
                        frag=cand; changed+=1; summary['anchors']+=1
                    else:
                        frag=''; changed+=1; summary['anchors']+=1
            return f'href="api/{target}.html' + (f'#{frag}' if frag else '') + '"'
        newbody=rx.sub(repl,body)
        # Sphinx emitted relative api/ links even from nested guide pages; root-relative is correct at every depth
        newbody=re.sub(r'href="(?:\.\./)*api/', 'href="/api/', newbody)
        if newbody!=body:
            rec['body']=newbody; rp.write_text(json.dumps(rec,ensure_ascii=False,separators=(',',':')))
            summary['links']+=1
    print('guide link repairs:',summary)

def assets(sphinx_html: Path):
    t0=time.perf_counter(); stats={'copied':0,'unchanged':0,'bytes':0}
    def cp(src,dest):
        if not src.is_file(): return
        data=src.read_bytes()
        if write_if_changed(dest,data): stats['copied']+=1; stats['bytes']+=len(data)
        else: stats['unchanged']+=1
    if MODE=='faithful':
        for d in ['_static','_images','_sources']:
            base=sphinx_html/d
            if not base.exists(): continue
            for p in base.rglob('*'):
                if p.is_file(): cp(p, PUBLIC/d/p.relative_to(base))
        for f in ['searchindex.js','objects.inv']:
            cp(sphinx_html/f, PUBLIC/f)
    else:
        refs=set()
        for p in (GEN/'routes').glob('*.json'):
            try: rec=json.loads(p.read_text())
            except Exception: continue
            if 'body' not in rec: continue
            name=rec.get('name','index'); base='https://x.invalid/'+page_url(name)
            for m in re.finditer(r'(?:src|href)="([^"]+)"', rec.get('body','')):
                u=m.group(1)
                if not u or u.startswith(('http:','https:','data:','#','mailto:')): continue
                path=urlparse(urljoin(base,u)).path.lstrip('/')
                if path.startswith('_static/') or path.startswith('_images/'): refs.add(path)
        for p in (sphinx_html/'_images').rglob('*'):
            if p.is_file(): refs.add(p.relative_to(sphinx_html).as_posix())
        for rel in sorted(refs):
            if '..' in Path(rel).parts: continue
            cp(sphinx_html/rel, PUBLIC/rel)
    # DoxygenAwesome css from upstream openusd docs (source needed for faithful/agent API faithful)
    return {**stats,'seconds':round(time.perf_counter()-t0,3)}

def build_search():
    t0=time.perf_counter(); docs=[]; seen=set()
    for p in sorted((GEN/'routes').rglob('*.json')):
        try: rec=json.loads(p.read_text(encoding='utf-8'))
        except Exception: continue
        if 'sections' in rec and 'id' in rec:
            cid=rec['id']; cidr='index' if cid=='indexpage' else cid; prefix=rec.get('api_prefix','api'); url='/'+prefix+'/'+cidr+'.html'
            if url in seen: continue
            seen.add(url)
            members=[]
            for sec in rec.get('sections',[]):
                for m in sec.get('members',[]): members.append(m.get('name',''))
            brief=clean(BeautifulSoup(rec.get('brief',''),'html.parser').get_text(' '))
            docs.append({'u':url,'t':rec.get('name') or cid,'h':members[:60],'x':(brief+' '+' '.join(members[:200]))[:4000]})
        elif 'index_type' in rec:
            rel=p.relative_to(GEN/'routes').as_posix()[:-5]; url='/'+rel+'.html'
            if url in seen: continue
            seen.add(url)
            docs.append({'u':url,'t':rec.get('title',''),'h':[],'x':' '.join(i.get('name','') for i in rec.get('items',[]))[:4000]})
        elif 'body' in rec and 'title' in rec:
            name=rec.get('name','index'); url=page_url(name)
            if url in seen: continue
            seen.add(url)
            soup=BeautifulSoup(rec['body'],'html.parser')
            heads=[clean(x.get_text(' ',strip=True)) for x in soup.find_all(['h2','h3'])]
            text=clean(soup.get_text(' ',strip=True))
            docs.append({'u':url,'t':rec.get('title',name),'h':heads[:40],'x':text[:15000]})
    data=json.dumps({'version':1,'docs':docs},ensure_ascii=False,separators=(',',':'))
    write_text(PUBLIC/'search-index.json', data)
    return {'docs':len(docs),'index_bytes':len(data.encode()),'seconds':round(time.perf_counter()-t0,3)}

def merge_tracked(lists):
    seen=set(); final=[]
    for lst in lists:
        if isinstance(lst,list): tracked=lst
        elif lst and Path(lst).exists(): tracked=json.loads(Path(lst).read_text())
        else: continue
        for t in tracked:
            if t['name'] in seen: continue
            seen.add(t['name']); final.append(t)
    write_text(ROOT/'.nift'/'tracked.json', json.dumps({'tracked':final},indent=2))
    return len(final)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--sphinx-html', required=True)
    ap.add_argument('--api-json', required=True)
    ap.add_argument('--stage', default='all', choices=['all','guides','api','assets','search','track'])
    args=ap.parse_args(); out={}
    if args.stage in ('all','guides'): out['guides']=extract_guides(Path(args.sphinx_html))
    if args.stage in ('all','api'): out['api']=extract_api(Path(args.api_json))
    if args.stage in ('all','assets'): out['assets']=assets(Path(args.sphinx_html))
    if args.stage in ('all','search'): out['search']=build_search()
    if args.stage in ('all','track'):
        out['tracked']=merge_tracked([GEN/'guide-tracked.json', GEN/'api-tracked.json'])
    print(json.dumps({'mode':MODE, **out}, indent=2))

if __name__=='__main__': main()
