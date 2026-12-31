# Shine Up in the browser

The same program (`app/` in this repository), run in the browser by Python (Pyodide), PySide6 and Qt compiled to WebAssembly.
The built page is in `docs/web`.

- `web/`: the page and what stands in for Windows there; `pack.py` puts it together, `s*.mjs` and `tests.mjs` try it
- `shineqpa/`: our own platform plugin for Qt, under the GNU LGPL version 3
- `yamalar/`: changes to Qt, Qt Multimedia, PySide6 (all 6.12.1) and Pyodide 314.0.8, under the licences of those projects
- `derleme/`: the build scripts; `yazitipi/`: how the fonts were made; `sunucu/`: the photo search on the server
