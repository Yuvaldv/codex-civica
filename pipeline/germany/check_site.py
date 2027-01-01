#!/usr/bin/env python3
"""Checks every link and anchor on the German pages of the built site, leftover marks, and noindex.

  python pipeline/germany/check_site.py      after "npm run build" in site/
"""
import html
import re
import sys
from pathlib import Path

B = Path(__file__).resolve().parents[2] / 'site/build'
bad, n, ids, marks, listed, raw = {}, 0, {}, [], [], []
def idsof(p):
    if p not in ids: ids[p]=set(re.findall(r'\bid="?([^"\s>]+)',p.read_text('utf-8')))
    return ids[p]
for c in ('laws','regulations','notices','guidelines','extension-orders','treaties','states','state-laws','state-regulations','state-guidelines','state-treaties','municipal'):
    for f in (B/c/'germany').glob('*.html'):
        t=f.read_text('utf-8')
        if '@@' in t: marks.append(f.name)
        if re.search(r'<img [^>]*>\s*\n\s*- |<p>\*\*[^*<\n]*\*\* <span id="?fn-',t): raw.append(f.name)
        if 'noindex' not in t: listed.append(f.name)
        for m in re.findall(r'(?:href|src)="?([^"\s>]+)',t):
            u=html.unescape(m)
            if u.startswith('#'): p=f; a=u[1:]
            elif u.startswith('/') and not u.startswith('//'):
                x,_,a=u.partition('#'); x=x.split('?')[0].strip('/'); p=next((q for q in (B/x,B/(x+'.html'),B/x/'index.html') if q.is_file()),None)
            else: continue
            n+=1
            if p is None or (a and p.suffix=='.html' and a not in idsof(p)): bad.setdefault(u,f.name)
print(n, 'links;', len(bad), 'bad', list(bad.items())[:15])
print(len(marks), 'pages with leftover marks', marks[:5])
print(len(listed), 'pages without noindex', listed[:5])
print(len(raw), 'pages with Markdown left as it is', raw[:9])
sys.exit(1 if bad or marks or listed or raw or not n else 0)
