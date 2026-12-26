"""A page of HTML on a slide: its text, the shell it runs in and which pages may start by themselves.

On the slide it is a picture (`poster`) with `web` beside it: {"id", "html", "title"}. The page's own code runs only in
app/widgets/web_view.py: in a frame without rights inside Windows' own web view, so it reaches neither the files of the
computer nor Shine Up. A page that came from somewhere else waits until it is started here once."""
import base64
import hashlib
import json
import re
import uuid
from html import unescape
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from app import core

MOST = 2_000_000                # characters of a page
KEPT = 500                      # pages remembered as started here
_START = re.compile(r"\s*(?:<\?xml[^>]*>\s*)?(?:<!--.*?-->\s*)*<(!doctype\s+html|html|head|body|style|script|div|main|section|svg|link|meta|title)\b",
                    re.I | re.S)


def is_html(text):
    """Is this a page rather than Shine Up's own commands? They never begin with a mark."""
    return bool(_START.match(text[:20000]))


def title_of(html):
    found = re.search(r"<title[^>]*>(.*?)</title>", html[:200000], re.I | re.S)
    return " ".join(unescape(found[1]).split())[:60] if found else ""


def wants_files(html):
    """Does it show files that lie beside it? They cannot be reached from the frame."""
    for value in re.findall(r"<(?:img|script|video|audio|source|link)\b[^>]*?\s(?:src|href)\s*=\s*[\"']?([^\"'\s>]+)", html, re.I):
        if not re.match(r"(?:https?:|data:|blob:|//|#)", value, re.I):
            return True
    return False


# ----- the picture on the slide ----------------------------------------------------------------------------------
def plain_picture(title, wide=1280, tall=720):
    """What stands on the slide before the page was ever seen: its name."""
    from app import design
    image = QImage(wide, tall, QImage.Format.Format_RGB32)
    image.fill(QColor("#17191d"))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = design.face(design.TITLE)
    font.setPixelSize(max(18, round(min(wide, tall) / 14)))
    p.setFont(font)
    p.setPen(QColor("#e9ebee"))
    p.drawText(QRectF(wide * .1, 0, wide * .8, tall), int(Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap), title or "HTML")
    p.end()
    return image


def packed(image):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPEG", 88)
    return bytes(buffer.data())


