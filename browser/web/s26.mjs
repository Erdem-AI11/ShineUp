export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/page.html', '/tmp/page.html')
  await p.evaluate(() => { for (const k of ['open','place','close','run','focus','picture']) { const o = shine.web[k]; shine.web[k] = (...a) => { const r = o(...a); if (k!=='run'||globalThis.nn!==(globalThis.nn=String(a[1]).slice(0,30))) console.log('WEB', k, JSON.stringify(a.map(x=>typeof x==='string'?x.slice(0,40):typeof x==='object'||typeof x==='function'?'f':x)), String(r).slice(0,40)); return r } } })
  console.log(await py(`
from app.widgets.web_view import Snapper
html=open('/tmp/page.html').read()
s=w._sn=Snapper(w); w._got=[]; s.taken.connect(lambda h,i:w._got.append(i)); s.ask(html,(960,540))
wait(3500)
r=[(i.width(),i.height()) for i in w._got]`))
}
