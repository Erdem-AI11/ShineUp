source /tmp/w/q/env.sh
cd /tmp/w/q/psb/pyside/PySide6
for m in Core Gui Widgets Network Svg SvgWidgets PrintSupport Multimedia WebSockets; do llvm-nm --defined-only -g -A libQt$m.a 2>/dev/null | awk -v m=$m '$(NF-1)!="W" && $(NF-1)!="V" {print $NF, m, $1}' ; done | sort -u -k1,2 > /tmp/w/q/syms.txt
awk '{print $1}' /tmp/w/q/syms.txt | sort | uniq -d > /tmp/w/q/dups.txt; wc -l /tmp/w/q/dups.txt; grep -F -w -f /tmp/w/q/dups.txt /tmp/w/q/syms.txt | awk '{print $2,$3}' | sort | uniq -c