def new_item(html, picture, size, ident=None):
    """The page over the whole slide."""
    title = title_of(html)
    data = packed(picture if picture is not None and not picture.isNull() else plain_picture(title, size[0] * 4 // 3, size[1] * 4 // 3))
    return {"type": "image", "path": "web-" + hashlib.sha256(data).hexdigest()[:16], "x": 0, "y": 0, "w": size[0], "h": size[1],
            "font": 36, "color": QColor("#FFFFFF"), "opacity": 100, "poster": base64.b64encode(data).decode("ascii"),
            "web": {"id": ident or uuid.uuid4().hex, "html": html, "title": title}}


# ----- started here before? --------------------------------------------------------------------------------------
def _store():
    return Path(core.USER_DATA_DIR) / "web_started.json"


def _mark(html):
    return hashlib.sha256(html.encode("utf-8", "replace")).hexdigest()


def _started():
    try:
        kept = json.loads(_store().read_text(encoding="utf-8"))
        return [one for one in kept if isinstance(one, str)] if isinstance(kept, list) else []
    except (OSError, ValueError):
        return []


def trusted(html):
    return _mark(html) in _started()


def trust(html):
    kept, mark = _started(), _mark(html)
    if mark not in kept:
        try:
            core.write_text_atomic(_store(), json.dumps([*kept, mark][-KEPT:]))
        except OSError:
            pass


# ----- the frame ---------------------------------------------------------------------------------------------------
# Inside the page, before its own code. It speaks to the shell in single words; the shell knows only those.
_INNER = r"""<script>(()=>{
const say=w=>parent.postMessage({su:w},'*'),KEYS={PageDown:'ArrowRight',PageUp:'ArrowLeft'},WAY={ArrowRight:1,' ':1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1};
let shown=false;
for(const n of['localStorage','sessionStorage']){try{window[n]}catch(e){const m=new Map();Object.defineProperty(window,n,{value:{
 getItem:k=>m.has(k+'')?m.get(k+''):null,setItem:(k,v)=>{m.set(k+'',v+'')},removeItem:k=>{m.delete(k+'')},clear:()=>m.clear(),
 key:i=>[...m.keys()][i]??null,get length(){return m.size}}})}}
Object.defineProperty(document,'fullscreenElement',{get:()=>shown?document.documentElement:null});
Object.defineProperty(document,'fullscreenEnabled',{get:()=>true});
Element.prototype.requestFullscreen=function(){say('full');return Promise.resolve()};
document.exitFullscreen=()=>Promise.resolve();
const still=()=>!document.querySelector('canvas')&&!document.getAnimations().some(a=>a.playState==='running'&&a.effect&&a.effect.getComputedTiming().endTime!==Infinity);
let watch=null;
const edge=way=>{if(watch||!still())return;let moved=false;const go=()=>{moved=true},o=new MutationObserver(go);
 o.observe(document,{subtree:true,childList:true,attributes:true,characterData:true});addEventListener('scroll',go,true);
 watch=setTimeout(()=>{watch=null;o.disconnect();removeEventListener('scroll',go,true);if(!moved)say(way>0?'after':'before')},260)};
const press=key=>{const on=document.activeElement||document.body||document.documentElement;if(WAY[key])edge(WAY[key]);
 const n={ArrowRight:39,ArrowLeft:37,ArrowUp:38,ArrowDown:40,Enter:13,Home:36,End:35}[key]||key.toUpperCase().charCodeAt(0),code=key.length>1?key:/[a-z]/i.test(key)?'Key'+key.toUpperCase():key===' '?'Space':/\d/.test(key)?'Digit'+key:'';
 for(const t of['keydown','keyup'])on.dispatchEvent(new KeyboardEvent(t,{key,code,keyCode:n,which:n,bubbles:true,cancelable:true}))};
addEventListener('keydown',e=>{if(!e.isTrusted)return;const typing=e.target.closest&&e.target.closest('input,textarea,select,[contenteditable]');
 const stop=()=>{e.preventDefault();e.stopImmediatePropagation()};
 if(e.key==='Escape'){stop();say('leave')}
 else if(KEYS[e.key]){stop();press(KEYS[e.key])}
 else if(/^F(3|5|7|12)$/.test(e.key)||(e.ctrlKey||e.metaKey)&&/^[rpsfgjoun+\-0]$/i.test(e.key))stop();
 else if(!typing&&!e.repeat&&WAY[e.key])edge(WAY[e.key])},true);
addEventListener('message',e=>{if(e.source!==parent||!e.data)return;if(e.data.suKey)press(e.data.suKey);if('suShown'in e.data)shown=!!e.data.suShown});
addEventListener('contextmenu',e=>{e.preventDefault();say('menu')},true);
let last=0;addEventListener('pointermove',()=>{const n=Date.now();if(n-last>300){last=n;say('move')}},true);addEventListener('pointerdown',()=>say('move'),true);
addEventListener('error',e=>{const t=e.target;if(t&&t!==window&&/^https?:/i.test(t.src||t.href||''))say('missing')},true);
addEventListener('load',()=>say('ready'));
document.currentScript.remove()})()</script>"""

_RULES = "default-src https: data: blob: 'unsafe-inline' 'unsafe-eval'; upgrade-insecure-requests"
SHELL = """<!DOCTYPE html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="%s"><style>
html,body{margin:0;height:100%%;overflow:hidden;background:#000}
iframe{border:0;position:absolute;left:0;top:0;transform-origin:0 0;background:#fff}
#bar{position:absolute;left:14px;bottom:14px;display:none;gap:2px;padding:3px;border-radius:3px;background:rgba(16,17,22,.82);opacity:0;transition:opacity .3s}
#bar.on{opacity:1}#bar button{width:44px;height:40px;border:0;border-radius:3px;background:none;cursor:pointer;padding:0}
#bar button:hover{background:rgba(255,255,255,.14)}#bar svg{display:block;margin:auto;stroke:#fff;fill:none;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
</style></head><body><div id="bar"><button data-w="before"><svg width="20" height="20"><path d="M12.5 4.5 7 10l5.5 5.5"/></svg></button>
<button data-w="after"><svg width="20" height="20"><path d="M7.5 4.5 13 10l-5.5 5.5"/></svg></button>
<button data-w="leave"><svg width="20" height="20"><path d="m5 5 10 10M15 5 5 15"/></svg></button></div><script>
const WORDS=['ready','leave','full','after','before','menu','move','missing'],bar=document.getElementById('bar');
let frame=null,parts=[],fixed=0,show=false,words=[],timer=0;
const tell=w=>{if(words.length<40)words.push(w)},take=()=>words.splice(0).join(' ');
const fit=()=>{if(!frame)return;const k=fixed?innerWidth/fixed:1;frame.style.width=innerWidth/k+'px';frame.style.height=innerHeight/k+'px';frame.style.transform=k===1?'none':'scale('+k+')'};
const wake=()=>{if(!show)return;bar.classList.add('on');clearTimeout(timer);timer=setTimeout(()=>bar.classList.remove('on'),2600)};
const part=t=>{parts.push(t)};
const start=(wide,shown,more)=>{fixed=wide;show=shown;if(frame)frame.remove();frame=document.createElement('iframe');
 frame.setAttribute('sandbox','allow-scripts allow-pointer-lock');frame.setAttribute('allow','autoplay');frame.srcdoc=parts.join('');parts=[];
 document.body.insertBefore(frame,bar);fit();bar.style.display=show?'flex':'none';
 for(const b of bar.children)if(b.dataset.w!=='leave')b.style.display=more?'':'none';
 frame.addEventListener('load',()=>{frame.contentWindow.postMessage({suShown:show},'*')})};
const key=k=>{if(frame)frame.contentWindow.postMessage({suKey:k},'*')};
const hold=()=>{if(frame)frame.focus()};
addEventListener('message',e=>{if(!frame||e.source!==frame.contentWindow||!e.data)return;const w=e.data.su;if(!WORDS.includes(w))return;w==='move'?wake():tell(w)});
bar.addEventListener('click',e=>{const b=e.target.closest('button');if(b){tell(b.dataset.w==='leave'?'leave':'go-'+b.dataset.w);hold()}});
addEventListener('resize',fit);addEventListener('contextmenu',e=>e.preventDefault());
addEventListener('keydown',e=>{if(e.key==='Escape')tell('leave');else if(/^F\\d/.test(e.key)||e.ctrlKey)e.preventDefault()});</script></body></html>""" % _RULES


def framed(html):
    """The page with Shine Up's few lines before its own code, and still beginning as it did."""
    for mark in (r"<head(?:\s[^>]*)?>", r"<html(?:\s[^>]*)?>", r"<!doctype[^>]*>"):
        found = re.search(mark, html, re.I)
        if found:
            return html[:found.end()] + _INNER + html[found.end():]
    return "<!DOCTYPE html>" + _INNER + html


def available():
    """Is Windows' web view (WebView2, part of Windows 11) on this computer?"""
    import sys
    if sys.platform != "win32":
        return False
    import winreg
    key = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root, path in ((winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\WOW6432Node\\" + key), (winreg.HKEY_CURRENT_USER, "Software\\" + key),
                       (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\" + key)):
        try:
            with winreg.OpenKey(root, path) as found:
                if winreg.QueryValueEx(found, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False
