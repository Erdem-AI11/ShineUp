// at the address it will have: opens, is kept, and opens again without the internet
export default async ({ p, py, shot, wait, c }) => {
  await wait(9000); await c.setOffline(true); const t = Date.now(); await p.reload(); await p.waitForFunction(() => document.getElementById('card').hidden, null, { timeout: 60000 }).catch(e => console.log(String(e))); console.log('offline again', Date.now() - t, p.url()); await wait(700); await shot('q1')
}
