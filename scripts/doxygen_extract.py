#!/usr/bin/env python3
"""Generic Doxygen XML -> structured JSON extractor for Nift API sites.

Retains Doxygen as the C++ parser. Normalises compounds, members, signatures,
inheritance and documentation into compact JSON for Nift templates, with
optional incremental extraction keyed by XML file mtimes/hashes.
"""
from __future__ import annotations
import argparse, hashlib, html, json, os, pickle, re, time
from pathlib import Path
try:
    from lxml import etree as ET
except Exception:  # pragma: no cover - stdlib fallback
    import xml.etree.ElementTree as ET

def esc(s): return html.escape(s or '', quote=False)
def attr(s): return html.escape(s or '', quote=True)

class Context:
    def __init__(self, compounds, members, source_url=None):
        self.compounds = compounds  # id -> {kind,name}
        self.members = members      # member id -> compound id
        self.source_url = source_url
        self.cid = ''
    def href(self, refid, kindref=None):
        if not refid: return ''
        if refid in self.compounds:
            return f'{refid}.html'
        cid = self.members.get(refid)
        if cid:
            alias = refid[len(cid)+2:] if refid.startswith(cid + '_1') else refid
            return f'{cid}.html#{alias}'
        # nested member refids may append an anonymous/nested suffix to a known member id
        for cut in range(1, 96):
            cand = refid[:-cut]
            cid = self.members.get(cand)
            if cid:
                alias = cand[len(cid)+2:] if cand.startswith(cid + '_1') else cand
                return f'{cid}.html#{alias}'
        # Doxygen section/anchor reference ids are compoundId + '_1' + anchor
        if '_1' in refid:
            prefix, suffix = refid.rsplit('_1', 1)
            if prefix in self.compounds and suffix:
                # An unresolved Doxygen member-shaped suffix (e.g. removed/deprecated member) links to the compound page.
                if re.fullmatch(r'a[0-9a-f]{32}', suffix):
                    return f'{prefix}.html'
                return f'{prefix}.html#{suffix}'
        return ''
    def source_href(self, file, line=None):
        if not self.source_url or not file: return ''
        # only link repository paths, not installed/third party absolute paths
        f = file.replace('\\', '/')
        root = self.source_url.rstrip('/')
        return f'{root}/{f}' + (f'#L{line}' if line else '')

ADMON = {'note':'Note','warning':'Warning','important':'Important','caution':'Caution','attention':'Attention','danger':'Danger','tip':'Tip','todo':'Todo','bug':'Bug'}

def inline(el, ctx: Context, in_code=False):
    if not isinstance(el.tag, str):
        return esc(getattr(el, 'tail', '') or '')
    tag = el.tag
    if tag == 'anchor':
        return anchor_spans(el.get('id',''), ctx) + esc(el.tail or '')
    if tag == 'sp':
        return ' ' + esc(el.tail or '')
    if tag == 'linebreak':
        return '<br>' + esc(el.tail or '')
    if tag == 'nonbreakablespace':
        return '&nbsp;' + esc(el.tail or '')
    if tag == 'image':
        return f'<span class="image">{esc(el.get("name",""))}</span>' + esc(el.tail or '')
    op = ''
    cl = ''
    if tag == 'computeroutput': op, cl = '<code>', '</code>'
    elif tag == 'emphasis': op, cl = '<em>', '</em>'
    elif tag == 'bold': op, cl = '<strong>', '</strong>'
    elif tag == 'ulink':
        url = el.get('url','')
        if url.startswith('api/'): url = url[4:]
        elif url.startswith('/api/'): url = url[1:]
        op, cl = f'<a href="{attr(url)}">', '</a>'
    elif tag == 'ref':
        href = ctx.href(el.get('refid'), el.get('kindref'))
        title = el.get('tooltip','')
        if href:
            op = f'<a href="{attr(href)}"' + (f' title="{attr(title)}"' if title else '') + '>'
            cl = '</a>'
        else:
            op, cl = '<span class="dox-ref">', '</span>'
    elif tag == 'formula': op, cl = '<span class="formula">', '</span>'
    elif tag == 'highlight': op, cl = f'<span class="hl-{attr(el.get("class",""))}">', '</span>'
    elif tag == 'htmlonly':
        parts = [esc(el.text or '')]
        for c in el: parts.append(inline(c, ctx, in_code))
        return ''.join(parts) + esc(el.tail or '')
    parts = [op, esc(el.text or '')]
    for c in el: parts.append(inline(c, ctx, in_code))
    parts.append(cl)
    parts.append(esc(el.tail or ''))
    return ''.join(parts)

