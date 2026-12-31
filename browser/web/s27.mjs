export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/page.html', '/tmp/page.html')
  await py(`
from PySide6.QtWidgets import QWidget
from app.widgets.web_view import WebBox
from app import web_slides
web_slides._INNER=web_slides._INNER.replace("shoot().catch(()=>'')","shoot().catch(e=>'ERR '+e.message+e.stack)")
html=open('/tmp/page.html').read()
x=w._x=QWidget(); x.setGeometry(100,100,640,360); b=w._b=WebBox(x); b.setGeometry(x.rect()); x.show(); b.run(html,1280)
wait(1500)`)
  await shot('q1'); console.log((await p.evaluate(()=>shine.web.picture(1))).slice(0,300))
}
