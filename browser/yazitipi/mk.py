import glob,os,json,io
from fontTools.ttLib import TTFont
from fontTools import merge
N='node_modules/@fontsource/'; O='/tmp/w/full/fonts/'
def conv(p,o):
    f=TTFont(p); f.flavor=None; f.save(o)
for fam,faces in {'gelasio':'400-normal 400-italic 700-normal 700-italic','caladea':'400-normal 400-italic 700-normal','carlito':'400-normal 400-italic 700-normal','tinos':'400-normal 400-italic 700-normal','arimo':'400-normal 400-italic 700-normal','cousine':'400-normal 700-normal','barlow':'400-normal 700-normal 400-italic','anton':'400-normal','comic-neue':'400-normal 700-normal','inconsolata':'400-normal 700-normal','noto-sans-symbols-2':'400-normal'}.items():
    for face in faces.split():
        parts=[]
        for sub in ('latin','latin-ext','cyrillic','greek','symbols'):
            p=f'{N}{fam}/files/{fam}-{sub}-{face}.woff2'
            if os.path.exists(p):
                t=f'/tmp/w/fs/{fam}-{sub}-{face}.ttf'; conv(p,t); parts.append(t)
        out=f'{O}{fam}-{face}.ttf'
        try:
            if len(parts)==1: os.replace(parts[0],out)
            else:
                o=merge.Options(); o.drop_tables=['GSUB','GPOS','GDEF','vhea','vmtx','DSIG','MATH','STAT','gasp','fpgm','prep','cvt ','hdmx','VDMX','LTSH']
                merge.Merger(options=o).merge(parts).save(out)
        except Exception as e: print(fam,face,'ERR',repr(e)[:200],parts)
for p in glob.glob('/tmp/w/web/fonts/sela*.woff2'): conv(p,O+os.path.basename(p)[:-5]+'ttf')
twins=[["Segoe UI","Selawik"],["Segoe UI Variable","Selawik"],["Segoe UI Variable Text","Selawik"],["Segoe UI Variable Small","Selawik"],["Segoe UI Variable Display","Selawik"],["Segoe UI Semibold","Selawik Semibold"],["Segoe UI Variable Text Semibold","Selawik Semibold"],["Segoe UI Variable Display Semibold","Selawik Semibold"],["Segoe UI Light","Selawik Light"],["Segoe UI Black","Arimo"],["Segoe UI Symbol","Noto Sans Symbols 2"],["Georgia","Gelasio"],["Cambria","Caladea"],["Cambria Math","Caladea"],["Constantia","Gelasio"],["Sitka Text","Gelasio"],["Palatino Linotype","Gelasio"],["Book Antiqua","Gelasio"],["Garamond","Tinos"],["Calibri","Carlito"],["Candara","Carlito"],["Corbel","Carlito"],["Times New Roman","Tinos"],["Arial","Arimo"],["Helvetica","Arimo"],["Helvetica Neue","Arimo"],["Verdana","Arimo"],["Tahoma","Arimo"],["Trebuchet MS","Carlito"],["Courier New","Cousine"],["Consolas","Inconsolata"],["Cascadia Mono","Inconsolata"],["Bahnschrift","Barlow"],["Franklin Gothic Medium","Barlow"],["Century Gothic","Selawik"],["Impact","Anton"],["Arial Black","Arimo"],["Comic Sans MS","Comic Neue"],["Ink Free","Comic Neue"],["Segoe Script","Comic Neue"]]
json.dump(twins,open(O+'twins.json','w'))
for p in sorted(glob.glob(O+'*.ttf')):
    f=TTFont(p); c=f.getBestCmap(); print(os.path.basename(p),f['name'].getDebugName(1),f['name'].getDebugName(2),len(c),all(ord(x) in c for x in 'ğüşıöçĞÜŞİÖÇ'),os.path.getsize(p)//1024)
