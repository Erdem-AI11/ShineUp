export default async ({ p, py, shot, put, wait }) => {
  p.on('download', d => console.log('NAME', JSON.stringify(d.suggestedFilename())))
  await p.evaluate(() => { const o = shine.download; shine.download = (n, b) => { console.log('N', n, [...n].map(c => c.codePointAt(0).toString(16)).join(' ')); o(n, b) } })
  console.log(await py(`import sys; r=sys.getfilesystemencoding(); from pathlib import Path; Path('/İndirilenler').mkdir(exist_ok=True); Path('/İndirilenler/Güneş Sis.txt').write_text('a'); Path('/İndirilenler/gunes.pdf').write_text('a')`)); await wait(3500)
  await p.evaluate(() => shine.download('Güneş b.pdf', new Uint8Array([1, 2]))); await wait(1000)
}
