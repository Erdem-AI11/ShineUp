export default async ({ p, py, shot, put, wait, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  console.log('flag before', await p.evaluate(() => shine.unsaved))
  await py("w.slide_canvas.add_text('Kaybolmasın',100,100,300,40,28)"); await wait(500)
  const t = await p.evaluate(async () => { while (shine.keeping) await shine.keeping; const a = performance.now(); shine.draft(); const b = performance.now(); await shine.keep(); return [b - a, performance.now() - b] }); console.log('draft, keep ms', t)
  await wait(2500); console.log('flag after', await p.evaluate(() => shine.unsaved))
  // a second tab
  const q = await c.newPage(); await q.goto('http://127.0.0.1:8123/'); await q.waitForTimeout(1000); console.log('second:', await q.evaluate(() => document.getElementById('card').innerText)); await q.screenshot({ path: '/tmp/w/full/q1.png' })
  p.on('dialog', d => { console.log('dialog', d.type()); d.accept() })
  await q.click('#card button'); await q.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 40000 }); await wait(1500)
  console.log('first now:', await p.evaluate(() => document.getElementById('card').innerText)); await q.screenshot({ path: '/tmp/w/full/q2.png' })
  // closing asks
  q.on('dialog', d => { console.log('dialog', d.type()); d.accept() })
  await q.close({ runBeforeUnload: true }); await wait(1500); console.log('closed', q.isClosed())
}