def rich(el, ctx: Context):
    if el is None: return ''
    tag = el.tag
    if tag in ('briefdescription','detaileddescription'):
        out = []
        # description elements are usually para/list/simplesect/programlisting/etc.
        for c in el:
            out.append(block(c, ctx))
        return '\n'.join(x for x in out if x)
    return block(el, ctx)

def anchor_spans(aid, ctx: Context):
    if not aid: return ''
    out = f'<span id="{attr(aid)}"></span>'
    # Doxygen XML section/anchor ids are <compoundId>_1<anchorName>; HTML/guide links use <anchorName>
    if ctx.cid and aid.startswith(ctx.cid + '_1'):
        alias = aid[len(ctx.cid)+2:]
        if alias and alias != aid:
            out += f'<span id="{attr(alias)}"></span>'
    return out

def block(el, ctx: Context):
    if not isinstance(el.tag, str): return ''
    tag = el.tag
    if tag in ('sect1','sect2','sect3','sect4'):
        lvl = int(tag[-1]) + 1
        title = el.find('title')
        h = f'<h{lvl}>{inline(title, ctx).strip()}</h{lvl}>' if title is not None else ''
        rest = [block(c, ctx) for c in el if c.tag != 'title']
        return anchor_spans(el.get('id',''), ctx) + h + '\n'.join(x for x in rest if x)
    if el.get('id') and tag not in ('anchor',):
        # preserve any other explicit ids (rare)
        pre = anchor_spans(el.get('id',''), ctx)
        el.attrib.pop('id', None)
    else:
        pre = ''
    if tag == 'para':
        inner = inline(el, ctx).strip()
        return (pre + f'<p>{inner}</p>') if inner else ''
    if tag == 'simplesect':
        kind = el.get('kind','note')
        label = ADMON.get(kind, kind.title())
        return f'<div class="admonition {kind}"><p class="admonition-title">{esc(label)}</p>{rich_children(el, ctx)}</div>'
    if tag in ('itemizedlist','orderedlist'):
        t = 'ul' if tag == 'itemizedlist' else 'ol'
        items = ''.join(block(li, ctx) for li in el.findall('listitem'))
        return f'<{t} class="dox-list">{items}</{t}>'
    if tag == 'listitem':
        return f'<li>{rich_children(el, ctx)}</li>'
    if tag == 'parameterlist':
        kind = el.get('kind','param')
        items = []
        for item in el.findall('parameteritem'):
            names = ', '.join(n.text or '' for n in item.findall('parameternamelist/parametername'))
            desc = item.find('parameterdescription')
            items.append(f'<li><strong>{esc(names)}</strong> {rich_children(desc, ctx) if desc is not None else ""}</li>')
        return f'<ul class="dox-params">{"".join(items)}</ul>'
    if tag == 'programlisting':
        lines = []
        for c in el:
            if c.tag == 'codeline':
                lines.append(inline(c, ctx, True))
            else:
                lines.append(inline(c, ctx, True))
        return '<pre class="dox-programlisting"><code>' + '\n'.join(lines) + '</code></pre>'
    if tag == 'verbatim': return '<pre class="dox-verbatim"><code>' + esc(el.text or '') + '</code></pre>'
    if tag == 'heading':
        lvl = int(el.get('level','2')) + 1
        return f'<h{lvl}>{inline(el, ctx).strip()}</h{lvl}>'
    if tag in ('verbatim','pre'): return '<pre class="dox-verbatim"><code>' + esc(''.join(el.itertext())) + '</code></pre>'
    if tag == 'switch':
        return rich(el.find('.//case[@value="1"]') or el, ctx)
    if tag == 'table':
        rows = []
        for row in el.findall('row'):
            cells = ''.join(f'<td>{rich_children(entry, ctx)}</td>' for entry in row.findall('entry'))
            rows.append(f'<tr>{cells}</tr>')
        return f'<table class="dox-table">{"".join(rows)}</table>'
    if tag == 'hruler': return '<hr>'
    if tag == 'sp': return ''
    if tag == 'anchor':
        return anchor_spans(el.get('id',''), ctx) + esc(el.tail or '')
    if tag in ('internal','invariant','remark','note'): return rich_children(el, ctx)
    if tag == 'title': return ''
    # fallback: render textual/inline content
    txt = rich_children(el, ctx)
    return (pre + txt) if txt.strip() else ''

