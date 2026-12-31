import shineweb, collections
from PySide6.QtCore import *
H=collections.Counter()
_w=shineweb._whole_screen
def ws(app):
    class C(QObject):
        def eventFilter(s,o,e): H[e.type().name]+=1; return False
    c=C(app); app.installEventFilter(c); return c
shineweb._whole_screen=ws
shineweb.H=H
import js
from PySide6.QtWidgets import QApplication
_e=QApplication.exec
def ex(*a): print(H.most_common(40)); return _e()
QApplication.exec=ex
shineweb.main()
