"""Crawl every generated page on the local preview server and check links, images, CSS and in-page anchors."""
import os, re, sys, urllib.request, urllib.parse
from bs4 import BeautifulSoup
ROOT = sys.argv[1]
PORT = 8765
def host_for(url):
    u = urllib.parse.urlparse(url)
    return u.hostname
def to_local(url):
    u = urllib.parse.urlparse(url)
    h = u.hostname or ''
    if h == 'ashbuild.app' or h == 'www.ashbuild.app':
        return f'http://localhost:{PORT}{u.path or "/"}'
    if h.endswith('.ashbuild.app'):
        return f'http://{h[:-len(".ashbuild.app")]}.localhost:{PORT}{u.path or "/"}'
    return None
cache = {}
def fetch(url):
    if url in cache: return cache[url]
    u = urllib.parse.urlparse(url)
    req = urllib.request.Request(f'http://127.0.0.1:{PORT}{u.path or "/"}', headers={'Host': u.netloc})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            body = r.read(); res = (r.status, body)
    except urllib.error.HTTPError as e:
        res = (e.code, b'')
    except Exception as e:
        res = (0, str(e).encode())
    cache[url] = res
    return res
pages = []
for dp, dn, fn in os.walk(ROOT):
    if '.git' in dp or '/media' in dp or '/ui' in dp: continue
    for f in fn:
        if f.endswith('.html'):
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            parts = rel.split(os.sep)
            if parts[0] == 'apps' and len(parts) >= 3:
                url = f'http://{parts[1]}.localhost:{PORT}/' + '/'.join(parts[2:])
            elif len(parts) == 1:
                url = f'http://localhost:{PORT}/' + rel
            else:
                continue
            pages.append(url.replace('index.html', ''))
problems = 0; checked = 0
ext_links = set()
for page in sorted(pages):
    st, body = fetch(page)
    if st != 200:
        print('PAGE', st, page); problems += 1; continue
    s = BeautifulSoup(body, 'lxml')
    ids = {t.get('id') for t in s.find_all(attrs={'id': True})}
    refs = [(t.name, t.get('href')) for t in s.find_all(['a', 'link'], href=True)] + [(t.name, t.get('src')) for t in s.find_all(['img', 'script'], src=True)]
    for tag, ref in refs:
        if not ref or ref.startswith(('mailto:', 'tel:', 'javascript:', 'data:')): continue
        if ref.startswith('#'):
            if ref[1:] and ref[1:] not in ids:
                print('ANCHOR', page, ref); problems += 1
            continue
        absu = urllib.parse.urljoin(page, ref)
        if absu.startswith('https://'):
            loc = to_local(absu)
            if not loc:
                ext_links.add(absu); continue
            absu = loc
        target, _, frag = absu.partition('#')
        st2, body2 = fetch(target)
        checked += 1
        if st2 != 200:
            print('BROKEN', st2, page, '->', ref); problems += 1
        elif frag and target.rstrip('/') != page.rstrip('/'):
            s2 = BeautifulSoup(body2, 'lxml')
            if not s2.find(id=frag):
                print('ANCHOR', page, '->', ref); problems += 1
print(f'{len(pages)} pages, {checked} references checked, {problems} problems')
print('external links:', len(ext_links))
for e in sorted(ext_links): print('  ', e)
