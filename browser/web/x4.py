from PySide6.QtCore import SignalInstance, QTimer
o=SignalInstance.emit
try:
    SignalInstance.emit=lambda s,*a:o(s,*a); r='ok'
    t=QTimer(); L=[]; t.timeout.connect(lambda:L.append(1)); 
    from PySide6.QtCore import QObject,Signal
    class A(QObject): s=Signal(int)
    a=A(); a.s.connect(L.append); a.s.emit(5); r=str(L)
except Exception as e: r=repr(e)
r
