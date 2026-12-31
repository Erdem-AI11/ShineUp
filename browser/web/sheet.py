import sys
from PIL import Image
n=max(1,int(sys.argv[1]));k=int(sys.argv[2]) if len(sys.argv)>2 else 5;pre=sys.argv[3] if len(sys.argv)>3 else 'p';W=1800//k;H=int(W*.625)
c=Image.new('RGB',(W*k,H*((n+k-1)//k)))
for i in range(n):
    try: c.paste(Image.open(f'/tmp/w/full/{pre}{i+1}.png').convert('RGB').resize((W,H)),(i%k*W,i//k*H))
    except Exception as e: print(e)
c.save('/tmp/w/full/c.png')
