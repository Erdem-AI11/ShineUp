"""Gathers the page: the app, its fonts and PySide's Python files into app.zip, and the wasm build beside it."""
import json, os, shutil, sys, zipfile
from pathlib import Path
Q, HERE, APP = Path('/tmp/w/q'), Path('/tmp/w/full'), Path(sys.argv[1] if len(sys.argv) > 1 else '/tmp/w/r36')
S = HERE / 'site'; (S / 'py').mkdir(parents=True, exist_ok=True)
z = zipfile.ZipFile(S / 'app.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=9)
# Compiled beforehand, so the browser doesn't have to: a third of the start.
import importlib.util, marshal
LANGUAGES = ("en", "tr", "de", "fr", "es", "it", "pt_BR", "nl", "az", "ru", "pl", "id")
assert sys.version_info[:2] == (3, 14), 'run with ' + str(Q / 'mamba/envs/b/bin/python3.14')
def compiled(name, text):
    code = compile(text, '/' + name, 'exec', dont_inherit=True, optimize=0)
    return importlib.util.MAGIC_NUMBER + (1).to_bytes(4, 'little') + b'\0' * 8 + marshal.dumps(code)
def info(name):                                # no dates: the same files give the same archive
    one = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)); one.compress_type = zipfile.ZIP_DEFLATED; one.external_attr = 0o644 << 16; return one
def write(path, name):
    if str(name).endswith('.py'): z.writestr(info(name + 'c'), compiled(name, Path(path).read_bytes()))
    else: z.writestr(info(name), Path(path).read_bytes())
z.write = write
def tree(src, to, skip=()):
    for p in sorted(src.rglob('*')):
        r = p.relative_to(src)
        if p.is_file() and '__pycache__' not in r.parts and p.suffix not in ('.a', '.pyi', '.pyc') and not any(str(r).startswith(s) for s in skip): z.write(p, f'{to}/{r}')
tree(APP / 'app', 'app/app'); tree(HERE / 'shaders', 'app/assets/shaders'); tree(APP / 'assets', 'app/assets', ('shaders/', 'ShineUp-desktop.ico', 'ShineUp-file.ico', 'ShineUp-pdf.ico', 'ShineUp-pptx.ico', 'licences.txt'))
sys.path.insert(0, str(HERE)); import licences
z.writestr(info('app/assets/licences.txt'), licences.read(APP / 'assets/licences.txt') + licences.SHORT)
for p in APP.glob('*.py'):
    if p.name != 'main.py': z.write(p, f'app/{p.name}')
T = Path('/tmp/w/venv').glob('lib/python3*/site-packages/PySide6/Qt/translations'); T = next(T)
for q in T.glob('qtbase_*.qm'):
    if q.stem[7:] in LANGUAGES: z.write(q, f'tmp/w/q/qtw/translations/{q.name}')
tree(HERE / 'fonts', 'fonts'); [z.write(HERE / 'src' / n, 'web/' + n) for n in ('shineweb.py', 'webmedia.py')]
SP = 'lib/python3.14/site-packages'
tree(Q / 'pyw/site-packages/shiboken6', f'{SP}/shiboken6')
B = Q / 'psb/pyside/PySide6'
for n in ('__init__.py', '_config.py', '_git_pyside_version.py'): z.write(B / n, f'{SP}/PySide6/{n}')
tree(B / 'support', f'{SP}/PySide6/support')
for d in Path('/tmp/w/full/pip').glob('*'):
    if d.is_dir(): tree(d, f'{SP}/{d.name}')
    else: z.write(d, f'{SP}/{d.name}')
z.close()
for n in ('pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip'):
    p = Q / 'src/pyodide/dist' / n
    if p.exists(): shutil.copy(p, S / 'py' / n)
with zipfile.ZipFile(S / 'py/python_stdlib.zip') as old, zipfile.ZipFile(S / 'py/new.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as new:
    for n in old.namelist():
        d = old.read(n)
        if n.endswith('.py'): n, d = n + 'c', compiled('lib/python314.zip/' + n, d)
        if not n.endswith('/'): new.writestr(info(n), d)
(S / 'py/new.zip').replace(S / 'py/python_stdlib.zip')
# numpy, lxml and Pillow come only when something needs them.
W = Path('/tmp/w/wheels'); whole = json.load(open(Q / 'full-lock.json'))
some = {n: whole['packages'][n] for n in ('numpy', 'lxml', 'pillow')}
for one in some.values(): shutil.copy(W / one['file_name'], S / 'py')
json.dump({**whole, 'packages': some}, open(S / 'py/pyodide-lock.json', 'w'))
D = Path('/tmp/w/fs/node_modules/pdfjs-dist'); (S / 'pdf').mkdir(exist_ok=True)
for n in ('pdf.min.mjs', 'pdf.worker.min.mjs'): shutil.copy(D / 'build' / n, S / 'pdf' / n)
for n in ('cmaps', 'standard_fonts', 'wasm'): shutil.copytree(D / n, S / 'pdf' / n, dirs_exist_ok=True)
(S / 'lib').mkdir(exist_ok=True); shutil.copy('/tmp/w/fs/node_modules/mediabunny/dist/bundles/mediabunny.min.mjs', S / 'lib')
for n in ('index.html', 'film.js', 'signedin.html'): shutil.copy(HERE / 'src' / n, S / n)
(S / 'ort').mkdir(exist_ok=True); shutil.copy(HERE / 'src/cut.js', S / 'cut.js')
for n in ('ort.wasm.min.mjs', 'ort-wasm-simd-threaded.mjs', 'ort-wasm-simd-threaded.wasm'): shutil.copy(Path('/tmp/w/ort/package/dist') / n, S / 'ort' / n)
shutil.copy('/tmp/w/web/src/icon.png', S / 'icon.png')
(S / 'licences.txt').write_text(licences.full(APP), 'utf8')
big = {p.name: p.stat().st_size for p in (S / 'app.zip', S / 'py/pyodide.asm.wasm', S / 'py/python_stdlib.zip')}
shutil.copy(Q / 'src/shineqpa/desk.js', S / 'desk.js')
(S / 'boot.js').write_text((HERE / 'src/boot.js').read_text('utf8').replace('{/*SIZES*/}', json.dumps(big)), 'utf8')
import hashlib
sums = {p.relative_to(S).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()[:12] for p in sorted(S.rglob('*')) if p.is_file() and p.name not in ('sw.js', 'signedin.html')}
(S / 'sw.js').write_text((HERE / 'src/sw.js').read_text('utf8').replace('{/*FILES*/}', json.dumps(sums)), 'utf8')
print({p.name: p.stat().st_size // 1024 for p in S.rglob('*') if p.is_file() and 'pdf' not in p.parts})
