import { open } from "./t.mjs"; import fs from "node:fs"; const run = process.argv[2] && fs.readFileSync(process.argv[2], "utf8")
const { b, p } = await open(undefined, { run, wait: 60000 }); await p.ready; await p.waitForTimeout(1500); await p.screenshot({ path: "/tmp/w/full/a.png" })
await p.mouse.click(230, 465); await p.waitForTimeout(4000); await p.screenshot({ path: "/tmp/w/full/b.png" }); await b.close()
