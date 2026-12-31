export default async ({ p, py, shot, put, wait }) => {
  console.log(await p.evaluate(() => { const q = document.getElementById('qt'); const walk = (n, d) => d > 5 ? '' : [...n.children].map(c => ' '.repeat(d) + c.tagName + '.' + c.className + '#' + c.id + (c.shadowRoot ? ' SHADOW\n' + walk(c.shadowRoot, d + 1) : '') + '\n' + walk(c, d + 1)).join(''); return walk(q.parentNode, 0) }))
}
