import { open } from './t.mjs'
import fs from 'node:fs'
const { b, p } = await open(); p.quiet = true; await p.ready
const need = JSON.parse(fs.readFileSync('/tmp/w/full/names.json'))
console.log(await p.py(`
import json, importlib
need = json.loads(${JSON.stringify(JSON.stringify(need))})
out = []
for m, names in need.items():
    try: mod = importlib.import_module(m)
    except Exception as e: out.append(m + ' MISSING ' + str(sorted(set(f for v in names.values() for f in v)))); continue
    for n, files in names.items():
        if not hasattr(mod, n): out.append(f'{m}.{n}: {files}')
'\\n'.join(out)
`)); await b.close()
