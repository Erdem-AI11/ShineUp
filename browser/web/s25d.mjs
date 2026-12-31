export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/page.html', '/tmp/page.html')
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  await p.evaluate(() => { for (const k of ['open','place','close','run','focus','picture']) { const o = shine.web[k]; shine.web[k] = (...a) => { const r = o(...a); if (k!=='run'||globalThis.nn!==(globalThis.nn=String(a[1]).slice(0,30))) console.log('WEB', k, JSON.stringify(a.map(x=>typeof x==='string'?x.slice(0,40):typeof x==='object'||typeof x==='function'?'f':x)), String(r).slice(0,40)); return r } } })
  console.log(await py(`
from app import web_slides
from app.widgets.web_view import Snapper
html=open('/tmp/page.html').read()
s=w._sn=Snapper(w); w._got=[]; s.taken.connect(lambda h,i:w._got.append(i)); s.ask(html,(960,540))
wait(3500)
r=[(i.width(),i.height()) for i in w._got]
web_slides.trust(html)
c=w.slide_canvas; c.push_history(); c.items.append(web_slides.new_item(html,w._got[0] if w._got else None,(960,540))); c.update()
`)); await wait(500); await shot('q1')
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, lambda: shineweb.window.run_solo_show(shineweb.window.design_pages))"); await wait(3000); await shot('q2')
  await p.keyboard.press('ArrowRight'); await wait(500); await p.keyboard.press('ArrowRight'); await wait(500); await shot('q3')
  await p.keyboard.press('Escape'); await wait(1200); await shot('q4')
}
