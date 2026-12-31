from PySide6.QtGui import *
o=[]
o.append(str({k:QFont.substitutes(k) for k in ('Georgia','Cambria','Segoe UI','Times New Roman')}))
o.append(str((QFontDatabase.hasFamily('Georgia'),QFontInfo(QFont('Georgia')).family(),QFontInfo(QFont('Cambria')).family())))
for px in (12,30,40):
    f=QFont('Georgia'); f.setPixelSize(px); o.append(QFontInfo(f).family()+str(QRawFont.fromFont(f).familyName()))
f=QFont('Georgia'); f.setStyleHint(QFont.StyleHint.Serif); o.append(QFontInfo(f).family())
'\n'.join(o)
