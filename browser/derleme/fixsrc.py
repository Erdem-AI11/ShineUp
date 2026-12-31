import re,os
S='src/pyside-setup/sources/pyside6/PySide6/'
for m in "Core Gui Widgets Network Svg SvgWidgets PrintSupport Multimedia WebSockets".split():
    n='Qt'+m; g=f'psb/pyside/PySide6/{n}/PySide6/{n}'
    if not os.path.isdir(g): print(n,'not generated');continue
    have=set(os.listdir(g)); p=S+n+'/CMakeLists.txt'; s=open(p).read()
    named=set(re.findall(r'(\w+_wrapper\.cpp)',s)); miss=[x for x in named if x not in have]
    extra=[x for x in have if x.endswith('.cpp') and x not in named]
    print(n,'missing',miss,'extra',extra)
    for x in miss: s=re.sub(r'\$\{\w+\}/'+re.escape(x)+r'\n?','',s)
    open(p,'w').write(s)
