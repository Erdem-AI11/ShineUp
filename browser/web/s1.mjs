export default async ({ p, py, shot, put, wait }) => {
  console.log(await py(`
import time;t=time.time();o=[]
for n in ('numpy','lxml.etree','PIL.Image','pptx','xlsxwriter','ssl','hashlib','sqlite3','ctypes'):
    try: __import__(n); o.append((n,round(time.time()-t,2)))
    except Exception as e: o.append((n,repr(e)[:200]))
r=o`, 40000))
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup')
  console.log(await py(`import time;t=time.time();w.open_shineup('/tmp/gs.shineup');r=time.time()-t`, 60000)); await wait(6000); await shot('s1')
  console.log(await py(`r=(w.pages.currentIndex(), len(getattr(w,'slides',[])))`))
  console.log(await py(`w.start_show()`)); await wait(5000); await shot('s2')
  await p.keyboard.press('ArrowRight'); await wait(2500); await p.keyboard.press('ArrowRight'); await wait(3000); await shot('s3')
}
