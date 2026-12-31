// the phone remote over the internet, with a stand-in for the meeting place and the real phone page
import fs from 'node:fs'
export default async ({ p, py, shot, put, wait, c, b }) => {
  const rooms = new Map(), seen = {}; let up = true
  const broker = who => async ws => { if (!up) return ws.close(); let topic; ws.onMessage(t => { const m = JSON.parse(t), k = m.event === 'broadcast' ? who + ' ' + m.payload.payload.t : who + ' ' + m.event; seen[k] = (seen[k] || 0) + 1
    if (m.event === 'phx_join') { topic = m.topic; (rooms.get(topic) ?? rooms.set(topic, new Set()).get(topic)).add(ws); ws.send(JSON.stringify({ topic, event: 'phx_reply', ref: m.ref, payload: { status: 'ok', response: {} } })) }
    else if (m.event === 'broadcast') for (const o of rooms.get(topic) ?? []) if (o !== ws) o.send(JSON.stringify({ topic, event: 'broadcast', ref: null, payload: m.payload })) }) }
  await c.routeWebSocket(/supabase\.co\/realtime/, broker('app')); await c.route('https://erdem-ai11.github.io/ShineUp/r/', r => r.fulfill({ headers: { 'access-control-allow-origin': '*' }, body: 'ok' }))
  await p.reload(); await p.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 40000 }); await wait(800)
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  if (process.env.OFF) up = false
  await p.keyboard.press('F5'); await wait(2500)
  py(`
from app import pro; pro.LOCKED=False
from app.phone_remote import open_phone_remote
from PySide6.QtWidgets import QApplication
h=next(x for x in QApplication.topLevelWidgets() if hasattr(x,'phone_state') and x.isVisible() and x is not w) if any(hasattr(x,'phone_state') and x.isVisible() and x is not w for x in QApplication.topLevelWidgets()) else w
w._h=h; open_phone_remote(h)`).catch(() => 0)
  await wait(process.env.OFF ? 10500 : 2500); await shot('q1'); const st = () => py("r=(type(w._h).__name__, w._h._phone_remote.status, w._h._phone_remote.address()[-12:], w._h.phone_state()['slide'], w._h._phone_remote.direct and w._h._phone_remote.direct.open)"); console.log(await st())
  if (process.env.OFF) { up = true; await wait(4000); await shot('q2'); console.log(await st()); return }
  const address = await py("r=w._h._phone_remote.address()")
  const m = await b.newContext({ viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true }), f = await m.newPage(); f.on('pageerror', e => console.log('PHONE', e.message))
  await m.routeWebSocket(/supabase\.co\/realtime/, broker('phone'))
  await m.route('https://erdem-ai11.github.io/ShineUp/**', r => { const n = new URL(r.request().url()).pathname.replace('/ShineUp/', ''); r.fulfill({ path: '/tmp/w/r36/docs/' + (n.endsWith('/') ? n + 'index.html' : n) }) })
  await f.goto(address); await wait(3000); await f.screenshot({ path: '/tmp/w/full/k1.png' }); console.log(await st())
  for (let i = 0; i < 3; i++) { await f.click('#next'); await wait(900) } console.log(await st()); await shot('q2'); await f.screenshot({ path: '/tmp/w/full/k2.png' })
  await f.click('#black'); await wait(700); await shot('q3'); await f.click('#black'); await wait(500)
  await f.click('#laser'); await wait(2500); console.log('direct', await st()); const v = f.viewportSize(); await f.mouse.move(150, 300); await f.mouse.down(); for (let i = 0; i < 20; i++) { await f.mouse.move(150 + i * 4, 300 + i * 2); await wait(20) } await shot('q4'); await f.screenshot({ path: '/tmp/w/full/k3.png' }); await f.mouse.up()
  console.log(JSON.stringify(seen)); await wait(300); await p.keyboard.press('Escape'); await wait(1200); console.log('phone after:', (await f.innerText('body')).replace(/\s+/g, ' ').slice(0, 120))
}
