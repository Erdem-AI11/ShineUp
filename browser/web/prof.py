import shineweb, time, js, sys, traceback
print('T python at', js.performance.now()//1)
t0=time.time()
_f=shineweb._install_packages
def g():
    _f()
    F=sys.meta_path[-1]; o=F.find_spec
    def fs(n,p=None,t=None):
        if n in('numpy','lxml','PIL'): print('WANTS',n,''.join(traceback.format_stack(limit=6))[-900:])
        return o(n,p,t)
    F.find_spec=staticmethod(fs)
shineweb._install_packages=g
last=[time.time()]
sys.path.insert(0,"/app")
def step(*a):
    print('T step',round(time.time()-last[0],2),a); last[0]=time.time()
_w=js.shine.step
import cProfile,pstats,io
pr=cProfile.Profile()
from PySide6.QtWidgets import QApplication
_e=QApplication.exec
def ex(*a):
    pr.disable(); s=io.StringIO(); pstats.Stats(pr,stream=s).sort_stats('tottime').print_stats(22); print(s.getvalue()[:3600]); s=io.StringIO(); pstats.Stats(pr,stream=s).sort_stats('cumtime').print_stats(45); print(s.getvalue()[:6500]); return _e()
QApplication.exec=ex
pr.enable()
shineweb.main()
