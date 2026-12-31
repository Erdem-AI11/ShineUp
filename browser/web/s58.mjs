// the browser dies in the middle of the work
export default async ({ p, py, wait, c }) => {
  await py("w.start_blank_slide()"); await wait(1000); await py("w.slide_canvas.add_text('Kaybolmasın',100,100,300,40,28); w.slide_canvas.previewChanged.emit()")
  await wait(+process.env.AFTER || 20000); const crashed = new Promise(r => p.on('crash', r)); p.goto('chrome://crash').catch(() => 0); await crashed; console.log('crashed')
  const q = await c.newPage(); await q.goto('http://127.0.0.1:8123/'); await q.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 40000 }); await q.waitForTimeout(2500); await q.screenshot({ path: '/tmp/w/full/q1.png' })
}
