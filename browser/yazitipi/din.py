import re,subprocess,sys
from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem
K=float(sys.argv[1]); O='/tmp/w/full/fonts/'
for n in ('400-normal','400-italic','700-normal'):
    p=O+f'barlow-{n}.ttf'; f=TTFont(p); u=f['head'].unitsPerEm
    if f['hhea'].ascent==round(u*.8) and 'shine' in f['name'].getDebugName(5): print('done already'); continue
    scale_upem(f,round(u*K)); f['head'].unitsPerEm=u          # every shape K times as large in the same em
    h,o=f['hhea'],f['OS/2']; h.ascent=o.sTypoAscender=o.usWinAscent=round(u*.8*1); h.descent=o.sTypoDescender=-round(u*.2); o.usWinDescent=round(u*.2); h.lineGap=o.sTypoLineGap=0
    f['name'].setName('shine 1',5,3,1,0x409); f.save(p)

# line heights and widths of the faces they stand in for
def lines(p,a,d,gap=0,wide=None):
    f=TTFont(O+p); u=f['head'].unitsPerEm; h,o=f['hhea'],f['OS/2']
    if wide and abs(f['hmtx']['a'][0]/u-wide)>.004:
        k=wide*u/f['hmtx']['a'][0]; scale_upem(f,round(u*k)); f['head'].unitsPerEm=u
    h.ascent=o.sTypoAscender=o.usWinAscent=round(u*a); h.descent=o.sTypoDescender=-round(u*d); o.usWinDescent=round(u*d); h.lineGap=o.sTypoLineGap=round(u*gap); f.save(O+p)
for p in ('selawk','selawkb','selawkl','selawksb','selawksb-own','selawkl-own'): lines(p+'.ttf',1.079,.251)
for w in ('400','700'): lines(f'inconsolata-{w}-normal.ttf',.9,.27,0,.55)
for n in ('400-normal','400-italic','700-normal','700-italic'):
    lines(f'gelasio-{n}.ttf',.917,.219)
    if n!='700-italic': lines(f'caladea-{n}.ttf',.95,.222); lines(f'carlito-{n}.ttf',.75,.25,.2207)
lines('anton-400-normal.ttf',1.009,.21)
for w in ('400','700'): lines(f'comic-neue-{w}-normal.ttf',1.102,.291)
import glob,os
for p in sorted(glob.glob(O+'*.ttf')):
    f=TTFont(p); u=f['head'].unitsPerEm; h=f['hhea']; print(os.path.basename(p),round(h.ascent/u,3),round(h.descent/u,3),round(h.lineGap/u,3),round(f['hmtx']['a'][0]/u,3) if 'a' in f['hmtx'].metrics else '')
