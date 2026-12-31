import fs from 'node:fs'
export default async ({ p, py, shot, put, wait }) => {
  p.on('download', async d => { const f = '/tmp/w/full/out-' + d.suggestedFilename().replace(/[^\w.]/g, '_'); await d.saveAs(f); console.log('GOT', f, fs.statSync(f).size) })
  p.on('filechooser', async c => { console.log('CHOOSER', await c.element().getAttribute('accept')); await c.setFiles('/tmp/w/full/test/a.pptx') })
  await p.mouse.click(1000, 800)
  console.log(await py(`w.import_presentation(); r=w.pages.currentIndex()`)); await shot('q1')
}
