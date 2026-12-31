export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/two.pdf', '/tmp/two.pdf')
  console.log(await p.evaluate(async () => { const f = await shine.film(); try { const c = await f.open(320, 180, 30, 1e6, 48000, 2); const d = new Uint8Array(320 * 180 * 4).fill(99); for (let i = 0; i < 40; i++) { await f.frame(i, i % 9 ? null : d) } console.log('frames'); await f.sound(0, new Uint8Array(48000 * 4)); console.log('sound'); const e = await Promise.race([f.end(), new Promise(r => setTimeout(r, 9000, 'late'))]); return c + ' ' + (e.length) } catch (e) { return String(e.stack) } }))
  console.log(await py(`
import shine_video, time
from PySide6.QtGui import QImage, QColor
from PySide6.QtCore import QEventLoop
def fr():
    for i in range(60):
        if i%10==0:
            im=QImage(1920,1080,QImage.Format.Format_ARGB32_Premultiplied); im.fill(QColor(i,99,3))
        yield im
v=shine_video.VideoWriter('/tmp/o.mp4',fr(),60,(1920,1080)); L=[]; lo=QEventLoop()
v.progress.connect(lambda a,b: L.append((a,round(time.time()-t,2)))); v.finished.connect(lambda e:(L.append(('end',e,time.time()-t)), lo.quit()))
t=time.time(); v.start(); lo.exec(); r=L`))
}
