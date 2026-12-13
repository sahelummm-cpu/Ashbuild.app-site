#!/usr/bin/env python3
"""Ash Build site generator.

Reads the pristine copy of the old site (ORIG) for legal text and images,
reads data/*.yaml for page content, and writes the new site into OUT (the repo).
Legal documents keep their original text; only the layout around them changes.
"""
import os, re, sys, json, shutil, hashlib, html, copy, colorsys
import yaml
from bs4 import BeautifulSoup, Comment, NavigableString, Tag
from jinja2 import Environment, FileSystemLoader
from PIL import Image

GEN = os.path.dirname(os.path.abspath(__file__))
ORIG = os.environ.get('ASH_ORIG', '/home/claude/orig')
OUT = os.environ.get('ASH_OUT', '/home/claude/ashbuild.app-site')
YEAR = 2026

# ───────────────────────── colour helpers ─────────────────────────
def hex2rgb(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

def rgb2hex(rgb):
    return '#%02x%02x%02x' % tuple(max(0, min(255, round(c))) for c in rgb)

def lum(h):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = hex2rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)

def contrast(a, b):
    la, lb = lum(a), lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)

def shade_to_contrast(color, bg, target=4.6):
    """Darken (on light bg) or lighten (on dark bg) a colour until it reaches target contrast."""
    r, g, b = [c / 255 for c in hex2rgb(color)]
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    dark_bg = lum(bg) < 0.25
    for _ in range(100):
        if contrast(rgb2hex([c * 255 for c in colorsys.hls_to_rgb(h, l, s)]), bg) >= target:
            break
        l = min(1, l + 0.02) if dark_bg else max(0, l - 0.02)
    return rgb2hex([c * 255 for c in colorsys.hls_to_rgb(h, l, s)])

def rgba(h, a):
    r, g, b = hex2rgb(h)
    return f'rgba({r},{g},{b},{a})'

# ───────────────────────── io helpers ─────────────────────────
def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

def load_yaml(p):
    with open(p, encoding='utf-8') as f:
        return yaml.safe_load(f)

# ───────────────────────── images ─────────────────────────
class Media:
    """Makes resized copies of images inside each site folder (media/)."""
    def __init__(self):
        self.made = []

    def derive(self, src_abs, dst_abs, max_w=None, max_h=None, fmt='webp', quality=82, square=None):
        if not os.path.exists(dst_abs) or os.path.getmtime(dst_abs) < os.path.getmtime(src_abs):
            im = Image.open(src_abs)
            im.load()
            has_alpha = im.mode in ('RGBA', 'LA', 'P') and ('A' in im.getbands() or 'transparency' in im.info)
            im = im.convert('RGBA' if has_alpha else 'RGB')
            if square:
                im = im.resize((square, square), Image.LANCZOS)
            else:
                w, h = im.size
                scale = min(1.0, (max_w or w) / w, (max_h or h) / h)
                if scale < 1:
                    im = im.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
            os.makedirs(os.path.dirname(dst_abs), exist_ok=True)
            if fmt == 'webp':
                im.save(dst_abs, 'WEBP', quality=quality, method=6)
            elif fmt == 'png':
                if im.mode == 'RGBA' and not has_alpha:
                    im = im.convert('RGB')
                im.save(dst_abs, 'PNG')
            elif fmt == 'jpg':
                im.convert('RGB').save(dst_abs, 'JPEG', quality=quality, optimize=True, progressive=True)
            self.made.append(dst_abs)
        with Image.open(dst_abs) as im2:
            return im2.size

MEDIA = Media()

def app_src(app, rel):
    """Absolute path of an original asset of an app (falls back to repo root for shared assets)."""
    if rel.startswith('/'):
        return os.path.join(ORIG, rel.lstrip('/'))
    return os.path.join(ORIG, 'apps', app['slug'], rel)

def site_image(app, rel, max_w, name=None, fmt='webp', quality=82, max_h=None):
    """Return (url, w, h) of an optimised copy of an app image, stored in apps/<slug>/media/."""
    src = app_src(app, rel)
    if not os.path.exists(src):
        raise FileNotFoundError(f"{app['slug']}: missing image {rel}")
    stem = name or os.path.splitext(os.path.basename(rel))[0]
    with Image.open(src) as im:
        w, h = im.size
        is_small_webp = src.endswith('.webp') and w <= max_w and os.path.getsize(src) < 160_000
    if is_small_webp and not rel.startswith('/'):
        return '/' + rel, w, h
    out_name = f'{stem}-{min(w, max_w)}.{fmt}'
    dst = os.path.join(OUT, 'apps', app['slug'], 'media', out_name)
    W, H = MEDIA.derive(src, dst, max_w=max_w, max_h=max_h, fmt=fmt, quality=quality)
    return f'/media/{out_name}', W, H

