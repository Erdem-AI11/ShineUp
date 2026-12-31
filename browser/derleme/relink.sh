source /tmp/w/q/env.sh
emcc -fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -c $Q/stubs.c -o $Q/stubs.o
cd $Q/src/pyodide; rm -f dist/pyodide.asm.mjs
make dist/pyodide.asm.mjs 2>&1 | grep -v "^npm\|^em++ -o\|cache:INFO\|system_libs\|may need to be added\|EXPORTED_FUNCTIONS" | grep -v "duplicate sym" | tail -40 | cut -c1-400; ls -la dist
