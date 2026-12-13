"""Check that every legal/support page kept its text: compare old content words to the new page's words."""
import os, re, sys, difflib
from bs4 import BeautifulSoup
ORIG, NEW = sys.argv[1], sys.argv[2]
def words(t):
    t = t.replace(' ', ' ')
    return re.findall(r"[A-Za-z0-9@$%€£'’.\-]+", t)
def old_text(path):
    s = BeautifulSoup(open(path, encoding='utf-8').read(), 'lxml')
    root = s.find('main') or s.find('div', class_='legal-page') or s.find('div', class_='container') or s.body
    parts = []
    hero = s.find('header', class_='doc-hero')
    if hero is not None and not root.find('header', class_='doc-hero'):
        parts.append(hero)
    parts.append(root)
    txt = []
    for p in parts:
        for t in p.find_all(['script', 'style', 'noscript', 'svg', 'nav', 'footer', 'button', 'form']):
            t.decompose()
        for t in p.find_all(class_=lambda c: c and any(x in c for x in ['toc', 'back-link', 'site-header', 'rays', 'peek'])):
            t.decompose()
        for t in p.find_all(attrs={'aria-hidden': 'true'}):
            t.decompose()
        txt.append(p.get_text(' ', strip=True))
    return ' '.join(txt)
def new_text(path):
    s = BeautifulSoup(open(path, encoding='utf-8').read(), 'lxml')
    head = s.find('header', class_='doc-head')
    art = s.find('article', class_='prose')
    h1 = head.find('h1').get_text(' ', strip=True) if head else ''
    meta = head.find(class_='doc-meta') if head else None
    return ' '.join([h1, meta.get_text(' ', strip=True) if meta else '', art.get_text(' ', strip=True) if art else ''])
bad = 0; total = 0
for dp, dn, fn in os.walk(os.path.join(ORIG, 'apps')):
    for f in fn:
        if not f.endswith('.html'): continue
        rel = os.path.relpath(os.path.join(dp, f), ORIG)
        parts = rel.split(os.sep)
        if len(parts) == 3 and parts[2] in ('index.html', '404.html'): continue
        total += 1
        a = words(old_text(os.path.join(ORIG, rel)))
        b = words(new_text(os.path.join(NEW, rel)))
        sm = difflib.SequenceMatcher(a=[w.lower() for w in a], b=[w.lower() for w in b], autojunk=False)
        missing = []
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op in ('delete', 'replace') and (i2 - i1) >= 1:
                missing.append(' '.join(a[i1:i2]))
        miss_words = sum(len(m.split()) for m in missing)
        status = 'OK ' if miss_words == 0 else 'CHK'
        if miss_words: bad += 1
        print(f'{status} {rel:50s} old={len(a):5d} new={len(b):5d} missing={miss_words}' + ('' if not missing else '  -> ' + ' | '.join(m[:80] for m in missing[:6])))
print(f'\n{total} documents checked, {bad} with differences')
