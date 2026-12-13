import sys, asyncio, json
from playwright.async_api import async_playwright
AXE = open('/home/claude/work/fonts/node_modules/axe-core/axe.min.js').read()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--host-resolver-rules=MAP *.localhost 127.0.0.1'])
        for w in (1280,):
            pg = await b.new_page(viewport={'width': w, 'height': 900})
            for u in sys.argv[1:]:
                await pg.goto(u, wait_until='networkidle')
                await pg.add_script_tag(content=AXE)
                res = await pg.evaluate("async () => { const r = await axe.run(document, {runOnly: {type:'tag', values:['wcag2a','wcag2aa','wcag21aa','best-practice']}}); return r.violations.map(v => ({id:v.id, impact:v.impact, n:v.nodes.length, ex: v.nodes.slice(0,3).map(n => n.target.join(' ') + ' :: ' + (n.failureSummary||'').split('\\n').slice(1,2).join(' '))})) }")
                print(f'{w}px {u}: {len(res)} violation types')
                for v in res:
                    print('   ', v['impact'], v['id'], v['n'], '|', ' || '.join(v['ex'])[:400])
            await pg.close()
        await b.close()
asyncio.run(main())