def rich_children(el, ctx):
    if el is None: return ''
    out = [inline(el, ctx)]
    for c in el:
        if c.tag in ('para','simplesect','itemizedlist','orderedlist','listitem','parameterlist','programlisting','verbatim','sect1','sect2','sect3','heading','table','switch'):
            # mixed structured children: flatten child blocks, avoid repeating child inline twice
            pass
    # simpler: if element has structured block children, render them; else inline all
    structured = [c for c in el if isinstance(c.tag,str) and c.tag in ('para','simplesect','itemizedlist','orderedlist','parameterlist','programlisting','verbatim','sect1','sect2','sect3','heading','table','switch')]
    if structured:
        # render leading inline text/other children as para then blocks
        lead = []
        if el.text and el.text.strip(): lead.append(f'<p>{esc(el.text.strip())}</p>')
        blocks=[]
        for c in el:
            if isinstance(c.tag,str) and c.tag in ('para','simplesect','itemizedlist','orderedlist','parameterlist','programlisting','verbatim','sect1','sect2','sect3','heading','table','switch'):
                blocks.append(block(c, ctx))
            elif isinstance(c.tag,str):
                t = inline(c, ctx)
                if t.strip(): blocks.append(t)
            if c.tail and c.tail.strip(): blocks.append(f'<span>{esc(c.tail.strip())}</span>')
        return ''.join(x for x in lead+blocks if x)
    return inline(el, ctx)

def member_record(m, ctx: Context):
    kind = m.get('kind','')
    name = m.findtext('name','') or ''
    mtype = (m.findtext('type') or '').strip()
    definition = (m.findtext('definition') or '').strip()
    args = (m.findtext('argsstring') or '').strip()
    qual = (m.findtext('qualifiedname') or '').strip()
    brief = rich(m.find('briefdescription'), ctx)
    detail = rich(m.find('detaileddescription'), ctx)
    params = []
    for pl in m.findall('param'):
        pname = ''.join(pl.find('declname').itertext()).strip() if pl.find('declname') is not None else ''
        ptype = ''.join(pl.find('type').itertext()).strip() if pl.find('type') is not None else ''
        pdef = ''.join(pl.find('defval').itertext()).strip() if pl.find('defval') is not None else ''
        params.append({'name':pname,'type':ptype,'default':pdef,'dir':pl.get('direction','')})
    ret = ''
    rd = m.find('detaileddescription')
    # return docs in detailed description simplesect kind=return
    for ss in m.findall('.//simplesect'):
        if ss.get('kind') in ('return','returns'):
            ret += rich_children(ss, ctx)
    loc = m.find('location')
    locrec = {'file':loc.get('file',''),'line':loc.get('line','')} if loc is not None else {}
    enumvalues = []
    for ev in m.findall('enumvalue'):
        evid = ev.get('id','')
        if ctx.cid and evid.startswith(ctx.cid + '_1'):
            evalias = evid[len(ctx.cid)+2:]
        else:
            evalias = evid.rsplit('_1',1)[-1] if '_1' in evid else ''
        enumvalues.append({'name': ev.findtext('name',''), 'value': (ev.findtext('initializer') or '').strip(),
                           'alias_id': evalias,
                           'brief': rich(ev.find('briefdescription'), ctx), 'detail': rich(ev.find('detaileddescription'), ctx)})
    signature = (m.findtext('definition') or '').strip()
    if signature:
        if args: signature = (signature + ' ' + args).strip()
    else:
        signature = ((mtype + ' ') if mtype else '') + name + ((' ' + args) if args else '')
        signature = signature.strip()
    attrs = {k:m.get(k) for k in ('virt','prot','static','const','explicit','inline','strong','mutable','noexcept') if m.get(k) is not None and m.get(k) not in ('0','no')}
    mid = m.get('id','')
    if ctx.cid and mid.startswith(ctx.cid + '_1'):
        alias_id = mid[len(ctx.cid)+2:]
    else:
        import re as _re
        am = _re.search(r'_1([0-9a-z]+)$', mid)
        alias_id = am.group(1) if am else ''
    return {
        'id': mid, 'alias_id': alias_id, 'kind': kind, 'name': name, 'qualifiedname': qual,
        'type': mtype, 'definition': definition, 'argsstring': args, 'signature': signature.strip(),
        'brief': brief, 'detail': detail, 'params': params, 'return_doc': ret,
        'enumvalues': enumvalues, 'attrs': attrs, 'location': locrec,
        'source_href': ctx.source_href(locrec.get('file',''), locrec.get('line','')),
        'initializer': (m.findtext('initializer') or '').strip(),
    }

