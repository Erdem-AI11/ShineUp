# fonts whose name is reserved may not keep it once changed (SIL OFL): their own names here
import glob, json
from fontTools.ttLib import TTFont
O='/tmp/w/full/fonts/'; NEW=(('Selawik','Shine Up Sans'),('Carlito','Shine Up Text'))
def new(s):
    for a,b in NEW: s=s.replace(a,b)
    return s
for p in glob.glob(O+'selaw*.ttf')+glob.glob(O+'carlito*.ttf'):
    f=TTFont(p,recalcTimestamp=False)
    for r in f['name'].names:
        if r.nameID in (1,2,3,4,16,17,21,22): r.string=new(r.toUnicode())
        if r.nameID==6: r.string=new(r.toUnicode()).replace(' ','')
    f.save(p)
t=[[a,new(b)] for a,b in json.load(open(O+'twins.json')) if a not in ('Carlito','Selawik')]
json.dump(t+[['Carlito','Shine Up Text'],['Selawik','Shine Up Sans']],open(O+'twins.json','w'))
