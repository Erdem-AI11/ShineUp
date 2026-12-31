export default async ({ p, py, wait, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  await py("w.slide_canvas.add_text('x',100,100,900,40,28); w.slide_canvas.update()"); await wait(400)
  await p.mouse.click(853, 500); await wait(300)
  const d = await c.newCDPSession(p), key = async (k, code, vk, modifiers = 0) => { await d.send('Input.dispatchKeyEvent', { type: 'keyDown', key: k, code, windowsVirtualKeyCode: vk, text: k, modifiers }); await d.send('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code, windowsVirtualKeyCode: vk, modifiers }); await wait(60) }
  console.log(await py("w.slide_canvas.selected=0; w.slide_canvas.selectionChanged.emit(0); w.slide_canvas.setFocus(); r=[(n,) for n in dir(w.slide_canvas) if 'inline' in n]")); await wait(300)
  for (const ch of 'aşğıÇ') await key(ch, 'KeyA', 65); await key('@', 'KeyQ', 81, 3); await key('€', 'KeyE', 69, 3); await p.keyboard.press('Enter'); await key('b', 'KeyB', 66); await p.keyboard.press('Backspace'); await key('c', 'KeyC', 67)
  // an on-screen keyboard or a word from an input method
  await d.send('Input.insertText', { text: ' kelime' }); await wait(200); await d.send('Input.insertText', { text: ' iki' }); await wait(300)
  await d.send('Input.imeSetComposition', { text: 'ê', selectionStart: 1, selectionEnd: 1 }); await wait(100); await d.send('Input.insertText', { text: 'ê' }); await wait(300)
  await py('w.slide_canvas.finish_inline_edit()'); console.log(await py("r=[repr(i.get('text')) for i in w.slide_canvas.items]"))
}
