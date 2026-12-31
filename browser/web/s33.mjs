import fs from 'node:fs'
export const opt = { permissions: ['clipboard-read', 'clipboard-write'] }
export default async ({ p, py, shot, put, wait, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  const items = "r=[(i['type'],i.get('text'),round(i['x']),round(i['y'])) for i in w.slide_canvas.items]"
  await p.evaluate(() => navigator.clipboard.writeText('Dışarıdan gelen yazı')); await p.mouse.click(700, 600); await wait(200)
  await p.keyboard.press('Control+v'); await wait(700); console.log('paste text', await py(items))
  await p.evaluate(async () => { const k = new OffscreenCanvas(200, 100), g = k.getContext('2d'); g.fillStyle = 'teal'; g.fillRect(0, 0, 200, 100); await navigator.clipboard.write([new ClipboardItem({ 'image/png': await k.convertToBlob() })]) })
  await p.keyboard.press('Escape'); await p.mouse.click(1000, 650); await p.keyboard.press('Control+v'); await wait(900); console.log('paste image', await py(items))
  await p.keyboard.press('Control+c'); await wait(400); await p.keyboard.press('Control+v'); await wait(600); console.log('copy object', await py(items))
  await p.keyboard.press('Control+z'); await wait(400); console.log('undo', await py("r=len(w.slide_canvas.items)")); await p.keyboard.press('Control+y'); await wait(400); console.log('redo', await py("r=len(w.slide_canvas.items)"))
  // drop a picture file from outside
  await p.evaluate(b => {
    const t = new DataTransfer(); t.items.add(new File([Uint8Array.from(atob(b), x => x.charCodeAt(0))], 'resim.png', { type: 'image/png' }))
    const root = document.querySelector('#qt').firstElementChild.shadowRoot, el = root.querySelector('.window.shown, .shown')
    for (const k of ['dragenter', 'dragover', 'drop']) el.dispatchEvent(new DragEvent(k, { dataTransfer: t, bubbles: true, cancelable: true, composed: true, clientX: 600, clientY: 400 }))
  }, fs.readFileSync('/tmp/w/full/site/icon.png').toString('base64')); await wait(1500); console.log('drop', await py(items)); await shot('q1')
}
