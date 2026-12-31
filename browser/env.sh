export Q=/tmp/w/q MAMBA_ROOT_PREFIX=/tmp/w/q/mamba
export CONDA_PREFIX=$Q/mamba/envs/b PYODIDE_ROOT=$Q/src/pyodide
export PATH=$CONDA_PREFIX/bin:/usr/local/bin:/usr/bin:/bin
export EMSDK=$PYODIDE_ROOT/emsdk/emsdk EM_CONFIG=$PYODIDE_ROOT/emsdk/emsdk/.emscripten
[ -f $EMSDK/upstream/emscripten/emcc.py ] && export PATH=$EMSDK/upstream/emscripten:$EMSDK/upstream/bin:$PATH
export CCACHE_DIR=$Q/ccache CCACHE_MAXSIZE=20G
export SHIBOKEN_WASM_SYSROOT=$Q/src/pyodide/emsdk/emsdk/upstream/emscripten/cache/sysroot LLVM_INSTALL_DIR=$CONDA_PREFIX