# ───────────────────────── document extraction ─────────────────────────
DOC_KINDS = [
    # (key, relative paths that belong to it, tab label, short label)
    ('privacy', ['privacy/index.html', 'policy/index.html', 'privacy.html', 'policy.html'], 'Privacy policy', 'Privacy'),
    ('terms', ['terms/index.html', 'terms.html'], 'Terms of use', 'Terms'),
    ('support', ['support/index.html', 'support.html'], 'Support', 'Support'),
    ('delete', ['delete-account/index.html', 'delete-data/index.html', 'delete-account.html', 'delete-data.html'], 'Delete your data', 'Delete data'),
]
NOTE_CLASSES = {'callout', 'doc-callout', 'note-box', 'card', 'contact-card', 'note'}
DROP_CLASSES = {'peek', 'l', 'r', 'rays', 'back-link', 'toc', 'site-header'}
KEEP_TAGS = {'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'ul', 'ol', 'li', 'a', 'strong', 'b', 'em', 'i', 'code', 'pre',
             'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td', 'caption', 'details', 'summary', 'br', 'hr',
             'img', 'blockquote', 'dl', 'dt', 'dd', 'small', 'sup', 'sub', 'abbr', 'div', 'u', 'mark'}
META_RE = re.compile(r'^\s*(last\s+updated|effective|updated|published|last\s+revised|date)\b', re.I)

def slugify(t):
    t = re.sub(r'[^a-z0-9]+', '-', t.lower()).strip('-')
    return t[:60] or 'section'