def parse_compound(path: Path, ctx: Context, brief_only=False):
    root = ET.parse(path).getroot()
    recs = []
    for cd in root.findall('compounddef'):
        cid = cd.get('id','') or path.stem
        kind = cd.get('kind','')
        name = (cd.findtext('compoundname') or '').strip()
        ctx.cid = cid
        rec = {'id': cid, 'kind': kind, 'name': name}
        if brief_only:
            rec['brief_text'] = ' '.join(''.join(cd.find('briefdescription').itertext()).split())[:300] if cd.find('briefdescription') is not None else ''
            recs.append(rec); continue
        rec['title'] = name or cid
        rec['brief'] = rich(cd.find('briefdescription'), ctx)
        rec['detail'] = rich(cd.find('detaileddescription'), ctx)
        includes = []
        for inc in cd.findall('includes'):
            incfile = (inc.text or '').strip()
            refid = inc.get('refid','')
            includes.append({'file': incfile, 'local': inc.get('local') == 'yes', 'refid': refid, 'href': (refid + '.html') if refid in ctx.compounds else ''})
        rec['includes'] = includes
        bases = []
        for tag,key in [('basecompoundref','bases'),('derivedcompoundref','derived')]:
            items=[]
            for b in cd.findall(tag):
                items.append({'refid': b.get('refid',''), 'name': (b.text or '').strip(), 'prot': b.get('prot',''), 'virt': b.get('virt',''), 'href': (b.get('refid','') + '.html') if b.get('refid','') in ctx.compounds else ''})
            rec[key] = items
        rec['inner'] = [{'refid': ic.get('refid',''), 'kind': ic.get('kind',''), 'name': (ic.text or '').strip(), 'href': (ic.get('refid','') + '.html') if ic.get('refid','') in ctx.compounds else ''} for ic in cd.findall('innerclass') + cd.findall('innernamespace')]
        tparams = []
        tl = cd.find('templateparamlist')
        if tl is not None:
            for tp in tl.findall('param'):
                tparams.append({'type': ''.join(tp.find('type').itertext()).strip() if tp.find('type') is not None else '', 'name': ''.join(tp.find('declname').itertext()).strip() if tp.find('declname') is not None else '', 'default': ''.join(tp.find('defval').itertext()).strip() if tp.find('defval') is not None else ''})
        rec['templateparams'] = tparams
        sections = []
        for sec in cd.findall('sectiondef'):
            skind = sec.get('kind','')
            header = (sec.findtext('header') or '').strip()
            desc_el = sec.find('description')
            desc_html = rich(desc_el, ctx) if desc_el is not None else ''
            mems = [member_record(m, ctx) for m in sec.findall('memberdef')]
            if mems or desc_html or header:
                sections.append({'kind': skind, 'header': header, 'description': desc_html, 'members': mems})
        rec['sections'] = sections
        # Extra member-like blocks for class (friends etc already in sectiondef)
        loc = cd.find('location')
        rec['location'] = {'file': loc.get('file','') if loc is not None else '', 'line': loc.get('line','') if loc is not None else '', 'bodyfile': loc.get('bodyfile','') if loc is not None else '', 'bodystart': loc.get('bodystart','') if loc is not None else '', 'bodyend': loc.get('bodyend','') if loc is not None else ''}
        rec['source_href'] = ctx.source_href(rec['location'].get('file',''), rec['location'].get('line',''))
        # source listing is optional in XML (not normally present)
        recs.append(rec)
    return recs

