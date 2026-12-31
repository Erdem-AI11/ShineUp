import fs from 'node:fs'
export default async ({ p, py, shot, put, wait }) => {
  p.on('download', async d => { const f = '/tmp/w/full/out-' + d.suggestedFilename().replace(/[^\w.]/g, '_'); await d.saveAs(f); console.log('GOT', f, fs.statSync(f).size) })
  p.on('filechooser', async c => { console.log('CHOOSER', await c.element().getAttribute('accept')); await c.setFiles('/tmp/w/full/test/a.pptx') })
  await wait(500); await p.mouse.click(530, 440); await wait(3500); await shot('q1'); await wait(2500); await shot('q2')
  for (const [i, y] of [[3, 142], [4, 175], [5, 240], [6, 306], [7, 273]]) {
    await p.mouse.click(1121, 63); await wait(700); await p.mouse.click(1210, y); await wait(6000); await shot('q' + i); await p.keyboard.press('Escape'); await wait(400)
  }
}