def extract_doc(app, rel):
    path = os.path.join(ORIG, 'apps', app['slug'], rel)
    with open(path, encoding='utf-8') as f:
        soup = BeautifulSoup(f.read(), 'lxml')
    title = (soup.title.get_text(strip=True) if soup.title else '').strip()
    md = soup.find('meta', attrs={'name': 'description'})
    desc = md['content'].strip() if md and md.get('content') else ''
    jsonld = [sc.string.strip() for sc in soup.find_all('script', type='application/ld+json') if sc.string]

    # Pages made by this generator: read the article and header directly, so builds can be re-run on their own output.
    art = soup.find('article', class_='prose')
    head = soup.find('header', class_='doc-head')
    if art is not None and head is not None:
        h1 = head.find('h1'); meta_el = head.find(class_='doc-meta')
        for extra in art.find_all(class_='doc-contact'):
            extra.decompose()
        toc = [{'id': h['id'], 'text': ' '.join(h.get_text(' ', strip=True).split())} for h in art.find_all('h2') if h.get('id')]
        body = art.decode_contents().strip()
        plain = art.get_text(' ', strip=True)
        return {'title': title, 'desc': desc, 'jsonld': jsonld, 'h1': h1.get_text(' ', strip=True) if h1 else '',
                'meta': html.escape(meta_el.get_text(' ', strip=True)) if meta_el else '', 'body': body,
                'toc': toc if len(toc) >= 3 else [], 'has_email': 'contact@ashbuild.app' in plain.lower(), 'words': len(plain.split())}

    root = soup.find('main') or soup.find('div', class_='legal-page') or soup.find('div', class_='container') or soup.body
    box = soup.new_tag('div')
    hero = soup.find('header', class_='doc-hero')
    if hero is not None and not root.find('header', class_='doc-hero'):
        for c in list(hero.children):
            box.append(c.extract() if isinstance(c, Tag) else NavigableString(str(c)))
    for c in list(root.children):
        box.append(c.extract() if isinstance(c, Tag) else NavigableString(str(c)))

    for c in box.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()

    # headline
    h1 = box.find('h1')
    h1_text = h1.get_text(' ', strip=True) if h1 else ''
    for h in box.find_all('h1'):
        h.decompose()
    h1_text = re.sub(r'\s+[—–-]\s+' + re.escape(app['name']) + r'\s*$', '', h1_text, flags=re.I)

    # meta line (last updated ...)
    meta = ''
    cand = None
    for el in box.find_all(['p', 'div', 'span'], limit=400):
        cls = set(el.get('class', []))
        if cls & {'meta', 'updated', 'legal-meta', 'subtitle', 'doc-meta'}:
            cand = el
            break
    if cand is None:
        for el in box.find_all('p', limit=6):
            if META_RE.match(el.get_text(' ', strip=True)) and len(el.get_text(strip=True)) < 220:
                cand = el
                break
    if cand is not None:
        meta = ' '.join(cand.get_text(' ', strip=True).split())
        cand.decompose()

    # drop junk
    for t in box.find_all(['script', 'style', 'noscript', 'svg', 'nav', 'footer', 'form', 'button', 'iframe',
                           'link', 'meta', 'input', 'select', 'textarea', 'canvas', 'video', 'audio', 'picture']):
        t.decompose()
    for t in box.find_all(True):
        if t.decomposed if hasattr(t, 'decomposed') else False:
            continue
        cls = set(t.get('class', []) or [])
        if cls & DROP_CLASSES or t.get('aria-hidden') == 'true':
            t.decompose()

    # map special containers
    for t in box.find_all(True):
        cls = set(t.get('class', []) or [])
        if t.name in ('div', 'aside', 'section') and cls & NOTE_CLASSES:
            t.name = 'div'
            t.attrs = {'class': ['note']}
        elif t.name == 'p' and 'note' in cls:
            t.attrs = {'class': ['note']}
        elif t.name == 'a':
            href = t.get('href')
            rel_ = t.get('rel')
            target = t.get('target')
            kind = None
            if any('btn' in c for c in cls):
                kind = ['btn']
            if 'secondary' in cls:
                kind = ['btn', 'btn-ghost']
            t.attrs = {}
            if href:
                t['href'] = href
            if rel_:
                t['rel'] = rel_ if isinstance(rel_, str) else ' '.join(rel_)
            if target:
                t['target'] = target
            if kind:
                t['class'] = kind
        elif t.name == 'table':
            for w in t.find_parents('div'):
                if set(w.get('class', []) or []) & {'table-scroll', 'tbl-wrap'}:
                    w.attrs = {'class': ['tbl-wrap']}
                    break
            else:
                wrap = soup.new_tag('div', attrs={'class': 'tbl-wrap'})
                t.wrap(wrap)

    # unwrap layout containers, keep semantic tags
    changed = True
    while changed:
        changed = False
        for t in box.find_all(True):
            if t.name in ('div',):
                cls = set(t.get('class', []) or [])
                if cls & {'note', 'tbl-wrap'}:
                    continue
                t.unwrap(); changed = True
            elif t.name in ('section', 'article', 'header', 'main', 'aside', 'span', 'figure', 'figcaption', 'label', 'font', 'center'):
                t.unwrap(); changed = True
            elif t.name not in KEEP_TAGS and t.name not in ('html', 'body'):
                t.unwrap(); changed = True

    # attributes
    used_ids = set()
    for t in box.find_all(True):
        keep = {}
        if t.name == 'a':
            keep = {k: v for k, v in t.attrs.items() if k in ('href', 'rel', 'target', 'class')}
        elif t.name == 'img':
            keep = {k: v for k, v in t.attrs.items() if k in ('src', 'alt', 'width', 'height')}
            keep['loading'] = 'lazy'
        elif t.name in ('h2', 'h3', 'h4'):
            if t.get('id'):
                keep['id'] = t['id']
        elif t.name in ('th', 'td'):
            keep = {k: v for k, v in t.attrs.items() if k in ('colspan', 'rowspan', 'scope')}
        elif t.name == 'ol':
            keep = {k: v for k, v in t.attrs.items() if k in ('start', 'type')}
        elif t.name in ('div', 'p'):
            keep = {k: v for k, v in t.attrs.items() if k == 'class'}
        elif t.name == 'details':
            keep = {k: v for k, v in t.attrs.items() if k == 'open'}
        elif t.name == 'abbr':
            keep = {k: v for k, v in t.attrs.items() if k == 'title'}
        elif t.name == 'pre':
            keep = {'tabindex': '0'}
        t.attrs = keep

    # empty paragraphs
    for p in box.find_all(['p', 'li', 'strong', 'em', 'b']):
        if not p.get_text(strip=True) and not p.find(['img', 'br', 'a']):
            p.decompose()

    # toc
    toc = []
    for h in box.find_all('h2'):
        text = ' '.join(h.get_text(' ', strip=True).split())
        hid = h.get('id') or slugify(re.sub(r'^\d+[.)]\s*', '', text))
        base, i = hid, 2
        while hid in used_ids:
            hid = f'{base}-{i}'; i += 1
        used_ids.add(hid)
        h['id'] = hid
        toc.append({'id': hid, 'text': text})

    body = box.decode_contents()
    body = re.sub(r'\n\s*\n+', '\n', body).strip()
    plain = box.get_text(' ', strip=True)
    return {
        'title': title, 'desc': desc, 'jsonld': jsonld, 'h1': h1_text, 'meta': html.escape(meta),
        'body': body, 'toc': toc if len(toc) >= 3 else [], 'has_email': 'contact@ashbuild.app' in plain.lower(),
        'words': len(plain.split()),
    }

