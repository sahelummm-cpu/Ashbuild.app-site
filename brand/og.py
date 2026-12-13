"""Render the studio share image (1200x630) from real icons and the site font."""
import os, sys, asyncio, yaml
GEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/ashbuild.app-site'
apps = []
for f in sorted(os.listdir(os.path.join(GEN, 'data', 'apps'))):
    a = yaml.safe_load(open(os.path.join(GEN, 'data', 'apps', f)))
    apps.append(a)
apps.sort(key=lambda a: a['short'].lower())
tiles = []
for a in apps:
    if a.get('icon'):
        tiles.append(f'<div class="t"><img src="file://{OUT}/assets/icons/{a["slug"]}.webp"></div>')
    else:
        ph = a['ph']
        tiles.append(f'<div class="t"><div class="ph" style="background:{ph["bg"]};color:{ph["ink"]}">{ph["letter"]}</div></div>')
font = os.path.join(GEN, 'static', 'archivo.woff2')
mark = open(os.path.join(OUT, 'assets', 'brand', 'mark.svg')).read()
html = f'''<!doctype html><html><head><style>
@font-face{{font-family:A;src:url(file://{font}) format("woff2");font-weight:100 900;font-stretch:62% 125%}}
html,body{{margin:0;width:1200px;height:630px;background:#e8ece9;font-family:A}}
.p{{position:absolute;inset:18px;border-radius:40px;background:#b2beb5;color:#17201b;padding:56px 60px;display:grid;grid-template-columns:470px 1fr;gap:40px;align-items:center}}
.b{{display:flex;align-items:center;gap:14px;font-weight:750;font-stretch:112%;font-size:30px;margin-bottom:34px}}
.b svg{{width:52px;height:52px}}
h1{{margin:0;font-stretch:125%;font-weight:800;font-size:64px;line-height:1;letter-spacing:-.01em}}
p{{font-size:23px;margin:26px 0 0;opacity:.82;line-height:1.35}}
.g{{display:grid;grid-template-columns:repeat(6,1fr);gap:22px 14px}}
.t img,.ph{{width:78px;height:78px;border-radius:24%;box-shadow:0 1px 2px rgba(0,0,0,.18),0 8px 18px -10px rgba(0,0,0,.45);display:block}}
.ph{{display:grid;place-items:center;font-weight:800;font-stretch:125%;font-size:34px}}
</style></head><body><div class="p"><div><div class="b">{mark}<span>Ash Build</span></div>
<h1>Small apps that do one job well.</h1><p>Android apps and games, each with its own site, privacy policy and support.</p></div>
<div class="g">{''.join(tiles)}</div></div></body></html>'''
tmp = '/tmp/og.html'; open(tmp, 'w').write(html)
async def main():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--allow-file-access-from-files'])
        pg = await b.new_page(viewport={'width': 1200, 'height': 630})
        await pg.goto('file://' + tmp)
        await pg.evaluate('document.fonts.ready'); await pg.wait_for_timeout(300)
        await pg.screenshot(path=os.path.join(OUT, 'assets', 'brand', 'og.png'))
        await b.close()
asyncio.run(main())
print('og.png written')
