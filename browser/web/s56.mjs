export default async ({ p, py, shot, wait }) => {
  const st = async t => console.log(t, await py("from PySide6.QtWidgets import QApplication as A; r=(w.slide_canvas.draw_tool, str(A.activeWindow())[:60], str(A.focusWidget())[:60], str(A.activeModalWidget())[:50], str(A.activePopupWidget())[:50], [i['type'] for i in w.slide_canvas.items])"))
  await p.mouse.click(225, 430); await wait(1500); await p.mouse.click(210 + 1590, 0).catch(() => {}); await st('hub'); await p.mouse.click(380, 205); await wait(1800); await st('blank')
  await p.mouse.click(210, 853); await wait(600); await st('tool'); await shot('q1'); await p.mouse.click(420, 300); await wait(500); await st('click'); await p.keyboard.type('Işık ve', { delay: 30 }); await wait(400); await st('typed'); await shot('q2')
}
