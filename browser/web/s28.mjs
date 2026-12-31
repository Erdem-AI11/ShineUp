export default async ({ p, py, shot, put, wait, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  await p.mouse.click(359, 860); await wait(1200); const st = "r=(w.icon_drawer.isVisible(), w.icon_picker.field.hasFocus(), w.icon_picker.field.text())"
  await p.mouse.click(1300, 200); await wait(300); console.log(await py(st)); await shot('q1'); await p.keyboard.type('ev'); await wait(300); console.log(await py(st)); await p.keyboard.press('Escape'); await wait(300); console.log('esc', await py(st))
  const cdp = await c.newCDPSession(p)
  const touch = (type, ...pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(([x, y, id]) => ({ x, y, id: id ?? 0 })) })
  const tap = async (x, y) => { await touch('touchStart', [x, y]); await wait(40); await touch('touchEnd'); await wait(400) }
  await tap(211, 860); await shot('q2'); console.log('popup', await py("from PySide6.QtWidgets import QApplication; r=str(QApplication.activePopupWidget())"))
  await tap(400, 400); await wait(300); await shot('q3'); console.log(await py("r=[(i['type'],i['x'],i['y']) for i in w.slide_canvas.items], w.slide_canvas.inline_editor is not None"))
  await p.keyboard.type('Dokunma'); await wait(200); await tap(1000, 650); await shot('q4'); console.log(await py("r=[i.get('text') for i in w.slide_canvas.items]"))
  // drag by finger
  await touch('touchStart', [500, 420]); for (let i = 1; i < 12; i++) { await touch('touchMove', [500 + i * 15, 420 + i * 8]); await wait(16) } await touch('touchEnd'); await wait(400)
  console.log(await py("r=[(i['type'],i['x'],i['y']) for i in w.slide_canvas.items]"))
  // board
  p.py("import shineweb; from PySide6.QtCore import QTimer; QTimer.singleShot(0, shineweb.window.open_whiteboard)"); await wait(2000); await shot('q5')
  await touch('touchStart', [300, 300, 1], [900, 300, 2]); for (let i = 1; i < 20; i++) { await touch('touchMove', [300 + i * 10, 300 + 10 * i, 1], [900 - i * 10, 300 + i * 10, 2]); await wait(16) } await touch('touchEnd'); await wait(500); await shot('q6')
}
