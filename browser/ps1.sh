source /tmp/w/q/ps.sh shiboken
$Q/qtw/bin/qt-cmake -G Ninja $Q/src/pyside-setup/sources/shiboken6 $C 2>&1 | grep -v "^-- Found\|Looking" | tail -40
ninja install 2>&1 | grep -v "^\[" | tail -30
