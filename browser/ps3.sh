source /tmp/w/q/ps.sh pyside
ninja -k 0 "$@" > $Q/ps.log 2>&1; tail -3 $Q/ps.log | cut -c1-500