def build_maps(xml_dir: Path):
    compounds = {}; members = {}
    for p in sorted(xml_dir.glob('*.xml')):
        if p.name in ('index.xml','Doxyfile.xml'): continue
        try:
            root = ET.parse(p).getroot()
        except Exception:
            continue
        for cd in root.findall('compounddef'):
            cid = cd.get('id','') or p.stem
            compounds[cid] = {'kind': cd.get('kind',''), 'name': (cd.findtext('compoundname') or '').strip()}
            for m in cd.findall('.//memberdef'):
                mid = m.get('id')
                if mid: members[mid] = cid
    return compounds, members

_RE_CD=re.compile(rb'<compounddef\b([^>]*)>(.*?)</compounddef>',re.S)
_RE_M=re.compile(rb'<memberdef\b([^>]*)>(.*?)</memberdef>',re.S)
_RE_REF=re.compile(rb'refid="([^"]+)"')
_RE_ATTR=re.compile(rb'\b([A-Za-z_]+)="([^"]*)"')
_RE_STRIP_BLOCKS=[re.compile(rb'<templateparamlist>.*?</templateparamlist>',re.S),
                  re.compile(rb'<param>.*?</param>',re.S),
                  re.compile(rb'<briefdescription>.*?</briefdescription>',re.S),
                  re.compile(rb'<detaileddescription>.*?</detaileddescription>',re.S),
                  re.compile(rb'<inbodydescription>.*?</inbodydescription>',re.S),
                  re.compile(rb'<enumvalue\b.*?</enumvalue>',re.S)]

def _direct_text(body: bytes, tag: bytes):
    m=re.search(rb'<'+tag+rb'(?:\s[^>]*)?>(.*?)</'+tag+rb'>',body,re.S)
    if not m: return ''
    v=m.group(1); lt=v.find(b'<')
    if lt>=0: v=v[:lt]
    return html.unescape(v.decode('utf-8','replace'))

def parse_maps_bytes(data: bytes, stem: str):
    compounds={}; members={}; refs=set(); member_sigs={}
    for cm in _RE_CD.finditer(data):
        attrs=dict(_RE_ATTR.findall(cm.group(1)))
        cid=attrs.get(b'id',stem.encode()).decode() or stem
        kind=attrs.get(b'kind',b'').decode()
        body=cm.group(2)
        cn=re.search(rb'<compoundname>(.*?)</compoundname>',body,re.S)
        name=html.unescape(cn.group(1).decode('utf-8','replace')).strip() if cn else ''
        compounds[cid]={'kind':kind,'name':name}
        for mm in _RE_M.finditer(body):
            ma=dict(_RE_ATTR.findall(mm.group(1)))
            midb=ma.get(b'id')
            if not midb: continue
            mid=midb.decode(); mk=ma.get(b'kind',b'').decode(); mb=mm.group(2)
            clean=mb
            for pat in _RE_STRIP_BLOCKS: clean=pat.sub(b'',clean)
            sig_parts=[mk, _direct_text(clean,b'name'), _direct_text(clean,b'qualifiedname'),
                       _direct_text(clean,b'type'), _direct_text(clean,b'definition'), _direct_text(clean,b'argsstring')]
            members[mid]=cid
            member_sigs[mid]=hashlib.blake2b('\x1f'.join(sig_parts).encode('utf-8','replace'), digest_size=8).hexdigest()
    refs=set(x.decode() for x in _RE_REF.findall(data))
    return compounds, members, refs, member_sigs