def doc_kind(rel):
    for key, paths, label, short in DOC_KINDS:
        if rel in paths:
            return key, label, short
    return None, None, None

# ───────────────────────── context building ─────────────────────────
LIGHT_DOC = {'bg': '#f4f5f6', 'ink': '#15181d', 'muted': '#555c67', 'card': '#ffffff', 'card2': '#eceef0',
             'line': 'rgba(21,24,29,.12)'}

def blend(fg, bg, a):
    f, b = hex2rgb(fg), hex2rgb(bg)
    return rgb2hex([f[i] * a + b[i] * (1 - a) for i in range(3)])

def muted_on(fg, bg, target=4.6):
    """Softest version of fg over bg that still reaches target contrast."""
    for a in [0.74, 0.78, 0.82, 0.86, 0.9, 0.94, 1.0]:
        if contrast(blend(fg, bg, a), bg) >= target:
            return blend(fg, bg, a)
    return fg

def css_vars(c):
    hero_ink = c['hero_ink']
    if 'hero_muted' not in c:
        c = dict(c, hero_muted=muted_on(hero_ink, c['hero']))
    pairs = [
        ('--bg', c['bg']), ('--ink', c['ink']), ('--muted', c['muted']), ('--card', c['card']),
        ('--card-2', c.get('card2', c['card'])), ('--line', c['line']), ('--hero', c['hero']),
        ('--hero-2', c.get('hero2', c['hero'])), ('--hero-ink', hero_ink),
        ('--hero-muted', c.get('hero_muted', rgba(hero_ink, 0.8))), ('--accent', c['accent']),
        ('--accent-ink', c['accent_ink']), ('--link', c['link']), ('--focus', c.get('focus', c['link'])),
    ]
    return ';'.join(f'{k}:{v}' for k, v in pairs)

def check_colors(slug, c, problems):
    def chk(a, b, minimum, what):
        try:
            r = contrast(c[a], c[b])
        except Exception:
            return
        if r < minimum:
            problems.append(f'{slug}: {what} contrast {r:.2f} < {minimum} ({c[a]} on {c[b]})')
    chk('ink', 'bg', 7, 'ink/bg')
    chk('muted', 'bg', 4.5, 'muted/bg')
    chk('muted', 'card', 4.5, 'muted/card')
    chk('hero_ink', 'hero', 4.5, 'hero text')
    chk('accent_ink', 'accent', 4.5, 'button')
    chk('link', 'bg', 4.5, 'link/bg')
    if 'hero2' in c:
        chk('hero_ink', 'hero2', 4.5, 'hero2 text')

