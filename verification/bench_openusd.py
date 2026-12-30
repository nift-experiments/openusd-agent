#!/usr/bin/env python3
import json, os, re, shutil, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from bench_common import run_timed, summarize, tree_stats, write_json
EV=Path('/data/evidence/openusd/bench'); EV.mkdir(parents=True,exist_ok=True)
SPHINX=Path('/data/work/openusd-docs/docs/_build/html'); DOXY_XML=Path('/tmp/ou-doxy-extract/docs/doxy_xml'); DOXY_HTML=Path('/data/work/openusd-docs2/docs/doxy_html')
NF=Path('/data/work/openusd-faithful'); NA=Path('/data/work/openusd-agent')
res={'project':'openusd','host':'g6-dedicated-4 4vCPU/8GiB us-sea','date':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
def elapsed(path):
    txt=Path(path).read_text(errors='replace')
    m=re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): (\d+):(\d+)\.(\d+)',txt) or re.search(r'Elapsed \(wall clock\) time \(h:mm:ss or m:ss\): (\d+):([\d.]+)',txt)
    if not m: return None
    if len(m.groups())==3: mm,ss,frac=m.groups(); return int(mm)*60+int(ss)+int(frac)/(10**len(frac))
    mm,ss=m.groups(); return int(mm)*60+float(ss)
def rss(path):
    txt=Path(path).read_text(errors='replace'); m=re.search(r'Maximum resident set size \(kbytes\): (\d+)',txt)
    return round(int(m.group(1))/1024,2) if m else None
# upstream frozen baseline timings (same host)
res['upstream']={'doxygen_full_html_xml_seconds':elapsed('/data/evidence/openusd/baseline2/doxygen.log'),'doxygen_full_peak_rss_mib':rss('/data/evidence/openusd/baseline2/doxygen.log'),
                 'sphinx_guides_seconds':elapsed('/data/evidence/openusd/baseline/sphinx-build.log'),'sphinx_peak_rss_mib':rss('/data/evidence/openusd/baseline/sphinx-build.log'),
                 'output_guides':tree_stats(SPHINX),'output_api':tree_stats(DOXY_HTML)}
# copy API into combined publication fixture timing
up_copy=Path('/data/work/openusd-upstream-combined'); shutil.rmtree(up_copy,ignore_errors=True)
t0=time.perf_counter(); shutil.copytree(SPHINX,up_copy); shutil.copytree(DOXY_HTML,up_copy/'api'); copy_s=time.perf_counter()-t0
res['upstream']['combined_copy_seconds']=round(copy_s,3)
res['upstream']['complete_cold_seconds']=round((res['upstream']['doxygen_full_html_xml_seconds'] or 0)+res['upstream']['sphinx_guides_seconds']+copy_s,2)
res['upstream']['guide_only_sphinx_seconds']=res['upstream']['sphinx_guides_seconds']
res['upstream']['api_only_doxygen_seconds']=res['upstream']['doxygen_full_html_xml_seconds']
# Nift pipeline stage: Doxygen XML-only timing
res['doxygen_xml_only']={'seconds':elapsed('/tmp/ou-extract.log'),'peak_rss_mib':rss('/tmp/ou-extract.log')}
# cold Nift prep from frozen external inputs (Sphinx HTML + Doxygen XML) includes XML->JSON extraction per variant; measure extractor each run for fair pipeline
def clean(root):
    for p in [root/'generated',root/'content']:
        if p.exists(): shutil.rmtree(p); p.mkdir(exist_ok=True)
    for x in (root/'.nift').glob('*'):
        if x.name not in ('config.json','tracked.json'):
            if x.is_dir(): shutil.rmtree(x)
            else: x.unlink()
    pub=root/'public'
    for p in pub.glob('*.html'): p.unlink()
    for d in ['api','_static','_images','_sources','data','user_guides']:
        pass
    # remove all generated HTML outside repo-owned static assets/public/api css files
    for p in list(pub.rglob('*.html')):
        if p.parent.name=='api' and p.name in ('doxygen-awesome.css',): pass
        p.unlink()
    for d in ['_static','_images','_sources','data']:
        shutil.rmtree(pub/d,ignore_errors=True)
    for f in ['search-index.json','searchindex.js','objects.inv']:
        if (pub/f).exists(): (pub/f).unlink()
    # clean empty api html only; keep css/js static in api/assets
def prep(root,stage='all',api='/data/work/api/openusd-v2'):
    return run_timed(f'/data/venvs/usd/bin/python scripts/prepare.py --sphinx-html {SPHINX} --api-json {api} --stage {stage}',root)
