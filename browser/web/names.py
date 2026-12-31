import ast,pathlib,json
need={}
root=pathlib.Path('/tmp/w/r36')
for p in list((root/'app').rglob('*.py'))+list(root.glob('*.py')):
    t=ast.parse(p.read_text(encoding='utf-8-sig'))
    for n in ast.walk(t):
        if isinstance(n,ast.ImportFrom) and (n.module or '').startswith('PySide6'):
            for a in n.names: need.setdefault(n.module,{}).setdefault(a.name,set()).add(str(p.relative_to(root)))
print(json.dumps({m:{k:sorted(v) for k,v in d.items()} for m,d in need.items()}))
