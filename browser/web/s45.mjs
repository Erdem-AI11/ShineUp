export default async ({ p, py, shot, put, wait }) => {
  await put('/tmp/w/full/test/gs.shineup', '/tmp/gs.shineup'); await py(`w.open_shineup('/tmp/gs.shineup')`, 60000); await wait(800)
  console.log(await py(`
from app import vault
import time,cProfile,pstats,io,os
f=w.active_project_path; t=[time.time()]
r=[sum(os.path.getsize(os.path.join(d,x)) for d,_,fs in os.walk(f) for x in fs)]
vault.protect(f,'pass'); t.append(time.time())
pr=cProfile.Profile(); pr.enable(); vault.lock(f); pr.disable(); t.append(time.time())
r.append(vault.unlock(f,'pass')); t.append(time.time())
r=r,[round(b-a,2) for a,b in zip(t,t[1:])]
s=io.StringIO(); pstats.Stats(pr,stream=s).sort_stats('tottime').print_stats(9); r=str(r)+s.getvalue()[-1500:]`, 100000))
}
