// a contest against a stand-in server, and the name wheel
const ask = async (n, b = {}) => (await fetch('http://127.0.0.1:8130/' + n, { method: 'POST', body: JSON.stringify(b) })).json()
export default async ({ p, py, shot, wait, c }) => {
  const bad = []
  await c.route('https://fiykzrspqpibppsijkvk.supabase.co/**', async r => { const q = r.request(), h = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' }
    if (q.method() === 'OPTIONS') return r.fulfill({ headers: h })
    const n = q.url().split('/').pop(), a = await fetch('http://127.0.0.1:8130/' + n, { method: 'POST', body: q.postData() }); const t = await a.text(); if (!a.ok) bad.push(n + ' ' + t); return r.fulfill({ status: a.status, headers: h, contentType: 'application/json', body: t }) })
  await py("w.start_blank_slide()"); await wait(1500); await shot('q1')
  console.log(await py(`
for n,(q,o) in enumerate((("Güneş'e en yakın gezegen hangisi?",["Merkür","Venüs","Mars","Jüpiter"]),("En büyük gezegen hangisi?",["Satürn","Jüpiter","Dünya","Neptün"]))):
    if n: w.add_question_slide()
    from app.poll_items import new_poll
    v=dict(contest=True,question=q,options=o,correct=n,seconds=15,shuffle=False); w.place_poll(v)
r=(len(w.design_pages),[i['type'] for i in w.slide_canvas.items]); w.show_design_page(0)`)); await wait(600); await shot('q2')
  await p.keyboard.press('F5'); await wait(4500); await shot('q3')
  const code = (await ask('codes'))[0]; console.log('code', code)
  const toks = []; for (const n of ['Ece', 'Mert', 'Zeynep']) { const t = crypto.randomUUID(); toks.push(t); console.log(JSON.stringify(await ask('contest_join', { p_code: code, p_token: t, p_name: n })).slice(0, 120)) }
  await wait(2500); await shot('q4')
  await p.keyboard.press('ArrowRight'); await wait(6000); await shot('q5')
  for (let i = 0; i < 3; i++) console.log(JSON.stringify(await ask('contest_answer', { p_code: code, p_token: toks[i], p_q: 1, p_choice: i ? 1 : 0 })).slice(0, 120))
  await wait(3000); await shot('q6'); await p.keyboard.press('ArrowRight'); await wait(2500); await shot('q7'); await p.keyboard.press('ArrowRight'); await wait(2500); await shot('q8')
  await p.keyboard.press('Escape'); await wait(1500); await shot('q9'); console.log(bad.join('\n'))
}
