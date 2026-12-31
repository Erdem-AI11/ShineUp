from PySide6.QtWidgets import *
from PySide6.QtGui import *
import glob
a=QApplication([])
for p in sorted(glob.glob('/fonts/*.ttf')): QFontDatabase.addApplicationFont(p)
QFontDatabase.addApplicationEmojiFontFamily("Twemoji Mozilla"); print([f for f in QFontDatabase.families() if "moji" in f])
w=QWidget(); l=QVBoxLayout(w)
for f in ['Gelasio','Caladea','Selawik','Arimo','Tinos']:
    for k in (400,700):
        x=QLabel(f+' Henüz sunum yok ğışÇ'); x.setStyleSheet(f'font-family:{f};font-size:28px;font-weight:{k}'); l.addWidget(x)
        fo=QFont(f); fo.setPixelSize(28); fo.setWeight(QFont.Weight(k)); r=QRawFont.fromFont(fo); print(f,k,r.isValid(),r.familyName(),r.ascent(),r.glyphIndexesForString('Hı'))
x=QLabel('😀 ⭐ ✓ → emoji 👍🏽 🇹🇷'); x.setStyleSheet('font-size:28px'); l.addWidget(x)
w.showMaximized(); a.exec()
