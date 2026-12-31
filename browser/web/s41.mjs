export default async ({ p, py, shot, put, wait, b, c }) => {
  await p.mouse.click(230, 465); await wait(1000); await p.mouse.click(368, 205); await wait(1500)
  console.log(await py(`
import sys,time,traceback,js
t0=time.time(); n=[0]
def prof(f,e,a):
    n[0]+=1
    js.console.log(f'{n[0]} {e} {f.f_code.co_filename[-22:]}:{f.f_lineno} {f.f_code.co_name} '+(getattr(a,'__name__','') if e[0]=='c' and e!='call' else ''))
sys.setprofile(prof)
try: w.open_all_text(find=True)
finally: sys.setprofile(None)`)); await wait(1500); await shot('q1')
}
