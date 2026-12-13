"""Studio brand assets: the 'a' mark as SVG (glyph outlined from Archivo), PNG favicons, OG image."""
import os, sys, asyncio, io
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen

GEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/claude/ashbuild.app-site'
BRAND = os.path.join(OUT, 'assets', 'brand')
os.makedirs(BRAND, exist_ok=True)
INK, ASH = '#17201b', '#b2beb5'

font = TTFont(os.path.join(GEN, 'static', 'archivo.woff2'))
inst = instancer.instantiateVariableFont(font, {'wght': 850, 'wdth': 125})
gs = inst.getGlyphSet()
cmap = inst.getBestCmap()
g = gs[cmap[ord('a')]]
bp = BoundsPen(gs); g.draw(bp); xmin, ymin, xmax, ymax = bp.bounds
pen = SVGPathPen(gs); g.draw(pen); d = pen.getCommands()
upm = inst['head'].unitsPerEm
# fit glyph into a 64x64 tile: glyph height ~ 58% of tile, optically centred
gw, gh = xmax - xmin, ymax - ymin
scale = (64 * 0.50) / gh
tx = (64 - gw * scale) / 2 - xmin * scale
ty = (64 + gh * scale) / 2 + ymin * scale + 1.0  # flip y
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
       f'<rect width="64" height="64" rx="15.4" fill="{INK}"/>'
       f'<path fill="{ASH}" transform="translate({tx:.2f} {ty:.2f}) scale({scale:.5f} {-scale:.5f})" d="{d}"/></svg>')
open(os.path.join(BRAND, 'mark.svg'), 'w').write(svg)
print('mark.svg written', len(svg), 'bytes')

async def render():
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome')
        for size, name, rounded in [(48, 'favicon-48.png', True), (180, 'apple-touch-icon.png', False), (512, 'ash-build-512.png', True), (192, 'ash-build-192.png', True)]:
            pg = await b.new_page(viewport={'width': size, 'height': size}, device_scale_factor=1)
            s2 = svg if rounded else svg.replace('rx="15.4"', 'rx="0"')
            await pg.set_content(f'<html><body style="margin:0;background:transparent">{s2.replace("<svg ", f"<svg width=\"{size}\" height=\"{size}\" ")}</body></html>')
            await pg.screenshot(path=os.path.join(BRAND, name), omit_background=True)
            await pg.close()
        await b.close()
asyncio.run(render())
print('pngs written')
