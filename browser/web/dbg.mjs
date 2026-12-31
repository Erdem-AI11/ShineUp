import { open } from './t.mjs'; import fs from 'node:fs'
const { b, p } = await open(undefined, { wait: 60000 }); await p.ready; await p.waitForTimeout(800)
console.log(await p.py(fs.readFileSync(process.argv[2], 'utf8')).catch(e => e.message.slice(-1500))); await p.waitForTimeout(+process.argv[4] || 500); if (process.argv[3]) await p.screenshot({ path: process.argv[3] }); await b.close()
