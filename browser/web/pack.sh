/tmp/w/q/mamba/envs/b/bin/python3.14 /tmp/w/full/pack.py "$@" 2>&1 | grep -v isplays.py | tail -${PT:-3} | cut -c1-600
