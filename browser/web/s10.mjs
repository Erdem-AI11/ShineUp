export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(1000)
  console.log(await py(`
from app import models, model_paint
import time, traceback
try:
    t=time.time(); P=model_paint.Painter(); r=[P.card, P.samples, P.largest, P.imitated, time.time()-t]
    from app import models as M
    T=model_paint.Loaded(P, M.ball()); from PySide6.QtCore import QSize
    for i in range(3):
        t=time.time(); im=model_paint.draw(P,T,QSize(1280,720),yaw=i*20); r.append((time.time()-t, str(im)[:90]))
    im=im if hasattr(im,'save') else None
    if im: im.save('/tmp/m.png')
except Exception: r=traceback.format_exc()
`, 60000))
  const d = await p.evaluate(() => { try { return btoa(String.fromCharCode(...shine.py.FS.readFile('/tmp/m.png'))) } catch (e) { return '' } })
  if (d) (await import('node:fs')).writeFileSync('/tmp/w/full/q1.png', Buffer.from(d, 'base64'))
}
