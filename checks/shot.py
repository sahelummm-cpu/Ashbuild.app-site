"""Screenshot pages. Usage: shot.py out_prefix width height url [url...]  (full page)"""
import sys, asyncio
from playwright.async_api import async_playwright
async def main():
    out, w, h = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    urls = sys.argv[4:]
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--host-resolver-rules=MAP *.localhost 127.0.0.1'])
        ctx = await b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1 if w > 700 else 2)
        page = await ctx.new_page()
        msgs = []
        page.on('console', lambda m: msgs.append(f'{m.type}: {m.text}') if m.type in ('error','warning') else None)
        page.on('requestfailed', lambda r: msgs.append(f'FAILED {r.url}'))
        page.on('response', lambda r: msgs.append(f'HTTP {r.status} {r.url}') if r.status >= 400 else None)
        for i, u in enumerate(urls):
            await page.goto(u, wait_until='networkidle')
            await page.evaluate('document.fonts.ready')
            await page.evaluate('''async () => { document.querySelectorAll('img[loading=lazy]').forEach(i => i.loading = 'eager');
              for (let y = 0; y < document.body.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 40)); }
              window.scrollTo(0, 0); }''')
            await page.wait_for_load_state('networkidle')
            await page.wait_for_timeout(250)
            path = f'{out}-{i}.png'
            await page.screenshot(path=path, full_page=True)
            hh = await page.evaluate('document.documentElement.scrollHeight')
            print(path, u, 'height', hh)
        for m in msgs: print('  ', m)
        await b.close()
asyncio.run(main())
