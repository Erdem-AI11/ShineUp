import shineweb
from PySide6.QtGui import QFontDatabase, QFont, QFontInfo
_o=shineweb._install_fonts
def g():
    _o()
    from PySide6.QtGui import QFontMetrics
    print(QFontDatabase.families())
    for f in QFontDatabase.families(): print(f, QFontDatabase.styles(f), [QFontDatabase.weight(f,s) for s in QFontDatabase.styles(f)])
    for n in ("Segoe UI","Georgia","Cambria","Bahnschrift","Segoe UI Semibold","Calibri","Arial","Impact","Times New Roman"):
        for w in (400,600,700): 
            q=QFont(n);q.setWeight(QFont.Weight(w)); i=QFontInfo(q); print(n,w,'->',i.family(),i.weight(),i.styleName())
shineweb._install_fonts=g
shineweb.main()