def build_app(app, studio, env, problems):
    slug = app['slug']
    sub = app.get('sub', slug)
    base_url = f'https://{sub}.ashbuild.app'
    app['url'] = base_url + '/'
    c = app['colors']
    check_colors(slug, c, problems)

    # icons
    if app.get('icon'):
        src = app_src(app, app['icon'])
        MEDIA.derive(src, os.path.join(OUT, 'apps', slug, 'media', 'icon-256.webp'), square=256)
        MEDIA.derive(src, os.path.join(OUT, 'apps', slug, 'media', 'icon-64.webp'), square=64)
        MEDIA.derive(src, os.path.join(OUT, 'apps', slug, 'media', 'favicon-48.png'), square=48, fmt='png')
        MEDIA.derive(src, os.path.join(OUT, 'apps', slug, 'media', 'apple-touch-icon.png'), square=180, fmt='png')
        MEDIA.derive(src, os.path.join(OUT, 'assets', 'icons', f'{slug}.webp'), square=240)
        app['icon_url'] = '/media/icon-256.webp'
        app['grid_icon_url'] = f'/assets/icons/{slug}.webp'
        icons = [{'rel': 'icon', 'type': 'image/png', 'sizes': '48x48', 'href': '/media/favicon-48.png'},
                 {'rel': 'apple-touch-icon', 'sizes': '180x180', 'href': '/media/apple-touch-icon.png'}]
    else:
        ph = app['ph']
        app['icon_url'] = None
        app['grid_icon_url'] = None
        app['ph_letter'], app['ph_bg'], app['ph_ink'] = ph['letter'], ph['bg'], ph['ink']
        fav = os.path.join(OUT, 'apps', slug, 'media', 'favicon.svg')
        write(fav, f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="15" fill="{ph["bg"]}"/>'
                   f'<text x="32" y="44" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-weight="800" font-size="36" fill="{ph["ink"]}">{ph["letter"]}</text></svg>')
        icons = [{'rel': 'icon', 'type': 'image/svg+xml', 'href': '/media/favicon.svg'}]

    # documents present in the original site
    docs, files = {}, []
    app_dir = os.path.join(ORIG, 'apps', slug)
    for dp, dn, fn in os.walk(app_dir):
        for f in fn:
            if not f.endswith('.html'):
                continue
            rel = os.path.relpath(os.path.join(dp, f), app_dir).replace(os.sep, '/')
            if rel in ('index.html', '404.html'):
                continue
            key, label, short = doc_kind(rel)
            if not key:
                problems.append(f'{slug}: unknown page {rel} left untouched')
                continue
            files.append((key, rel))
    for key, rel in files:
        canon_rel = rel
        if key in ('privacy', 'terms') or rel.endswith('index.html'):
            pass
        entry = docs.setdefault(key, {'files': []})
        entry['files'].append(rel)
    # generated support page if the app has none
    if 'support' not in docs and app.get('support_page'):
        docs['support'] = {'files': ['support/index.html'], 'generated': True}

    doc_order = []
    for key, paths, label, short in DOC_KINDS:
        if key not in docs:
            continue
        fl = docs[key]['files']
        primary = next((p for p in paths if p in fl), fl[0])
        href = '/' + primary.replace('index.html', '')
        docs[key].update({'key': key, 'href': href, 'label': label, 'short': short, 'primary': primary})
        doc_order.append(docs[key])
    app['docs'] = docs
    app['doc_order'] = doc_order

    nav = [dict(x) for x in app.get('nav', [])]
    if 'support' in docs and not any(n['href'] == docs['support']['href'] for n in nav):
        nav.append({'label': 'Support', 'href': docs['support']['href']})
    app['nav'] = nav
    app['nav_doc'] = []
    app.setdefault('foot_blurb', app.get('blurb', ''))
    app['tick_dark'] = lum(c['accent']) > 0.45

    # resolve images in hero + blocks
    resolve_images(app)
    for b in app.get('blocks', []):
        n = len(b.get('items') or [])
        if b.get('cols'):
            b['cls'] = f"c{b['cols']}"
        elif b['type'] in ('features', 'steps', 'show'):
            b['cls'] = {1: '', 2: 'c2', 3: 'c3', 4: 'c4', 5: 'c3', 6: 'c3', 7: 'c4', 8: 'c4', 9: 'c3'}.get(n, '')

    vars_app = css_vars(c)
    og = None
    if app.get('og'):
        og_src = app_src(app, app['og'])
        og_rel = app['og'].lstrip('/')
        if app['og'].startswith('/'):
            dst = os.path.join(OUT, 'apps', slug, 'media', os.path.basename(og_rel))
            if not os.path.exists(dst):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(og_src, dst)
            og = f'{base_url}/media/{os.path.basename(og_rel)}'
        else:
            og = f'{base_url}/{og_rel}'

    jsonld_app = {
        '@context': 'https://schema.org', '@type': 'MobileApplication', 'name': app['name'],
        'operatingSystem': 'ANDROID', 'applicationCategory': app.get('schema_category', 'UtilitiesApplication'),
        'url': app['url'], 'description': app['desc'],
        'publisher': {'@type': 'Organization', 'name': 'Ash Build', 'url': 'https://ashbuild.app/'},
    }
    if app.get('status') == 'live':
        jsonld_app['downloadUrl'] = app['store']
        jsonld_app['installUrl'] = app['store']

    common = {'site_name': app['name'], 'icons': icons, 'og_image': og, 'dark': app['scheme'] == 'dark'}
    out_dir = os.path.join(OUT, 'apps', slug)

    # landing page
    page = dict(common, title=app['title'], desc=app['desc'], canonical=app['url'], theme_color=c['bg'],
                vars=vars_app, jsonld=[json.dumps(jsonld_app, ensure_ascii=False)], body_class='app ' + app['scheme'],
                script=calc_script() if any(b.get('type') == 'calc' for b in app.get('blocks', [])) else None,
                extra_css=CALC_CSS if any(b.get('type') == 'calc' for b in app.get('blocks', [])) else (app.get('extra_css') or None))
    if app.get('extra_css') and page['extra_css'] != app.get('extra_css'):
        page['extra_css'] += '\n' + app['extra_css']
    html_out = env.get_template('app.html').render(page=page, app=app, build=BUILD)
    write(os.path.join(out_dir, 'index.html'), html_out)

    # document pages: light scheme for reading, app colours in the header
    dc = dict(c)
    if app['scheme'] == 'dark':
        dc.update(LIGHT_DOC)
        dc['link'] = shade_to_contrast(c.get('doc_link', c['accent']), dc['bg'], 5.0)
        dc['accent'] = shade_to_contrast(c['accent'], '#ffffff', 4.6) if contrast(c['accent_ink'], c['accent']) < 4.5 else c['accent']
        dc['accent'] = dc['link']
        dc['accent_ink'] = '#ffffff'
        dc['focus'] = dc['link']
    vars_doc = css_vars(dc)
    for key, d in docs.items():
        for rel in d['files']:
            if d.get('generated'):
                ex = generated_support(app)
            else:
                ex = extract_doc(app, rel)
            canonical = base_url + d['href']
            jl = ex['jsonld']
            pg = dict(common, title=ex['title'] or f"{d['label']} — {app['name']}",
                      desc=ex['desc'] or f"{d['label']} for {app['name']}, an Android app by Ash Build.",
                      canonical=canonical, theme_color=dc['bg'], vars=vars_doc, jsonld=jl,
                      body_class='doc-page light', dark=False)
            doc = {'key': key, 'h1': ex['h1'] or d['label'], 'meta': ex['meta'], 'body': ex['body'],
                   'toc': ex['toc'], 'contact': not ex['has_email']}
            html_out = env.get_template('doc.html').render(page=pg, app=app, doc=doc, build=BUILD)
            write(os.path.join(out_dir, rel), html_out)
            REPORT.append((slug, rel, ex['words']))

    # 404 page where the old site had one
    if os.path.exists(os.path.join(app_dir, '404.html')) or app.get('always_404'):
        pg = dict(common, title=f"Page not found — {app['name']}", desc=app['desc'], canonical=None,
                  theme_color=c['bg'], vars=vars_app, jsonld=[], body_class='app ' + app['scheme'], noindex=True)
        write(os.path.join(out_dir, '404.html'), env.get_template('notfound.html').render(page=pg, app=app, build=BUILD))

    # shared ui files
    copy_ui(os.path.join(out_dir, 'ui'))
    return app