def build(root,target='--all'): return run_timed(f'/root/bin/nift build {target}',root)
sc=res['upstream']['sphinx_guides_seconds']; dx=res['doxygen_xml_only']['seconds'] or 0
for label,root in [('faithful',NF),('agent',NA)]:
    cold=[]; warm=[]; br=[]
    for i in range(2):
        clean(root)
        ex=run_timed('/data/venvs/usd/bin/python /data/work/doxygen_extract.py --xml /tmp/ou-doxy-extract/docs/doxy_xml --out /data/work/api/openusd-v2 --source-url https://github.com/PixarAnimationStudios/OpenUSD/blob/c90657089762f2031ee24a0f253b545c18c53840',Path('/data/work'))
        p=prep(root); b=build(root); tot=ex['seconds']+p['seconds']+b['seconds']; cold.append(tot)
        br.append({'extract_json':ex['seconds'],'prepare':p['seconds'],'nift_render':b['seconds'],'complete_with_doxygen_xml_and_sphinx':round(dx+sc+tot,2),'peak_rss_mib':max(ex['max_rss_mib'],p['max_rss_mib'],b['max_rss_mib'])})
        p2=prep(root); b2=build(root); warm.append(p2['seconds']+b2['seconds'])
    cp=summarize(cold); wp=summarize(warm)
    res[label]={'cold_stages_after_external_extraction':cp,'warm_stages_after_external_extraction':wp,'cold_breakdown':br,'nift_nochange':summarize([run_timed('/root/bin/nift build --all',root)['seconds'] for _ in range(5)]),
                'complete_cold_with_doxygen_xml_and_sphinx':round(cp['median']+dx+sc,2),'output':tree_stats(root/'public')}
    # template edit nift (3 reps)
    tpl=root/'templates/api-compound.html'; origt=tpl.read_text(); te=[]
    for i in range(3):
        tpl.write_text(origt+'\n<!-- bench -->'); te.append(run_timed('/root/bin/nift build --all',root)['seconds'])
    tpl.write_text(origt); res[label]['template_edit_nift_all_pages']=summarize(te)
    # targeted api + guide page
    tg=[]; ta=[]
    for i in range(5):
        tg.append(run_timed('/root/bin/nift build intro',root)['seconds'])
        ta.append(run_timed('/root/bin/nift build api/class_usd_stage',root)['seconds'])
    res[label]['targeted_guide']=summarize(tg); res[label]['targeted_api_page']=summarize(ta)
    # guide edit complete: edit Sphinx route content in a copy? prep guides rebuild from baseline same; simulate changing one Sphinx HTML source by creating a temp copy? Instead modify source website? We'll modify generated blocked? Measure prep guides stage + Nift (no page change unless content changes). We'll time prepare guides only (fresh) + Nift targeted? complete would be prepare guides 18s + Nift targeted page if changed. Approximate measured by actual edit to Sphinx HTML baseline? Avoid mutating baseline; copy one page? We'll skip edit, report guide prep stage and Nift target separately.
    gs=[]
    for i in range(2): gs.append(prep(root,'guides')['seconds'])
    res[label]['guide_prepare_stage']=summarize(gs)
    # search stage
    ss=[prep(root,'search')['seconds'] for _ in range(3)]
    res[label]['search_index_stage']=summarize(ss)
    # API incremental extraction/prep with no XML change (measures extractor cache behaviour); targeted nift
    ap=[]
    for i in range(2):
        t=run_timed('/data/venvs/usd/bin/python /data/work/doxygen_extract.py --xml /tmp/ou-doxy-extract/docs/doxy_xml --out /data/work/api/openusd-v2 --source-url https://github.com/PixarAnimationStudios/OpenUSD/blob/c90657089762f2031ee24a0f253b545c18c53840',Path('/data/work'))
        p=prep(root,'api'); ap.append(t['seconds']+p['seconds'])
    res[label]['api_extract_and_prepare']=summarize(ap)
    # initial JS from a representative API/guide page
    p=root/'public/index.html'; s=p.read_text(); srcs=re.findall(r'<script[^>]+src="([^"]+)"',s); tot=0; det=[]
    for src in srcs:
        if src.startswith(('http','https')): continue
        q=root/'public'/src.lstrip('/')
        if q.exists(): tot+=q.stat().st_size; det.append([src,q.stat().st_size])
    res[label]['initial_js']={'initial_js_bytes':tot,'scripts':det}
# restore clean builds
for root in [NF,NA]: prep(root); build(root)
write_json(EV/'results.json',res)
print(json.dumps(res,indent=1)[:4000])
