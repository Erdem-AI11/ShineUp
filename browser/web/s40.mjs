export default async ({ p, py, shot, put, wait }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  await p.evaluate(() => { globalThis.keys = []; const real = KeyboardEvent.prototype.preventDefault, orig = Event.prototype.preventDefault; Event.prototype.preventDefault = function () { if (this.type === 'keydown') this.byApp = true; return orig.call(this) }; window.addEventListener('keydown', e => { orig.call(e); setTimeout(() => keys.push(`${e.ctrlKey ? 'C+' : ''}${e.key} ${e.byApp ? 'app' : 'BROWSER'}`), 50) }, true) })
  for (const k of ['Control+f', 'Escape', 'Escape', 'Control+s', 'Escape', 'Control+p', 'Escape', 'Control+d', 'Control+h', 'Control+o', 'Escape','Control+g', 'Control+u', 'F1', 'Escape', 'F5', 'Escape', 'Control+b', 'Control+j','Tab', 'Control+=', 'Control+0', 'F11', 'F12']) { await p.keyboard.press(k); await wait(700) }
  console.log(await p.evaluate(() => keys.join(', ')))
}
