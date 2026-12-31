source /tmp/w/q/env.sh
ninja -C $Q/qtb/$1 install > $Q/$1.log 2>&1; tail -2 $Q/$1.log | cut -c1-300
