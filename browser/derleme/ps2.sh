source /tmp/w/q/ps.sh pyside
export PYTHONPATH=$Q/pyw/site-packages
$Q/qtw/bin/qt-cmake -G Ninja $Q/src/pyside-setup/sources/pyside6 $C -DShiboken6_DIR=$Q/pyw/lib/cmake/Shiboken6 -DDISABLE_PYI=ON -DMODULES="Core;Gui;Widgets;Network;Svg;SvgWidgets;PrintSupport;Multimedia;WebSockets" -DBUILD_WITH_PCH=OFF 2>&1 | grep -v "^-- Found\|Looking\|Perform" | tail -50
