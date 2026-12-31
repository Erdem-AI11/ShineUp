export default async ({ p, py, shot, wait }) => {
  const it = () => py("r=[(i['type'],i.get('text')) for i in w.slide_canvas.items]")
  await py("w.start_blank_slide()"); await wait(1200)
  await p.mouse.click(950, 853); await wait(1500); await p.keyboard.type('Ada\nCan', { delay: 40 }); await p.keyboard.press('Enter'); await p.keyboard.type('Ece\nŞule', { delay: 40 }); await wait(700); await shot('q1')
  console.log(await py("r=(type(w.focusWidget()).__name__, repr(w._wheel_window.names.toPlainText()) if w._wheel_window else None)"))
  await p.mouse.click(911, 669); await wait(1200); await shot('q2'); console.log(await it())
  await p.keyboard.press('F5'); await wait(2500); await p.mouse.click(720, 450); await wait(700); await shot('q3'); await wait(6000); await shot('q4')
}
