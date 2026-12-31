import fs from 'node:fs'
export default async ({ p, py, wait, shot, put }) => {
  let zip; p.on('download', async d => { console.log('DOWNLOAD', d.suggestedFilename()); await d.saveAs(zip = '/tmp/w/full/out.zip') })
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(500)
  await py('w.open_settings()'); await wait(700); await p.mouse.click(131, 550); await wait(500); await shot('q1')
  await py('w.back_up_presentations(True)'); await wait(6000); await shot('q2'); console.log(zip && fs.statSync(zip).size)
  console.log(await py(`
import shutil
w.settings['confirm_close_tab']=False; w.close_workspace_tab(1)
for f in w.projects_dir.iterdir():
    if (f/'project.json').exists(): shutil.rmtree(f)
w.refresh_project_list(); r=[x.name for x in w.projects_dir.iterdir()]`)); await wait(500)
  p.on('filechooser', c => c.setFiles(zip)); py('w.restore_backup()', 30000); await wait(3500); await shot('q3'); console.log(await p.evaluate(() => JSON.stringify([...document.querySelector('#qt').firstElementChild.shadowRoot.querySelectorAll('.shown')].map(w => [w.style.zIndex, w.style.display, w.offsetWidth, w.offsetHeight, w.className])))); await p.keyboard.press('Enter'); await wait(500); console.log(await py('r=[x.name for x in w.projects_dir.iterdir()]'))
}