def generated_support(app):
    name = app['name']
    paras = [
        f'<p>Need help with {html.escape(name)}? Email <a href="mailto:contact@ashbuild.app">contact@ashbuild.app</a>. '
        f'Put “{html.escape(name)}” in the subject line so your message reaches the right place.</p>',
        '<h2 id="what-to-include">What to include</h2>',
        '<ul><li>Your phone model and Android version.</li><li>What you were doing when the problem happened.</li>'
        '<li>A screenshot, if you can take one.</li></ul>',
    ]
    if app.get('support_purchases'):
        paras += ['<h2 id="purchases">Purchases</h2>',
                  '<p>Payments are handled by Google Play. To cancel a subscription, open Google Play, tap your profile picture, then Payments &amp; subscriptions. Refund requests go through Google Play too.</p>']
    paras += ['<h2 id="privacy">Privacy</h2>',
              f'<p>Read the <a href="/privacy/">{html.escape(name)} privacy policy</a> to see what the app collects and why.</p>']
    body = '\n'.join(paras)
    toc = [{'id': m.group(1), 'text': html.unescape(m.group(2))} for m in re.finditer(r'<h2 id="([^"]+)">([^<]+)</h2>', body)]
    return {'title': f'Support — {name}', 'desc': f'Get help with {name}, an Android app by Ash Build.', 'jsonld': [],
            'h1': 'Support', 'meta': '', 'body': body, 'toc': toc if len(toc) >= 3 else [], 'has_email': True,
            'words': len(re.sub('<[^>]+>', ' ', body).split())}

