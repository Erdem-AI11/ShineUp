source /tmp/w/q/env.sh
I=$PYODIDE_ROOT/cpython/installs/python-3.14.2
mkdir -p $Q/psb/$1 && cd $Q/psb/$1
shift
C="-DCMAKE_BUILD_TYPE=Release -DQFP_SHIBOKEN_HOST_PATH=$Q/host -DQFP_PYTHON_HOST_PATH=$CONDA_PREFIX/bin/python -DPython_INCLUDE_DIR=$I/include/python3.14 -DPython_LIBRARY=$I/lib/libpython3.14.a -DPython_SOABI=cpython-314-wasm32-emscripten -DPython_EXECUTABLE=$CONDA_PREFIX/bin/python -DQFP_PYTHON_SITE_PACKAGES=$Q/pyw/site-packages -DCMAKE_INSTALL_PREFIX=$Q/pyw -DBUILD_TESTS=OFF -DQFP_NO_STRIP=ON -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_CXX_COMPILER_LAUNCHER=ccache"
export EMCC_CFLAGS="-fPIC -fwasm-exceptions -sSUPPORT_LONGJMP=wasm -msimd128"
