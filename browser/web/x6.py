import shineweb,time
from app import vault
t=time.time(); a=shineweb._scrypt(b'password',salt=b'NaCl',n=1024,r=8,p=16,dklen=64).hex()[:40]; b=time.time(); k=vault.make_key('gizli',b'1'*16); (a,b-t,time.time()-b)