def resolve_images(app):
    def res(rel, max_w, name=None):
        return site_image(app, rel, max_w, name=name)
    m = (app.get('hero') or {}).get('media')
    if m:
        if m['type'] == 'fan':
            items = []
            for s in m['items']:
                if isinstance(s, str):
                    s = {'src': s}
                url, w, h = res(s['src'], 600)
                items.append({'src': url, 'w': w, 'h': h, 'alt': s.get('alt', f"{app['name']} screenshot")})
            m['items'] = items
        elif m['type'] in ('graphic', 'art', 'squish'):
            url, w, h = res(m['src'], m.get('max_w', 1200))
            m.update({'src': url, 'w': w, 'h': h})
            m.setdefault('alt', app['name'])
            if m['type'] == 'squish':
                url2, w2, h2 = res(m['src2'], m.get('max_w', 1200))
                m['src2'] = url2
    for b in app.get('blocks', []):
        if b['type'] == 'gallery':
            items = []
            for s in b['items']:
                if isinstance(s, str):
                    s = {'src': s}
                url, w, h = res(s['src'], 1200 if b.get('land') else 600)
                items.append(dict(s, src=url, w=w, h=h))
            b['items'] = items
        elif b['type'] in ('show', 'features'):
            for it in b.get('items', []):
                if it.get('img'):
                    url, w, h = res(it['img'], b.get('img_w', 480))
                    it['img'] = url

def copy_ui(dst_dir):
    os.makedirs(dst_dir, exist_ok=True)
    for f in ('ash.css', 'archivo.woff2', 'archivo-italic.woff2'):
        src = os.path.join(GEN, 'static', f)
        dst = os.path.join(dst_dir, f)
        if not os.path.exists(dst) or open(src, 'rb').read() != open(dst, 'rb').read():
            shutil.copy2(src, dst)

# ───────────────────────── savings calculator ─────────────────────────
CALC_CSS = """
.calc-fields{display:grid;gap:26px}
.calc-f{display:grid;gap:10px;font-weight:600}
.calc-l{display:flex;justify-content:space-between;gap:12px}
.calc-l output{font-stretch:112%;font-weight:750}
.calc input[type=range]{width:100%;accent-color:var(--accent);height:28px}
.calc-out{background:var(--hero);color:var(--hero-ink);border-radius:20px;padding:28px}
.calc-out .muted{color:var(--hero-muted)}
.calc-k{margin:0 0 6px;font-weight:600}
.calc-n{font-size:clamp(44px,6vw,68px);margin:0 0 14px}
"""

def calc_script():
    return ("document.querySelectorAll('[data-calc]').forEach(function(box){"
            "var f=box.getAttribute('data-calc'),ins=box.querySelectorAll('input[type=range]'),out=box.querySelector('[data-result]');"
            "function fmt(n){return '$'+Math.round(n).toLocaleString('en-US')}"
            "function run(){var v={};ins.forEach(function(i){v[i.name]=parseFloat(i.value);"
            "var o=box.querySelector('[data-out=\"'+i.name+'\"]');if(o){var p=o.getAttribute('data-prefix')||'';"
            "o.textContent=p+(p==='$'?parseFloat(i.value).toFixed(2).replace(/\\.00$/,''):i.value)}});"
            "var r=Function.apply(null,Object.keys(v).concat('return '+f)).apply(null,Object.keys(v).map(function(k){return v[k]}));"
            "out.textContent=fmt(r)}"
            "ins.forEach(function(i){i.addEventListener('input',run)});run()});")

