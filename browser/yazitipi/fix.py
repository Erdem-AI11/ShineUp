# one plain name per weight; heavier and lighter ones also under a family name of their own
import glob,os,json
from fontTools.ttLib import TTFont
O='/tmp/w/full/fonts/'
def name(f,fam,sty):
    n=f['name']; n.names=[r for r in n.names if r.nameID not in (1,2,3,4,6,16,17,21,22,25)]
    for i,v in ((1,fam),(2,sty),(3,f'{fam} {sty}'),(4,f'{fam} {sty}'),(6,(fam+'-'+sty).replace(' ',''))): n.setName(v,i,3,1,0x409)
def dress(f,w,ital):
    o=f['OS/2']; o.usWeightClass=w; bold=w>=700
    o.fsSelection=(o.fsSelection&~0x61)|(0x20 if bold else 0)|(1 if ital else 0)|(0 if bold or ital else 0x40)
    f['head'].macStyle=(1 if bold else 0)|(2 if ital else 0)
for p in sorted(glob.glob(O+'*-*-*.ttf')):
    b=os.path.basename(p)[:-4]; fam,w,s=b.rsplit('-',2); fam=' '.join(x.title() for x in fam.split('-')); w=int(w); it=s=='italic'
    f=TTFont(p); 
    for t in ('fvar','gvar','avar','STAT','HVAR','MVAR'): 
        if t in f: del f[t]
    dress(f,w,it); name(f,fam,{(400,0):'Regular',(400,1):'Italic',(700,0):'Bold',(700,1):'Bold Italic'}[w,it]); f.save(p)
for src,fam in (('selawksb','Selawik Semibold'),('selawkl','Selawik Light')):
    f=TTFont(O+src+'.ttf'); dress(f,400,0); name(f,fam,'Regular'); f.save(O+src+'-own.ttf')
t=json.load(open(O+'twins.json')); d=dict(t)
d.update({"Segoe UI Variable Small Semibold":"Selawik Semibold","Segoe UI Variable Display Light":"Selawik Light","Segoe UI Black":"Selawik","Lucida Console":"Cousine","Gill Sans MT":"Carlito","Rockwell":"Tinos","Segoe Print":"Comic Neue","Segoe UI Emoji":"Noto Sans Symbols 2","MS Shell Dlg 2":"Selawik","Century":"Tinos","Lucida Sans Unicode":"Arimo","Aptos":"Carlito","Aptos Display":"Carlito","Calibri Light":"Carlito","Roboto":"Arimo","Open Sans":"Selawik","Sitka Display":"Gelasio","Sitka Heading":"Gelasio"})
json.dump([[a,b] for a,b in d.items()],open(O+'twins.json','w'))
