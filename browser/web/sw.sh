cd /tmp/w/full; rm -f /tmp/w/full/q*.png; timeout ${TL:-116} node drive.mjs ${S:-sweep.mjs} 2>&1 | grep -v "^> \(Load\|ready\)" | cut -c1-${CUT:-1200}
n=$(ls q*.png 2>/dev/null | wc -l); [ $n -gt 0 ] && /tmp/w/venv/bin/python sheet.py $n ${K:-3} q
