export default async ({ p, py, shot, put, wait, c }) => {
  await p.evaluate(async () => { await navigator.serviceWorker.ready }); console.log('kept', await p.evaluate(async () => (await (await caches.open('shineup')).keys()).length))
  const q = p, t = async l => { const a = Date.now(); await q.goto('http://127.0.0.1:8123/'); await q.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 60000 }); console.log(l, Date.now() - a) }
  await t('again'); await c.setOffline(true); await t('offline'); await shot('q1')
}
