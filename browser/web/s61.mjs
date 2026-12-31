// photo search against a stand-in on another origin
export default async ({ p, py, shot, wait }) => {
  await py("import app.photo_search as s; s.API='http://127.0.0.1:8131/photos'; s.PhotoSource.__init__.__defaults__=(None,s.API); s.trusted=lambda a: str(a).startswith('http://127.0.0.1:8132/'); w.start_blank_slide()"); await wait(1000)
  console.log(await py("from app.window import editor_photos as e; r=[n for n in dir(e.__dict__.get([k for k in vars(e) if k.endswith('Mixin')][0])) if 'photo' in n]"))
  await py("w.open_photo_drawer() if hasattr(w,'open_photo_drawer') else None"); await wait(2500); await shot('q1'); await p.mouse.click(1267, 227); await wait(3000); await shot('q2'); console.log(await py("r=[type(i).__name__+' '+str(i.sceneBoundingRect().getRect()) for i in w.canvas.scene().items() if 'Image' in type(i).__name__ or 'Photo' in type(i).__name__] if hasattr(w,'canvas') and hasattr(w.canvas,'scene') else 'no'"))
  const l = await p.evaluate(() => fetch('http://127.0.0.1:8131/log').then(r => r.json())); console.log([...new Set(l.map(x => JSON.stringify(x)))].join('\n').slice(0, 900))
}
