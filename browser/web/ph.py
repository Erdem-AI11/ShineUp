from PySide6.QtGui import QImage,QPainter
o=QImage(1200,800,QImage.Format_RGB32);o.fill(0x888888);p=QPainter(o)
for i in range(3): p.drawImage(i*400,0,QImage(f'/tmp/w/full/k{i+1}.png'))
p.end();o.save('/tmp/w/full/k.png')