def parse_file_maps(path: Path):
    try:
        return parse_maps_bytes(Path(path).read_bytes(), Path(path).stem)
    except Exception:
        return {}, {}, set(), {}

def _hash_file(p: Path):
    h=hashlib.blake2b(digest_size=16)
    with open(p,'rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
    return h.hexdigest()

def _map_diff_symbols(old, new):
    changed=set()
    for key in ('compounds','members','member_sigs'):
        a=old.get(key,{}) or {}; b=new.get(key,{}) or {}
        for k in set(a)|set(b):
            if a.get(k)!=b.get(k): changed.add(k)
    return changed

def _index_from_maps(maps):
    index={}
    for name, ent in maps.items():
        for cid, meta in ent.get('compounds',{}).items():
            index[cid]={'kind':meta.get('kind',''),'name':meta.get('name',''),'xml':name}
    return index



_PAR_OLD_HASH = {}

def _hash_bytes(data: bytes):
    return hashlib.blake2b(data, digest_size=16).hexdigest()

def _par_maps(path_str):
    from pathlib import Path as _P
    p = _P(path_str); st = p.stat(); data = p.read_bytes(); h = _hash_bytes(data)
    if _PAR_OLD_HASH.get(p.name) == h:
        return (p.name, st.st_size, st.st_mtime_ns, st.st_ctime_ns, h, None, None, None, None)
    c, m, refs, ms = parse_maps_bytes(data, p.stem)
    return (p.name, st.st_size, st.st_mtime_ns, st.st_ctime_ns, h, c, m, sorted(refs), ms)

_PAR_CTX = None
_PAR_OUT = None

def _par_extract(path_str):
    from pathlib import Path as _P
    p = _P(path_str)
    cnt = 0
    for rec in parse_compound(p, _PAR_CTX, brief_only=False):
        fp = _PAR_OUT / (rec['id'] + '.json')
        data = json.dumps(rec, ensure_ascii=False, separators=(',', ':'))
        tmp = fp.with_name(fp.name + f'.tmp{os.getpid()}')
        tmp.write_text(data, encoding='utf-8'); os.replace(tmp, fp); cnt += 1
    return cnt

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xml', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--source-url', default='')
    ap.add_argument('--only-index', action='store_true')
    ap.add_argument('--hash', action='store_true')
    ap.add_argument('--jobs', type=int, default=0)
    args = ap.parse_args()
    xml = Path(args.xml); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    index_path = out / '_index.json'; state_path = out / '_state.pkl'; maps_path = out / '_maps.pkl'; refs_path = out / '_refs.pkl'
    files = [p for p in sorted(xml.glob('*.xml')) if p.name not in ('index.xml','Doxyfile.xml')]
    old_state = {}
    if state_path.exists():
        try: old_state = pickle.loads(state_path.read_bytes()) or {}
        except Exception: old_state = {}
    elif (out/'_state.json').exists():
        try:
            raw = json.loads((out/'_state.json').read_text()) or {}
            old_state = {k: [v[0], v[1], v[2] if len(v)>2 else 0, None] for k, v in raw.items() if isinstance(v,list) and len(v)>=2}
        except Exception: old_state = {}
    new_state = {}; candidates = []
    for p in files:
        st=p.stat(); sig=[st.st_size, st.st_mtime_ns, st.st_ctime_ns]
        prev=old_state.get(p.name)
        new_state[p.name]=[sig[0], sig[1], sig[2], prev[3] if prev and len(prev)>3 else None]
        if not prev or prev[:3] != sig: candidates.append(p.name)
    if not candidates and not args.only_index and index_path.exists() and maps_path.exists():
        print(json.dumps({'seconds':round(time.perf_counter()-t0,3),'compounds':0,'written':0,'unchanged':0,'skipped':True}))
        return
    old_maps = {}
    if maps_path.exists() and not args.only_index:
        try: old_maps = pickle.loads(maps_path.read_bytes()).get('xml', {}) or {}
        except Exception: old_maps = {}
    elif (out/'_maps.json').exists() and not args.only_index:
        try: old_maps = json.loads((out/'_maps.json').read_text()).get('xml', {}) or {}
        except Exception: old_maps = {}
    if args.only_index:
        new_maps=dict(old_maps)
        for p in files:
            if p.name in old_maps and p.name not in candidates: continue
            c,m,refs,ms=parse_file_maps(p)
            new_maps[p.name]={'compounds':c,'members':m,'member_sigs':ms}
            new_state[p.name][3]=_hash_file(p)
        compounds={}; members={}
        for ent in new_maps.values():
            compounds.update(ent.get('compounds',{})); members.update(ent.get('members',{}))
        ctx=Context(compounds, members, args.source_url)
        index={}
        for p in files:
            for rec in parse_compound(p, ctx, brief_only=True):
                index[rec['id']]={'kind':rec['kind'],'name':rec['name'],'brief':rec.get('brief_text',''),'xml':p.name}
        index_path.write_text(json.dumps({'compounds':index}, ensure_ascii=False, separators=(',',':')))
        state_path.write_bytes(pickle.dumps(new_state, protocol=4))
        print(json.dumps({'seconds':round(time.perf_counter()-t0,3),'compounds':len(index),'written':0,'unchanged':0,'only_index':True}))
        return
    new_maps = dict(old_maps)
    old_refs = None
    new_refs = {}
    maps_changed = False; changed_symbols=set(); content_changed=set(); refs_changed=False
    current_names={p.name for p in files}
    for name in list(old_maps):
        if name not in current_names:
            maps_changed=True
            ent=old_maps[name]
            changed_symbols |= set(ent.get('compounds',{})) | set(ent.get('members',{})) | set(ent.get('member_sigs',{}))
            del new_maps[name]
    cand_paths=[p for p in files if p.name in candidates]
    jobs = args.jobs or min(4, os.cpu_count() or 1)
    map_results=None
    if len(cand_paths)>8 and jobs>1:
        global _PAR_OLD_HASH
        _PAR_OLD_HASH={n:(old_state.get(n) or [None]*4)[3] for n in candidates}
        import multiprocessing as mp
        with mp.get_context('fork').Pool(processes=min(jobs,len(cand_paths))) as pool:
            map_results=pool.map(_par_maps,[str(p) for p in cand_paths],chunksize=8)
    def _apply_map_result(name,size,mtime,ctime,h,c,m,refs,ms):
        nonlocal maps_changed
        if c is None:
            new_state[name]=[size,mtime,ctime,h]
            return
        ent={'compounds':c,'members':m,'member_sigs':ms}
        old=old_maps.get(name)
        new_maps[name]=ent
        new_refs[name]=sorted(refs)
        new_state[name]=[size,mtime,ctime,h]
        content_changed.add(name)
        if old is None or old.get('compounds')!=c or old.get('members')!=m or old.get('member_sigs')!=ms:
            maps_changed=True
            changed_symbols.update(_map_diff_symbols(old or {}, ent))
    if map_results is not None:
        for r in map_results: _apply_map_result(*r)
    else:
        for p in cand_paths:
            st=p.stat(); data=p.read_bytes(); h=_hash_bytes(data)
            prev=old_state.get(p.name)
            if prev and len(prev)>3 and prev[3] == h and p.name in old_maps:
                new_state[p.name]=[st.st_size, st.st_mtime_ns, st.st_ctime_ns, h]
                continue
            c,m,refs,ms=parse_maps_bytes(data,p.stem)
            _apply_map_result(p.name,st.st_size,st.st_mtime_ns,st.st_ctime_ns,h,c,m,refs,ms)
    if not content_changed and not any(name not in current_names for name in old_maps):
        state_path.write_bytes(pickle.dumps(new_state, protocol=4))
        print(json.dumps({'seconds':round(time.perf_counter()-t0,3),'compounds':0,'written':0,'unchanged':0,'content_same':True}))
        return
    extract_dirty=set(content_changed)
    if changed_symbols:
        if refs_path.exists():
            try: old_refs = pickle.loads(refs_path.read_bytes()).get('xml', {}) or {}
            except Exception: old_refs = {}
        else: old_refs = {}
        all_refs=dict(old_refs); all_refs.update(new_refs)
        for name, refs in all_refs.items():
            if name in extract_dirty: continue
            if any(r in changed_symbols for r in refs):
                extract_dirty.add(name)
    compounds={}; members={}
    for ent in new_maps.values():
        compounds.update(ent.get('compounds',{})); members.update(ent.get('members',{}))
    ctx = Context(compounds, members, args.source_url)
    t_map = time.perf_counter()
    written = 0; unchanged = 0
    if not maps_changed and index_path.exists() and not any(name not in current_names for name in old_maps):
        # Documentation-only edit: index and maps are unchanged; only changed XML compounds are rewritten.
        for p in files:
            if p.name not in extract_dirty: continue
            for rec in parse_compound(p, ctx, brief_only=False):
                fp = out / (rec['id'] + '.json'); data = json.dumps(rec, ensure_ascii=False, separators=(',', ':'))
                tmp = fp.with_name(fp.name + '.tmp'); tmp.write_text(data, encoding='utf-8'); os.replace(tmp, fp); written += 1
        state_path.write_bytes(pickle.dumps(new_state, protocol=4))
        print(json.dumps({'seconds':round(time.perf_counter()-t0,3),'compounds':len(new_maps),'written':written,'unchanged':0,'reparsed_xml':len(extract_dirty),'maps_changed':False}))
        return
    old_cids=set()
    for ent in old_maps.values(): old_cids |= set(ent.get('compounds',{}))
    index = _index_from_maps(new_maps)
    new_cids=set(index)
    todo = [p for p in files if p.name in extract_dirty or p.name not in old_maps]
    for p in files:
        if p.name in old_maps and p.name not in extract_dirty:
            unchanged += len(old_maps[p.name].get('compounds',{}))
    jobs = args.jobs or min(4, os.cpu_count() or 1)
    if len(todo) > 8 and jobs > 1:
        global _PAR_CTX, _PAR_OUT
        _PAR_CTX = ctx; _PAR_OUT = out
        import multiprocessing as mp
        mpctx = mp.get_context('fork')
        with mpctx.Pool(processes=min(jobs, len(todo))) as pool:
            for cnt in pool.imap_unordered(_par_extract, [str(p) for p in todo], chunksize=8):
                written += cnt
    else:
        for p in todo:
            for rec in parse_compound(p, ctx, brief_only=False):
                cid = rec['id']
                fp = out / (cid + '.json'); data = json.dumps(rec, ensure_ascii=False, separators=(',', ':'))
                tmp = fp.with_name(fp.name + '.tmp'); tmp.write_text(data, encoding='utf-8'); os.replace(tmp, fp); written += 1
    for cid in old_cids - new_cids:
        try: (out / (cid + '.json')).unlink()
        except FileNotFoundError: pass
    index_path.write_text(json.dumps({'compounds': index}, ensure_ascii=False, separators=(',',':')))
    maps_path.write_bytes(pickle.dumps({'xml': new_maps}, protocol=4))
    refs_all = {}
    if refs_path.exists():
        try: refs_all = pickle.loads(refs_path.read_bytes()).get('xml', {}) or {}
        except Exception: refs_all = {}
    refs_all.update(new_refs)
    for name in list(refs_all):
        if name not in current_names: refs_all.pop(name, None)
    refs_path.write_bytes(pickle.dumps({'xml': refs_all}, protocol=4))
    state_path.write_bytes(pickle.dumps(new_state, protocol=4))
    print(json.dumps({'seconds':round(time.perf_counter()-t0,3),'map_seconds':round(t_map-t0,3),'extract_seconds':round(time.perf_counter()-t_map,3),'jobs':jobs,'compounds':len(index),'written':written,'unchanged':unchanged,'reparsed_xml':len(extract_dirty),'maps_changed':maps_changed}))

if __name__ == '__main__': main()
