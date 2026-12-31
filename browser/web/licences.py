"""Writes licences.txt for the site: what the web version is made of, with every licence in full."""
import glob, json, os, re, sys
from pathlib import Path
Q, M = Path('/tmp/w/q/src'), Path('/tmp/w/fs/node_modules')
C = Q / 'pyodide/cpython/build'
OUT = re.compile(r'D3D12|Vulkan|Android|Gradle|Wayland|Wlr|Presentation Time|macOS|Cocoa|Wintab|XCB|DBus|dbus|cmake|Catch2|^Cycle|Linux Perf|Valgrind|^SQLite|Direct3D')
SHORT = '''

ALSO IN THE WEB VERSION
The web version is the same program, built to run inside the browser. All licences in full: licences.txt beside this page. Our changes, our own parts and how it is built: https://github.com/Erdem-AI11/ShineUp/tree/main/browser
Qt 6.12.1, The Qt Company. GNU LGPL version 3. Changed for Shine Up; its browser part ("shineqpa") is our own, under the same licence. https://www.qt.io
PySide6 and Shiboken6 6.12.1, The Qt Company. GNU LGPL version 3. Changed for Shine Up.
Python 3.14, Python Software Foundation. PSF License. https://www.python.org
Pyodide 314.0.8, Pyodide contributors and Mozilla. Mozilla Public License 2.0. Changed for Shine Up. https://pyodide.org
PDF.js, Mozilla. Apache License 2.0. https://mozilla.github.io/pdf.js
ONNX Runtime Web 1.31.1, Microsoft. MIT License. https://onnxruntime.ai
Mediabunny. Mozilla Public License 2.0. https://mediabunny.dev
Twemoji, Twitter and contributors, drawings CC BY 4.0; as a font by Mozilla, Apache License 2.0. https://github.com/mozilla/twemoji-colr
Fonts, all under the SIL Open Font License 1.1: Anton, Arimo, Barlow, Caladea, Comic Neue, Cousine, Gelasio, Inconsolata, Noto Sans Symbols 2, STIX Two Math, Tinos. Shine Up Sans is made from Selawik (Microsoft) and Shine Up Text from Carlito; their line heights were changed.
'''
def read(p): return Path(p).read_text('utf8', 'replace').replace('\r\n', '\n').strip()
def full(app):
    parts = [read(app / 'assets/licences.txt') + SHORT]; seen = {}
    def add(name, text):
        if text in seen: text = f'The same text as under "{seen[text]}".'
        else: seen[text] = name
        parts.append('\n\n' + '=' * 70 + f'\n{name}\n' + '=' * 70 + '\n' + text)
    L = Q / 'qtbase/LICENSES'
    for n, f in (('GNU GPL version 3', 'GPL-3.0-only'), ('GNU LGPL version 3', 'LGPL-3.0-only'), ('Mozilla Public License 2.0', 'MPL-2.0'), ('Apache License 2.0', 'Apache-2.0'), ('Creative Commons Zero 1.0', 'CC0-1.0'), ('Unicode License 3.0', 'Unicode-3.0')): add(n, read(L / f'{f}.txt'))
    add('Python', read(C / 'Python-3.14.2/LICENSE')); add('Python: the parts it includes', read(C / 'Python-3.14.2/Doc/license.rst'))
    for n, f in (('libffi', 'libffi/LICENSE'), ('Zstandard', 'zstd/LICENSE'), ('hiwire', 'hiwire/LICENSE'), ('XZ Utils (liblzma)', 'lzma/COPYING')): add(n, read(C / f))
    parts.append('\n\nSQLite is in the public domain.')
    add('Emscripten', read('/tmp/w/q/src/pyodide/emsdk/emsdk/upstream/emscripten/LICENSE')); add('musl', read('/tmp/w/q/src/pyodide/emsdk/emsdk/upstream/emscripten/system/lib/libc/musl/COPYRIGHT'))
    for p in sorted(glob.glob(str(Q / 'qtbase/src/**/qt_attribution.json'), recursive=True)):
        d = json.load(open(p, encoding='utf8'), strict=False)
        for e in d if isinstance(d, list) else [d]:
            if OUT.search(e['Name'] + ' ' + e.get('QtUsage', '')[:0]): continue
            fs = e.get('LicenseFiles') or e.get('LicenseFile') or []; fs = [fs] if isinstance(fs, str) else fs
            who = e.get('Copyright', ''); who = '\n'.join(who) if isinstance(who, list) else who
            texts = [read(Path(p).parent / f) for f in fs if (Path(p).parent / f).is_file()]
            add('In Qt: ' + e['Name'], '\n'.join([who.strip(), 'Licence: ' + e.get('LicenseId', ''), '']) + '\n\n'.join(texts))
    for p in sorted((M / 'pdfjs-dist').rglob('LICENSE*')): add(f'PDF.js: {p.relative_to(M / "pdfjs-dist")}', read(p))
    for d in sorted((M / '@fontsource').iterdir()): add('Font: ' + d.name, read(d / 'LICENSE'))
    add('Font: Selawik', '(c) 2015 Microsoft Corporation (www.microsoft.com), with Reserved Font Name Selawik. SIL Open Font License 1.1, as above.')
    add('Font: STIX Two Math', read(glob.glob('/tmp/w/fs/*OFL.txt')[0]))
    return '\n'.join(parts) + '\n'
if __name__ == '__main__':
    t = full(Path('/tmp/w/r36')); print(len(t), t.count('=' * 70) // 2)