# ───────────────────────── studio home ─────────────────────────
def build_home(studio, apps, env):
    groups = []
    for g in studio['groups']:
        members = [a for a in apps if a['category'] == g['key']]
        members.sort(key=lambda a: g.get('order', []).index(a['slug']) if a['slug'] in g.get('order', []) else 99)
        groups.append({'name': g['name'], 'apps': members})
    for a in apps:
        a['keywords'] = ' '.join([a['name'], a['short'], a.get('keywords', ''), a.get('blurb', '')]).lower()
    apps_sorted = sorted(apps, key=lambda a: a['short'].lower())

    hover = []
    for a in apps:
        c = a['colors']
        wall = c.get('wall', c['hero'])
        ink = c.get('wall_ink', c['hero_ink'])
        hover.append(f'.home:has([data-app="{a["slug"]}"]:hover),.home:has([data-app="{a["slug"]}"]:focus-visible)'
                     f'{{--wall:{wall};--wall-ink:{ink}}}')
    script = ("(function(){var q=document.getElementById('q');if(!q)return;"
              "var items=[].slice.call(document.querySelectorAll('[data-k]')),groups=[].slice.call(document.querySelectorAll('[data-group]')),"
              "empty=document.getElementById('empty');"
              "function run(){var v=q.value.trim().toLowerCase(),hits=0;"
              "items.forEach(function(el){var ok=!v||el.getAttribute('data-k').indexOf(v)>-1;el.hidden=!ok;"
              "if(ok&&el.parentNode.id==='grid')hits++});"
              "groups.forEach(function(g){g.hidden=!g.querySelector('.row:not([hidden])')});empty.hidden=hits>0}"
              "q.addEventListener('input',run);"
              "q.addEventListener('keydown',function(e){if(e.key==='Enter'&&q.value.trim()){"
              "var a=document.querySelector('#grid li:not([hidden]) a');if(a)location.href=a.href}})})();")
    org = {'@context': 'https://schema.org', '@type': 'Organization', 'name': 'Ash Build', 'url': 'https://ashbuild.app/',
           'email': 'contact@ashbuild.app', 'logo': 'https://ashbuild.app/assets/brand/ash-build-512.png',
           'parentOrganization': {'@type': 'Organization', 'name': 'VOLTGENIX LLC'}}
    page = {
        'title': studio['title'], 'desc': studio['desc'], 'canonical': 'https://ashbuild.app/', 'theme_color': '#e8ece9',
        'site_name': 'Ash Build', 'dark': False, 'og_image': 'https://ashbuild.app/assets/brand/og.png',
        'icons': [{'rel': 'icon', 'type': 'image/svg+xml', 'href': '/assets/brand/mark.svg'},
                  {'rel': 'icon', 'type': 'image/png', 'sizes': '48x48', 'href': '/assets/brand/favicon-48.png'},
                  {'rel': 'apple-touch-icon', 'sizes': '180x180', 'href': '/assets/brand/apple-touch-icon.png'}],
        'vars': 'color-scheme:light', 'extra_css': '\n'.join(hover), 'jsonld': [json.dumps(org)],
        'body_class': 'studio', 'script': script,
    }
    out = env.get_template('home.html').render(page=page, studio=studio, apps_sorted=apps_sorted, groups=groups, build=BUILD)
    write(os.path.join(OUT, 'index.html'), out)
    copy_ui(os.path.join(OUT, 'ui'))

REPORT = []
BUILD = {'year': YEAR, 'v': ''}

def main():
    css = open(os.path.join(GEN, 'static', 'ash.css'), 'rb').read()
    BUILD['v'] = hashlib.sha1(css).hexdigest()[:8]
    env = Environment(loader=FileSystemLoader(os.path.join(GEN, 'templates')), autoescape=True,
                      trim_blocks=False, lstrip_blocks=False)
    studio = load_yaml(os.path.join(GEN, 'data', 'studio.yaml'))
    only = set(sys.argv[1:])
    apps, problems = [], []
    for f in sorted(os.listdir(os.path.join(GEN, 'data', 'apps'))):
        if not f.endswith('.yaml'):
            continue
        app = load_yaml(os.path.join(GEN, 'data', 'apps', f))
        if only and app['slug'] not in only and 'home' not in only:
            continue
        apps.append(build_app(app, studio, env, problems))
    if not only or 'home' in only:
        build_home(studio, apps, env)
    for p in problems:
        print('WARN', p)
    print(f'built {len(apps)} apps, {len(REPORT)} documents, {len(MEDIA.made)} images made')

if __name__ == '__main__':
    main()
