#!/usr/bin/env python3
"""Pre-render OpenUSD API compound main HTML for the Nift shell template."""
from __future__ import annotations


def _esc(s):
    return (str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


def _attr(s):
    return (_esc(s).replace('"', '&quot;').replace("'", '&#39;'))


def render_main(d):
    kind = _esc(d.get('kind', ''))
    loc = d.get('location') or {}
    file = loc.get('file', '')
    line = loc.get('line', '')
    src = d.get('source_href', '')
    if file:
        if src:
            inner = f'<a href="{_attr(src)}">{_esc(file)}'
            if line:
                inner += f':{_esc(line)}'
            inner += '</a>'
        else:
            inner = _esc(file)
            if line:
                inner += f':{_esc(line)}'
        kicker = f'{kind} · {inner}'
    else:
        kicker = kind + ' '
    out = []
    out.append('<span id="details"></span>\n')
    out.append(f'    <p class="api-kicker">{kicker}</p>\n')
    out.append(f'    <h1>{_esc(d.get("name", ""))}</h1>\n')
    tps = d.get('templateparams') or []
    if tps:
        parts = []
        for t in tps:
            s = f'{_esc(t.get("type", ""))} {_esc(t.get("name", ""))}'
            if t.get('default'):
                s += f' = {_esc(t.get("default", ""))}'
            parts.append(s)
        out.append(f'    <p class="api-template">template&lt;{' '.join(parts)}&gt;</p>\n')
    out.append(f'    <div class="api-brief">{d.get("brief", "")}</div>\n')
    out.append(f'    {d.get("detail", "")}\n')
    bases = d.get('bases') or []
    if bases:
        out.append('<section><h2>Inherits</h2><ul class="api-refs">')
        for b in bases:
            if b.get('href'):
                s = f'<a href="{_attr(b.get("href", ""))}">{_esc(b.get("name", ""))}</a>'
            else:
                s = _esc(b.get('name', ''))
            out.append(f'<li>{s} <span class="api-mod">{_esc(b.get("prot", ""))}</span></li>')
        out.append('</ul></section>\n')
    derived = d.get('derived') or []
    if derived:
        out.append('<section><h2>Inherited by</h2><ul class="api-refs">')
        for b in derived:
            if b.get('href'):
                s = f'<a href="{_attr(b.get("href", ""))}">{_esc(b.get("name", ""))}</a>'
            else:
                s = _esc(b.get('name', ''))
            out.append(f'<li>{s}</li>')
        out.append('</ul></section>\n')
    inner = d.get('inner') or []
    if inner:
        out.append('<section><h2>Nested Types</h2><ul class="api-refs">')
        for it in inner:
            if it.get('href'):
                s = f'<a href="{_attr(it.get("href", ""))}">{_esc(it.get("name", ""))}</a>'
            else:
                s = _esc(it.get('name', ''))
            out.append(f'<li>{s} <span class="api-mod">{_esc(it.get("kind", ""))}</span></li>')
        out.append('</ul></section>\n')
    includes = d.get('includes') or []
    if includes:
        out.append('<section><h2>Included Files</h2><ul class="api-refs">')
        for inc in includes:
            code = f'<code>{_esc(inc.get("file", ""))}</code>'
            if inc.get('href'):
                s = f'<a href="{_attr(inc.get("href", ""))}">{code}</a>'
            else:
                s = code
            out.append(f'<li>{s}</li>')
        out.append('</ul></section>\n')
    for sec in d.get('sections') or []:
        sk = _esc(sec.get('kind', ''))
        out.append(f'<section class="member-section" aria-label="{sk}">')
        if sec.get('header'):
            out.append(f'<h2 id="sec-{sk}">{_esc(sec.get("header", ""))}</h2>')
        else:
            out.append(f'<h2 id="sec-{sk}">{sk}</h2>')
        if sec.get('description'):
            out.append(f'<div class="section-description">{sec.get("description", "")}</div>')
        for m in sec.get('members') or []:
            out.append(f'<article class="member" id="{_attr(m.get("id", ""))}">')
            if m.get('alias_id'):
                out.append(f'<span id="{_attr(m.get("alias_id", ""))}"></span>')
            out.append(f'  <div class="member-head"><span class="member-kind">{_esc(m.get("kind", ""))}</span>')
            if m.get('source_href'):
                out.append(f' <a class="source-link" href="{_attr(m.get("source_href", ""))}">source</a>')
            out.append('</div>\n')
            out.append(f'  <pre class="member-signature"><code>{_esc(m.get("signature", ""))}</code></pre>\n')
            if m.get('initializer'):
                out.append(f'  <p class="member-init">Initializer: <code>{_esc(m.get("initializer", ""))}</code></p>\n')
            out.append(f'  {m.get("brief", "")}\n')
            out.append(f'  {m.get("detail", "")}\n')
            params = m.get('params') or []
            if params:
                out.append('  <dl class="member-params">')
                for p in params:
                    out.append('<dt>')
                    if p.get('type'):
                        out.append(f'<code>{_esc(p.get("type", ""))}</code> ')
                    out.append(f'<strong>{_esc(p.get("name", ""))}</strong>')
                    if p.get('default'):
                        out.append(f' = <code>{_esc(p.get("default", ""))}</code>')
                    out.append('</dt><dd>')
                    if p.get('dir'):
                        out.append(f'<span class="api-mod">{_esc(p.get("dir", ""))}</span>')
                    out.append('</dd>')
                out.append('</dl>\n')
            out.append(f'  {m.get("return_doc", "")}\n')
            evs = m.get('enumvalues') or []
            if evs:
                out.append('  <table class="enum-values"><caption>Enumerator values</caption><thead><tr><th>Name</th><th>Value</th><th>Description</th></tr></thead><tbody>')
                for e in evs:
                    aid = e.get('alias_id', '')
                    if aid:
                        out.append(f'<tr id="{_attr(aid)}">')
                    else:
                        out.append('<tr>')
                    if aid:
                        out.append(f'<span id="{_attr(aid)}"></span>')
                    out.append(f'<td><code>{_esc(e.get("name", ""))}</code></td><td>')
                    if e.get('value'):
                        out.append(f'<code>{_esc(e.get("value", ""))}</code>')
                    out.append(f'</td><td>{e.get("brief", "")}{e.get("detail", "")}</td></tr>')
                out.append('</tbody></table>')
            out.append('</article>\n')
        out.append('</section>\n')
    out.append(f'    <footer class="doc-footer"><p>OpenUSD {_esc(d.get("label", ""))} C++ API · Doxygen XML extraction + Nift templates · TOST 1.0 / Apache-2.0 · <a href="/index.html">OpenUSD guides</a></p></footer>')
    return ''.join(out)


def render_main_faithful(d):
    kind = _esc(d.get('kind', ''))
    loc = d.get('location') or {}
    file = loc.get('file', '')
    line = loc.get('line', '')
    src = d.get('source_href', '')
    if file:
        if src:
            inner = f'<a href="{_attr(src)}">{_esc(file)}'
            if line:
                inner += f':{_esc(line)}'
            inner += '</a>'
        else:
            inner = _esc(file)
            if line:
                inner += f':{_esc(line)}'
        kicker = f'{kind} · {inner}'
    else:
        kicker = kind
    out = ['<span id="details"></span>\n', f'<p class="api-kicker">{kicker}</p>\n', f'<h1>{_esc(d.get("name", ""))}</h1>\n']
    tps = d.get('templateparams') or []
    if tps:
        parts = []
        for t in tps:
            s = f'{_esc(t.get("type", ""))} {_esc(t.get("name", ""))}'
            if t.get('default'):
                s += f' = {_esc(t.get("default", ""))}'
            parts.append(s)
        out.append(f'<p class="api-template">template&lt;{" ".join(parts)}&gt;</p>\n')
    out.append(f'{d.get("brief", "")}\n')
    out.append(f'{d.get("detail", "")}\n')
    bases = d.get('bases') or []
    if bases:
        out.append('<h2>Inherits</h2><ul class="api-refs">')
        for b in bases:
            s = f'<a href="{_attr(b.get("href", ""))}">{_esc(b.get("name", ""))}</a>' if b.get('href') else _esc(b.get('name', ''))
            out.append(f'<li>{s} <span class="api-mod">{_esc(b.get("prot", ""))}</span></li>')
        out.append('</ul>\n')
    derived = d.get('derived') or []
    if derived:
        out.append('<h2>Inherited by</h2><ul class="api-refs">')
        for b in derived:
            s = f'<a href="{_attr(b.get("href", ""))}">{_esc(b.get("name", ""))}</a>' if b.get('href') else _esc(b.get('name', ''))
            out.append(f'<li>{s}</li>')
        out.append('</ul>\n')
    inner = d.get('inner') or []
    if inner:
        out.append('<h2>Nested / Inner Types</h2><ul class="api-refs">')
        for it in inner:
            s = f'<a href="{_attr(it.get("href", ""))}">{_esc(it.get("name", ""))}</a>' if it.get('href') else _esc(it.get('name', ''))
            out.append(f'<li>{s} <span class="api-mod">{_esc(it.get("kind", ""))}</span></li>')
        out.append('</ul>\n')
    includes = d.get('includes') or []
    if includes:
        out.append('<h2>Included Files</h2><ul class="api-refs">')
        for inc in includes:
            code = f'<code>{_esc(inc.get("file", ""))}</code>'
            s = f'<a href="{_attr(inc.get("href", ""))}">{code}</a>' if inc.get('href') else code
            out.append(f'<li>{s}</li>')
        out.append('</ul>\n')
    for sec in d.get('sections') or []:
        sk = _esc(sec.get('kind', ''))
        out.append('<section class="member-section">')
        if sec.get('header'):
            out.append(f'<h2 id="sec-{sk}">{_esc(sec.get("header", ""))}</h2>\n')
        else:
            out.append(f'<h2 id="sec-{sk}">{sk}</h2>\n')
        if sec.get('description'):
            out.append(f'<div class="section-description">{sec.get("description", "")}</div>\n')
        for m in sec.get('members') or []:
            out.append(f'<article class="member" id="{_attr(m.get("id", ""))}">')
            if m.get('alias_id'):
                out.append(f'<span id="{_attr(m.get("alias_id", ""))}"></span>')
            out.append(f'  <div class="member-head"><span class="member-kind">{_esc(m.get("kind", ""))}</span>')
            if m.get('source_href'):
                out.append(f' <a class="source-link" href="{_attr(m.get("source_href", ""))}">source</a>')
            out.append('</div>\n')
            out.append(f'  <pre class="member-signature"><code>{_esc(m.get("signature", ""))}</code></pre>\n')
            if m.get('initializer'):
                out.append(f'  <p class="member-init">Initializer: <code>{_esc(m.get("initializer", ""))}</code></p>\n')
            out.append(f'  {m.get("brief", "")}\n')
            out.append(f'  {m.get("detail", "")}\n')
            params = m.get('params') or []
            if params:
                out.append('  <dl class="member-params">')
                for p in params:
                    out.append('<dt>')
                    if p.get('type'):
                        out.append(f'<code>{_esc(p.get("type", ""))}</code> ')
                    out.append(f'<strong>{_esc(p.get("name", ""))}</strong>')
                    if p.get('default'):
                        out.append(f' = <code>{_esc(p.get("default", ""))}</code>')
                    out.append('</dt><dd>')
                    if p.get('dir'):
                        out.append(f'<span class="api-mod">{_esc(p.get("dir", ""))}</span>')
                    out.append('</dd>')
                out.append('</dl>\n')
            out.append(f'  {m.get("return_doc", "")}\n')
            evs = m.get('enumvalues') or []
            if evs:
                out.append('  <table class="enum-values"><caption>Enumerator values</caption><thead><tr><th>Name</th><th>Value</th><th>Description</th></tr></thead><tbody>')
                for e in evs:
                    aid = e.get('alias_id', '')
                    out.append(f'<tr id="{_attr(aid)}">' if aid else '<tr>')
                    if aid:
                        out.append(f'<span id="{_attr(aid)}"></span>')
                    out.append(f'<td><code>{_esc(e.get("name", ""))}</code></td><td>')
                    if e.get('value'):
                        out.append(f'<code>{_esc(e.get("value", ""))}</code>')
                    out.append(f'</td><td>{e.get("brief", "")}{e.get("detail", "")}</td></tr>')
                out.append('</tbody></table>')
            out.append('</article>\n')
        out.append('</section>\n')
    out.append('<footer class="api-foot"><p>OpenUSD C++ API · Doxygen XML extraction + Nift templates · TOST 1.0 / Apache-2.0 · <a href="/index.html">OpenUSD documentation</a></p></footer>')
    return ''.join(out)
