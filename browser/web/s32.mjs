// signing in against a stand-in server; nothing leaves this computer
export default async ({ p, py, shot, put, wait, c }) => {
  const seen = []
  await c.route('https://fiykzrspqpibppsijkvk.supabase.co/**', async r => { const q = r.request(), u = new URL(q.url()), cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': '*' }; if (q.method() !== 'OPTIONS') seen.push(q.method() + ' ' + u.pathname)
    if (u.pathname.endsWith('/settings')) return r.fulfill({ headers: cors, json: { external: { google: true, email: true } } })
    if (u.pathname.endsWith('/authorize')) { seen.push('BACK ' + u.searchParams.get('redirect_to')); return r.fulfill({ status: 302, headers: { location: u.searchParams.get('redirect_to') + '?code=abc123' } }) }
    if (u.pathname.endsWith('/token')) { seen.push('CODE ' + q.postData()?.slice(0, 40)); return r.fulfill({ headers: cors, json: { access_token: 'a', refresh_token: 'r', expires_in: 3600, user: { id: 'u1', email: 'deneme@example.com' } } }) }
    return r.fulfill({ headers: cors, json: [] }) })
  await p.mouse.click(1253, 62); await wait(2000); await shot('q1')
  await py(`
from app.account import account, run_async
def ok(x): w._said='OK'
def no(x): w._said='NO '+x
w._said=None; run_async(w, lambda: account().sign_in_with('google'), ok, no)
wait(3500); r=(w._said, account().signed_in, account().email)`).then(r => console.log(r)); await shot('q2'); console.log(seen.join('\n'))
}
