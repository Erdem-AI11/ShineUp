export default async ({ p, py, shot, put, wait }) => {
  console.log(await p.evaluate(() => { const o=[]; const w=(e,d)=>{ if(d>9)return; o.push(' '.repeat(d)+e.tagName+'#'+e.id+'.'+e.className+' '+(e.getAttribute('style')||'').slice(0,120)); if(e.shadowRoot)[...e.shadowRoot.children].forEach(c=>w(c,d+1)); [...e.children].forEach(c=>w(c,d+1)) }; w(document.getElementById('qt'),0); return o.filter(l=>!/STYLE|qt-screen-reader|LI|accessib/.test(l)).slice(0,50).join('\n') }))
}
