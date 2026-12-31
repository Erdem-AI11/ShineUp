// "Remove background" with a tiny stand-in for the model (dark things are in front)
import fs from 'node:fs'; import crypto from 'node:crypto'
export default async ({ p, py, shot, put, wait, c }) => {
  const m = fs.readFileSync('/tmp/w/full/test/cut.onnx'), sum = crypto.createHash('sha256').update(m).digest('hex')
  await c.route('https://huggingface.co/**', r => r.fulfill({ body: m, headers: { 'access-control-allow-origin': '*' } }))
  await put('/tmp/w/full/test/thing.png', '/tmp/thing.png'); await py("w.start_blank_slide()"); await wait(1000)
  console.log(await py(`
import app.caption_models as m; m.files=lambda pack,o=m.files: [(o(pack)[0][0],${m.length},'sha256:${sum}','x')] if pack=='cut' else o(pack)
w.slide_canvas.add_image('/tmp/thing.png') if hasattr(w.slide_canvas,'add_image') else None
r=[i['type'] for i in w.slide_canvas.items]`)); await wait(600)
  await p.mouse.click(1245, 280); await wait(1500); await shot('q1')
  const at = () => py(`
from PySide6.QtWidgets import QApplication as A
from PySide6.QtCore import QPoint
c=[x for x in A.allWidgets() if type(x).__module__=='app.widgets.cutout_window' and hasattr(x,'main') and x.isVisible()][-1]; p=c.main.mapToGlobal(QPoint(20,10)); r=[p.x(),p.y(),c.main.text(),c.note.text()]`)
  for (let i = 2; i < 5; i++) { const a = await at(); console.log(JSON.stringify(a)); const [x, y] = String(a).match(/\d+/g).map(Number); await p.mouse.click(x, y); await wait(3500); await shot('q' + i) }
  console.log(await py("i=w.slide_canvas.items[-1]; r=(i.get('path','')[:10],'uncut' in i)"), await p.evaluate(() => shine.cut.here))
}
