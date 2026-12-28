"""Several people on one presentation, over the network their computers share. No server, nothing stored.

The one who shares runs a small server on their computer; the code they give holds this computer's address
and a secret. Every side keeps the presentation as a `Shared`: slides and objects by id, field by field. What
someone changes is found by comparing the open presentation with it, and only those fields travel.

All end up with the same slides because the sharing side puts every change in one order: it applies its own
as it makes them and the guests' as they arrive, and passes each guest's on to the others. A guest holds back an arriving field while a change of its
own to that same field is still on the way, since that one comes later in the order. Now and then the sharing
side sends a fingerprint of the whole; where it differs the guest is given the presentation afresh.

Pictures' and videos' files travel apart, a piece at a time between the changes, named by their content.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import uuid
from collections import deque
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QColor
from shiboken6 import isValid

from app.comments import as_fields, gather

VERSION = 3                                # 2: comments travel too; 3: more than two people
MOST = 10                                  # people on one presentation, the one who shares included
PORTS = range(8810, 8826)                  # sixteen: the code names one in four bits
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"      # no I, L, O or U: they are misread
WRONG_TRIES = 12                           # then the code stops working and a new one is made
BEAT_MS, SILENT = 3000, 15.0               # a sign of life, and how long without one is too long
RETRY_FOR = 90.0                           # seconds a guest keeps trying to come back
PIECE = 128 * 1024
BIG = 16 * 1024                            # a longer text (a picture inside an object) travels by its content
MAX_FILE = 200 * 2 ** 20
MAX_MESSAGE = 64 * 2 ** 20
PAGE_FIELDS = ("morph_only", "morph_ms", "master_id", "follows", "speaker_notes", "transition", "theme", "layout", "size", "no_master", "master_layout",
               "advance_after", "background_style", "background_image", "background", "skipped")
DECK_FIELDS = ("deck_master", "deck_show")
FILE_FIELDS = ("path", "file", "source")
SUFFIXES = {".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".gif", ".svg", ".mp4", ".m4v", ".mov", ".webm", ".mkv",
            ".avi", ".wmv", ".glb", ".gltf", ".obj", ".stl"}


# ----- the code -------------------------------------------------------------------------------------------
# Two bits say how the address is written (192.168.x.x takes only its last half), then the address, four bits
# for the port and the rest for the secret. Any address works, a Hamachi one (25.x.x.x) too.
KINDS = ((16, 9), (24, 10), (20, 10), (32, 12))            # bits of address, letters of the code


def make_code(address, port):
    whole = 0
    for part in address.split("."):
        whole = whole << 8 | int(part)
    if whole >> 16 == 192 << 8 | 168:
        kind = 0
    elif whole >> 24 == 10:
        kind = 1
    elif whole >> 20 == 172 << 4 | 1:
        kind = 2
    else:
        kind = 3
    bits, letters = KINDS[kind]
    free = letters * 5 - 2 - bits - 4
    secret = secrets.randbits(free)
    number = kind
    number = number << bits | whole & (1 << bits) - 1
    number = number << 4 | port - PORTS.start
    number = number << free | secret
    text = "".join(ALPHABET[number >> 5 * i & 31] for i in reversed(range(letters)))
    return "-".join(text[i:i + 3] for i in range(0, letters, 3)) if letters % 3 == 0 else text[:5] + "-" + text[5:]


def plain(code):
    text = re.sub(r"[^0-9A-Z]", "", str(code).upper())
    return text.replace("O", "0").replace("I", "1").replace("L", "1")


def read_code(code):
    """(address, port) of a typed code, or None when it is none of ours."""
    text = plain(code)
    if not text or any(letter not in ALPHABET for letter in text):
        return None
    number = 0
    for letter in text:
        number = number << 5 | ALPHABET.index(letter)
    kind = number >> len(text) * 5 - 2
    bits, letters = KINDS[kind]
    if len(text) != letters:
        return None
    free = letters * 5 - 2 - bits - 4
    part = number >> free + 4 & (1 << bits) - 1
    whole = part | (0xC0A80000, 0x0A000000, 0xAC100000, 0)[kind]
    return ".".join(str(whole >> shift & 255) for shift in (24, 16, 8, 0)), PORTS.start + (number >> free & 15)


# ----- the presentation both hold ---------------------------------------------------------------------------
def fields_of(item):
    return {key: value for key, value in item.items() if key != "uid" and not key.startswith("_")}


def props_of(page):
    """The slide's own settings; one that is off counts as one that is not there."""
    return {**{key: page[key] for key in PAGE_FIELDS if key in page and page[key] not in (None, "", False)}, **as_fields(page)}


def keep(value):
    """A value of our own, so a later change to the slide's shows as one."""
    if isinstance(value, QColor):
        return QColor(value)
    return deepcopy(value) if isinstance(value, (dict, list, set, tuple)) else value


def difference(old, new):
    """What to set and what to take away to turn one set of fields into the other."""
    changed = {key: keep(value) for key, value in new.items() if key not in old or old[key] != value}
    return changed, [key for key in old if key not in new]


def in_order(order, present):
    """`present` in the agreed order; those it does not name yet go last, alike on both sides."""
    known = [one for one in order if one in present]
    return known + sorted(set(present) - set(known))


def name_pages(pages):
    """Every slide gets an id; of copies the first keeps the one it came with."""
    seen = set()
    for page in pages:
        if not page.get("uid") or page["uid"] in seen:
            page["uid"] = uuid.uuid4().hex[:16]
        seen.add(page["uid"])


def name_items(items):
    """The same for the objects of one slide; the master's are not the slide's own."""
    used = set()
    for item in items:
        if item.get("from_master"):
            continue
        if not item.get("uid") or item["uid"] in used:
            item["uid"] = uuid.uuid4().hex[:16]
        used.add(item["uid"])


def name_history(items, stacks):
    """The objects in the undo steps made before sharing get the ids of the ones they are now, so what the
    other person changes can be kept out of an undo."""
    for stack in stacks:
        later = [item for item in items if item.get("uid")]
        for step in reversed(stack):
            free = {item["uid"]: item for item in later}
            unnamed = [item for item in step["items"] if not item.get("uid") and not item.get("from_master")]
            for same in (lambda a, b: fields_of(a) == fields_of(b),
                         lambda a, b: a.get("type", "text") == b.get("type", "text")
                         and (a.get("text"), a.get("path")) == (b.get("text"), b.get("path")),
                         lambda a, b: a.get("type", "text") == b.get("type", "text")):
                for item in unnamed:
                    if not item.get("uid"):
                        match = next((uid for uid, other in free.items() if same(item, other)), None)
                        if match:
                            item["uid"] = match
                            del free[match]
            for item in unnamed:
                item.setdefault("uid", uuid.uuid4().hex[:16])
            later = [item for item in step["items"] if item.get("uid")]


class Shared:
    """The presentation as both sides last agreed on it."""

    def __init__(self):
        self.order, self.pages, self.deck = [], {}, {}
        self.marks = {}                 # fingerprints of slides and objects that have not changed since

    @classmethod
    def of(cls, pages):
        """The presentation as it is in the editor. Needs ids."""
        made = cls()
        for page in pages:
            for key in DECK_FIELDS:
                if page.get(key) and key not in made.deck:
                    made.deck[key] = page[key]
            own = [item for item in page["items"] if not item.get("from_master")]
            made.order.append(page["uid"])
            made.pages[page["uid"]] = {"props": props_of(page), "items": {item["uid"]: fields_of(item) for item in own},
                                       "order": [item["uid"] for item in own]}
        return made

    def sequence(self):
        return in_order(self.order, self.pages)

    def changes_to(self, other):
        """The changes that turn this into `other`."""
        ops = []
        for key in DECK_FIELDS:
            if self.deck.get(key) != other.deck.get(key):
                ops.append(["deck", key, keep(other.deck.get(key))])
        for pid in self.pages:
            if pid not in other.pages:
                ops.append(["page-", pid])
        for pid in other.sequence():
            new, old = other.pages[pid], self.pages.get(pid)
            if old is None:
                ops.append(["page+", pid, keep(new)])
                continue
            ops += self.changes_on(pid, new)
        order = other.sequence()
        if order != in_order(self.order, other.pages):
            ops.append(["pages", order])
        return ops

    def changes_on(self, pid, new):
        """The changes that turn one slide into `new`."""
        ops, old = [], self.pages[pid]
        changed, gone = difference(old["props"], new["props"])
        if changed or gone:
            ops.append(["page", pid, changed, gone])
        for uid in old["items"]:
            if uid not in new["items"]:
                ops.append(["item-", pid, uid])
        for uid, fields in new["items"].items():
            if uid not in old["items"]:
                ops.append(["item+", pid, uid, keep(fields)])
                continue
            changed, gone = difference(old["items"][uid], fields)
            if changed or gone:
                ops.append(["item", pid, uid, changed, gone])
        order = in_order(new["order"], new["items"])
        if order != in_order(old["order"], new["items"]):
            ops.append(["order", pid, order])
        return ops

    def apply(self, op):
        """Takes over one change. False when it is about something that is no longer there."""
        kind = op[0]
        if kind == "deck":
            if op[1] not in DECK_FIELDS:
                return False
            if op[2] is None:
                self.deck.pop(op[1], None)
            else:
                self.deck[op[1]] = keep(op[2])
            return True
        if kind == "pages":
            self.order = list(op[1])
            return True
        if kind == "page+":
            self.pages[op[1]] = keep(op[2])
            self.marks = {place: mark for place, mark in self.marks.items() if place[0] != op[1]}
            return True
        page = self.pages.get(op[1])
        if page is None:
            return False
        self.marks.pop((op[1], op[2] if kind.startswith("item") else None), None)
        if kind == "page-":
            if len(self.pages) == 1:
                return False                       # a presentation has a slide; the fingerprint settles this one
            del self.pages[op[1]]
        elif kind == "page":
            page["props"].update(keep(op[2]))
            for key in op[3]:
                page["props"].pop(key, None)
        elif kind == "order":
            page["order"] = list(op[2])
        elif kind == "item+":
            page["items"][op[2]] = keep(op[3])
        elif op[2] not in page["items"]:
            return False
        elif kind == "item-":
            del page["items"][op[2]]
        elif kind == "item":
            page["items"][op[2]].update(keep(op[3]))
            for key in op[4]:
                page["items"][op[2]].pop(key, None)
        else:
            return False
        return True


def touched(op):
    """What a change is about, as finely as two of them can get in each other's way."""
    kind = op[0]
    if kind == "deck":
        return {("deck", op[1])}
    if kind == "pages":
        return {("pages",)}
    if kind == "order":
        return {("order", op[1])}
    if kind == "page":
        return {("page", op[1], key) for key in [*op[2], *op[3]]}
    if kind == "item":
        return {("item", op[1], op[2], key) for key in [*op[3], *op[4]]}
    return set()


def without(op, held):
    """The change less the fields in `held`; None when nothing is left of it."""
    if not held:
        return op
    kind = op[0]
    if kind in ("deck", "pages", "order"):
        return None if touched(op) & held else op
    if kind in ("page", "item"):
        at = tuple(op[1:2] if kind == "page" else op[1:3])
        place = len(at) + 1
        changed = {key: value for key, value in op[place].items() if (kind, *at, key) not in held}
        gone = [key for key in op[place + 1] if (kind, *at, key) not in held]
        return [kind, *at, changed, gone] if changed or gone else None
    return op


# ----- the same change on the slides of the editor -------------------------------------------------------------
def apply_to_pages(pages, ops, shared, stacks):
    """Puts changes that arrived on the editor's slides. `stacks(page)`: that slide's undo and redo steps, which
    take them too, so an undo here never takes back the other person's work.

    Returns the ids of the slides that look different now, and whether slides came, went or moved."""
    by_id = {page["uid"]: page for page in pages}
    looks, moved, sort = set(), False, set()
    for op in ops:
        kind = op[0]
        if kind == "deck":
            for page in pages:
                page.pop(op[1], None)
            if op[2] is not None:
                pages[0][op[1]] = keep(op[2])
            if op[1] == "deck_master":
                from app.slide_master import apply_master
                looks.update(pages[number]["uid"] for number in apply_master(pages))
        elif kind == "pages":
            moved = True
        elif kind == "page+":
            old = by_id.get(op[1])
            page = {"uid": op[1], **keep(op[2]["props"]),
                    "items": [{**keep(op[2]["items"][uid]), "uid": uid}
                              for uid in in_order(op[2]["order"], op[2]["items"])]}
            page.setdefault("background", QColor("#ffffff"))
            gather(page)
            if old is not None:
                old.pop("comments", None)
                old.update(page)
            else:
                pages.append(page)
                by_id[op[1]] = page
            moved = True
        elif op[1] not in by_id:
            continue
        elif kind == "page-":
            page = by_id[op[1]]
            if len(pages) > 1:
                carried = {key: page[key] for key in DECK_FIELDS if page.get(key)}
                pages[:] = [one for one in pages if one is not page]
                del by_id[op[1]]
                pages[0].update(carried)
                moved = True
        else:
            page = by_id[op[1]]
            history = [step for stack in stacks(page) for step in stack]
            if kind == "page":
                looks.add(op[1])
                page.update(keep(op[2]))
                for key in op[3]:
                    page.pop(key, None)
                gather(page, op[3])
                for step in history:
                    step.update({key: keep(value) for key, value in op[2].items() if key in
                                 ("background", "background_image", "background_style")})
                    if "background_style" in op[3]:
                        step["background_style"] = None
                if "size" in [*op[2], *op[3]]:
                    moved = True
                continue
            looks.add(op[1])
            sort.add(op[1])
            if kind == "order":
                continue
            here = next((item for item in page["items"] if item.get("uid") == op[2]), None)
            if kind == "item+":
                if here is not None:
                    page["items"] = [item for item in page["items"] if item is not here]
                page["items"].append({**keep(op[3]), "uid": op[2]})
                for step in history:
                    if all(item.get("uid") != op[2] for item in step["items"]):
                        step["items"].append({**keep(op[3]), "uid": op[2]})
            elif kind == "item-":
                page["items"] = [item for item in page["items"] if item is not here]
                for step in history:
                    chosen = step.get("selected", -1)
                    kept = [item for item in step["items"] if item.get("uid") != op[2]]
                    if len(kept) != len(step["items"]):
                        step.update(items=kept, selected=-1 if chosen >= 0 else chosen)
            elif kind == "item":
                for item in [here, *(item for step in history for item in step["items"] if item.get("uid") == op[2])]:
                    if item is not None:
                        item.update(keep(op[3]))
                        for key in op[4]:
                            item.pop(key, None)
    for pid in sort & by_id.keys():
        page = by_id[pid]
        own = {item["uid"]: item for item in page["items"] if item.get("uid") and not item.get("from_master")}
        rest = [item for item in page["items"] if not item.get("from_master") and not item.get("uid")]
        agreed = shared.pages.get(pid, {}).get("order", [])
        copies = [item for item in page["items"] if item.get("from_master")]
        logo = [item for item in copies if item.get("brand_logo") or item.get("brand_plate")]        # over the rest
        page["items"] = [item for item in copies if not any(item is one for one in logo)] \
            + [own[uid] for uid in in_order(agreed, own)] + rest + logo
    if moved:
        first = {key: page.pop(key) for page in pages for key in DECK_FIELDS if page.get(key)}
        pages[:] = [by_id[pid] for pid in in_order(shared.order, by_id)]
        pages[0].update(first)
    return looks & by_id.keys(), moved


# ----- files and long texts, by their content ---------------------------------------------------------------
class Content:
    """Turns values into what can travel and back. A file becomes the name of its content; so does a long text
    (a picture kept inside an object). `wanted` collects what the other side may not have yet."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.texts = {}                 # by name
        self.names = {}                 # of texts, by the text
        self.files = {}                 # by path: (when changed, size, name)
        self.found = {}                 # files of this computer by name: their path
        self.missing = set()            # names of files that were promised and are not here yet

    def name_of_text(self, text):
        if text not in self.names:
            self.names[text] = hashlib.sha256(text.encode("utf-8")).hexdigest()
            self.texts[self.names[text]] = text
        return self.names[text]

    def name_of_file(self, path):
        """The content's name with the file's ending; "" for one that is not here or too large to send."""
        path = Path(path)
        if path.parent == self.folder and re.fullmatch(r"[0-9a-f]{64}\.\w+", path.name):
            return path.name            # one that came from the other side, here already or still on its way
        try:
            facts = path.stat()
            if path.suffix.lower() not in SUFFIXES or not path.is_file() or facts.st_size > MAX_FILE:
                return ""
            stamp = facts.st_mtime_ns, facts.st_size
            if self.files.get(path, (None,))[0] != stamp:
                digest = hashlib.sha256()
                with path.open("rb") as stream:
                    while piece := stream.read(1024 * 1024):
                        digest.update(piece)
                self.files[path] = stamp, digest.hexdigest() + path.suffix.lower()
        except OSError:
            return ""
        name = self.files[path][1]
        self.found[name] = path
        return name

    def pack(self, value, key="", wanted=None):
        if isinstance(value, QColor):
            return {"$c": value.name(QColor.NameFormat.HexArgb)}
        if isinstance(value, str):
            if key in FILE_FIELDS and ("/" in value or "\\" in value or ":" in value):
                name = self.name_of_file(value)
                if name and wanted is not None:
                    wanted.append(("file", name))
                return {"$f": name} if name else ""
            if len(value) > BIG:
                name = self.name_of_text(value)
                if wanted is not None:
                    wanted.append(("text", name))
                return {"$t": name}
            return value
        if isinstance(value, dict):
            return {str(k): self.pack(v, k, wanted) for k, v in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [self.pack(v, "", wanted) for v in value]
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return str(value)

    def unpack(self, value, key=""):
        if isinstance(value, dict):
            if len(value) == 1:
                mark, held = next(iter(value.items()))
                if mark == "$c":
                    return QColor(str(held))
                if mark == "$t":
                    return self.texts.get(str(held), "")
                if mark == "$f":
                    name = str(held)
                    if not re.fullmatch(r"[0-9a-f]{64}\.\w{2,5}", name) or Path(name).suffix not in SUFFIXES:
                        return ""
                    here = self.found.get(name) or self.folder / name
                    if name not in self.missing and not here.is_file():
                        self.missing.add(name)
                    return str(here)
            return {k: self.unpack(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [self.unpack(v) for v in value]
        if isinstance(value, str) and key in FILE_FIELDS and re.search(r"[/\\:]", value):
            return ""                   # never a place on this computer or the network that the other side names
        return value

    def fingerprint(self, shared):
        def even(value):
            if isinstance(value, dict):
                return {str(k): even(v) for k, v in value.items()}
            if isinstance(value, list):
                return [even(v) for v in value]
            return f"{float(value):.3f}" if isinstance(value, (bool, int, float)) else value

        def mark(value):
            text = json.dumps(even(self.pack(value)), sort_keys=True, ensure_ascii=False)
            return hashlib.sha256(text.encode("utf-8")).hexdigest()

        def mark_of(place, value):
            if place not in shared.marks:
                shared.marks[place] = mark(value)
            return shared.marks[place]
        whole = [mark(shared.deck)]
        for pid in shared.sequence():
            page = shared.pages[pid]
            whole += [pid, mark_of((pid, None), page["props"])]
            whole += [uid + mark_of((pid, uid), page["items"][uid]) for uid in in_order(page["order"], page["items"])]
        return hashlib.sha256(" ".join(whole).encode("utf-8")).hexdigest()


# ----- one line between the two computers ---------------------------------------------------------------------
class Line(QObject):
    """A socket that sends messages in order, with the long texts they need before them and files between them."""
    message = Signal(dict)
    file_came = Signal(str)
    lost = Signal()

    def __init__(self, socket, content, parent=None):
        super().__init__(parent)
        self.socket, self.content = socket, content
        self.sent = set()               # names the other side has or is being sent
        self.files = deque()
        self.owed = set()               # files the other side needs that have not arrived here yet
        self.reading = None             # the file being sent: (name, open file, bytes left)
        self.coming = {}                # what is arriving: name -> [open file or list, bytes so far]
        self.heard = time.monotonic()
        self.over = False
        self.trusted = False
        socket.textMessageReceived.connect(self.text_came)
        socket.binaryMessageReceived.connect(self.piece_came)
        socket.disconnected.connect(self.end)
        socket.bytesWritten.connect(lambda _n: self.pump())

    def trust(self):
        self.trusted = True
        self.socket.setMaxAllowedIncomingMessageSize(MAX_MESSAGE)
        self.socket.setMaxAllowedIncomingFrameSize(MAX_MESSAGE)

    def send(self, kind, **more):
        """`more` is packed; what it needs goes along."""
        if self.over:
            return
        wanted = []
        packed = {key: self.content.pack(value, "", wanted) for key, value in more.items()}
        for sort, name in wanted:
            if name in self.sent:
                continue
            self.sent.add(name)
            if sort == "file":
                self.give(name)
            else:
                data = self.content.texts[name].encode("utf-8")
                for start in range(0, len(data), PIECE):
                    self.piece(b"T", name, start + PIECE >= len(data), data[start:start + PIECE])
        self.socket.sendTextMessage(json.dumps({"t": kind, **packed}, ensure_ascii=False))
        self.pump()

    def give(self, name):
        if self.content.found.get(name) or (self.content.folder / name).is_file():
            self.owed.discard(name)
            self.files.append(name)
        else:
            self.owed.add(name)

    def piece(self, sort, name, last, data):
        head = name.encode("ascii")
        self.socket.sendBinaryMessage(sort + (b"1" if last else b"0") + bytes([len(head)]) + head + data)

    def pump(self):
        """The next piece of a file, once the line is nearly free, so changes never wait long behind one."""
        if self.over or not self.trusted or not isValid(self.socket):
            return
        while self.socket.bytesToWrite() < 2 * PIECE and (self.reading or self.files):
            if self.reading is None:
                name = self.files.popleft()
                try:
                    path = self.content.found.get(name) or self.content.folder / name
                    self.reading = name, open(path, "rb"), os.path.getsize(path)
                except OSError:
                    continue
            name, stream, left = self.reading
            try:
                data = stream.read(PIECE)
            except OSError:
                data = b""
            left -= len(data)
            last = left <= 0 or not data
            self.piece(b"F", name, last, data)
            self.reading = name, stream, left
            if last:
                stream.close()
                self.reading = None

    def text_came(self, text):
        self.heard = time.monotonic()
        try:
            found = json.loads(text)
        except ValueError:
            return
        if isinstance(found, dict) and isinstance(found.get("t"), str):
            self.message.emit(found)

    def piece_came(self, data):
        self.heard = time.monotonic()
        data = bytes(data)
        if not self.trusted or len(data) < 4:
            return
        sort, last, size = data[:1], data[1:2] == b"1", data[2]
        name, data = data[3:3 + size].decode("ascii", "replace"), data[3 + size:]
        if sort == b"T" and re.fullmatch(r"[0-9a-f]{64}", name):
            held = self.coming.setdefault(name, [[], 0])
            held[0].append(data)
            held[1] += len(data)
            if held[1] > MAX_FILE:
                self.close()
            elif last:
                del self.coming[name]
                whole = b"".join(held[0])
                if hashlib.sha256(whole).hexdigest() == name:
                    text = whole.decode("utf-8")
                    self.content.texts[name] = text
                    self.content.names[text] = name
                    self.sent.add(name)
        elif sort == b"F" and re.fullmatch(r"[0-9a-f]{64}\.\w{2,5}", name) and Path(name).suffix in SUFFIXES:
            self.file_piece(name, last, data)

    def file_piece(self, name, last, data):
        target = self.content.folder / name
        partial = target.with_name(f"{name}.{id(self):x}.part")
        try:
            if name not in self.coming:
                self.content.folder.mkdir(parents=True, exist_ok=True)
                self.coming[name] = [open(partial, "wb"), 0, hashlib.sha256()]
            held = self.coming[name]
            held[0].write(data)
            held[1] += len(data)
            held[2].update(data)
            if last or held[1] > MAX_FILE:
                del self.coming[name]
                held[0].close()
                if held[2].hexdigest() == name[:64]:
                    if not target.exists():
                        partial.replace(target)
                    self.sent.add(name)
                    self.content.missing.discard(name)
                    self.file_came.emit(str(target))
                partial.unlink(missing_ok=True)
        except OSError:
            self.coming.pop(name, None)

    def end(self):
        if self.over:
            return
        self.over = True
        if self.reading:
            self.reading[1].close()
            self.reading = None
        for name, held in self.coming.items():
            if not isinstance(held[0], list):
                held[0].close()
                self.content.folder.joinpath(f"{name}.{id(self):x}.part").unlink(missing_ok=True)
        self.coming.clear()
        if isValid(self.socket):
            QTimer.singleShot(1500, self.socket, self.socket.deleteLater)      # its last words go out first
        self.lost.emit()

    def close(self):
        if not self.over:
            self.socket.flush()
            self.socket.close()
            self.end()


# ----- a presentation being edited together ---------------------------------------------------------------------
class Together(QObject):
    """One side of it. `view` is the presentation in this window (app/window/together_link.py):
        ready()                  whether its slides can be read and changed right now
        pages()                  its slides as they are, with ids
        take(ops, shared)        puts arriving changes on them
        holding()                {(slide id, object id)} this person has in hand
        hold(names)              what the others have: {(slide id, object id): name}
        file_came(path)          a picture's or video's file is here now
    Status: "waiting" (for somebody), "joining", "together", "lost" (trying again), "ended"."""
    changed = Signal()
    TICK = 50

    def __init__(self, view, name, folder, parent=None):
        super().__init__(parent)
        self.view, self.name = view, name
        self.content = Content(folder)
        self.shared = Shared()
        self.line = None
        self.status, self.why = "waiting", ""
        self.people = []                        # the others: (name, the slide they are on, from 1; 0 when not in the editor)
        self.said_holding = None
        self.inbox = deque()                    # (line, message): changes that wait until the slides can be changed
        self.looked = 0.0                       # when every slide was last looked at
        self.ticker = QTimer(self, interval=self.TICK)
        self.ticker.timeout.connect(self.tick)
        self.beat = QTimer(self, interval=BEAT_MS)
        self.beat.timeout.connect(self.alive)

    def set_status(self, status, why=""):
        if (status, why) != (self.status, self.why):
            self.status, self.why = status, why
            self.changed.emit()

    def lines(self):
        """The open lines: one for a guest, one to each guest for the one who shares."""
        return [self.line] if self.line is not None else []

    def take_line(self, line):
        self.said_holding = None
        line.message.connect(lambda message, one=line: one in self.lines() and self.came(message, one))
        line.lost.connect(lambda one=line: one in self.lines() and self.line_lost(one))
        line.file_came.connect(lambda path, one=line: self.file_here(path, one))

    def file_here(self, path, _line):
        self.view.file_came(path)

    def ask_for_files(self, line):
        """What was still on its way when a line broke."""
        self.content.missing = {name for name in self.content.missing if not (self.content.folder / name).is_file()}
        if self.content.missing:
            line.send("want", names=sorted(self.content.missing))

    def alive(self):
        for line in self.lines():
            if time.monotonic() - line.heard > SILENT:
                line.close()
            else:
                line.send("beat")

    def tick(self):
        if not self.view.ready():
            return
        while self.inbox:
            line, message = self.inbox.popleft()
            if line in self.lines():
                self.settle(message, line)
        self.look()
        if self.status == "together" and self.lines():
            holding = [sorted(map(list, self.view.holding())), self.view.place()]
            if holding != self.said_holding:
                self.said_holding = holding
                self.say_holding(*holding)

    def say_holding(self, items, at):
        self.line.send("hold", items=items, at=at)

    def look(self):
        """Finds what was changed here since the last look, and sends it. The slide in front is looked at each
        time, the others twice a second: a long presentation takes a while to go through."""
        pages, here = self.view.pages(), self.view.place() - 1
        if time.monotonic() - self.looked < .5 and [page["uid"] for page in pages] == self.shared.sequence():
            if not 0 <= here < len(pages):
                return
            one = pages[here]["uid"]
            ops = self.shared.changes_on(one, Shared.of([pages[here]]).pages[one])
        else:
            ops = self.shared.changes_to(Shared.of(pages))
            self.looked = time.monotonic()
        if ops:
            for op in ops:
                self.shared.apply(op)
            self.made(ops)

    def came(self, message, line):
        kind = message["t"]
        if kind == "beat":
            return
        if kind == "hold":
            self.others_hold(message, line)
        elif kind == "want":
            for name in as_list(message.get("names"))[:1000]:
                if name in self.content.found or name in line.sent:       # only what belongs to this presentation
                    line.give(name)
            line.pump()
        elif kind == "bye":
            self.other_left(line)
        elif self.view.ready() and not self.inbox:
            self.settle(message, line)
        else:
            self.inbox.append((line, message))

    def know(self, people):
        if people != self.people:
            self.people = people
            self.changed.emit()

    def end(self, why=""):
        if self.status == "ended":
            return
        self.ticker.stop()
        self.beat.stop()
        lines = self.lines()
        self.forget_lines()
        for line in lines:
            line.send("bye")
            line.close()
        self.view.hold({}, self.first)
        self.set_status("ended", why)

    def forget_lines(self):
        self.line = None

    def take(self, ops):
        """Puts arriving changes in; returns those that changed something."""
        ops = [op for op in ops if self.shared.apply(op)]
        self.view.take(ops, self.shared)
        return ops

    def read(self, message, key="ops"):
        found = self.content.unpack(message.get(key))
        return [op for op in found if sound(op)] if isinstance(found, list) else []


def as_list(value):
    return value if isinstance(value, list) else []


def slide_number(value):
    return value if isinstance(value, int) and 0 <= value < 100000 else 0


def sound(op):
    """Whether what arrived has the shape of a change."""
    if not isinstance(op, list) or not op or not isinstance(op[0], str):
        return False
    text, table, many = str, dict, list
    shapes = {"deck": (text, object), "pages": (many,), "page+": (text, table), "page-": (text,),
              "page": (text, table, many), "order": (text, many), "item+": (text, text, table),
              "item-": (text, text), "item": (text, text, table, many)}
    shape = shapes.get(op[0])
    if shape is None or len(op) != len(shape) + 1 or not all(isinstance(a, b) for a, b in zip(op[1:], shape)):
        return False
    if op[0] == "page+":
        return sound_page(op[2])
    if op[0] == "item+":
        return sound_item(op[3])
    if op[0] in ("pages", "order"):
        return all(isinstance(one, str) for one in op[-1])
    if op[0] == "page":
        return set(op[2]) <= set(PAGE_FIELDS)
    return True


def sound_item(fields):
    return all(isinstance(fields.get(key), (int, float)) for key in ("x", "y", "w", "h")) \
        and isinstance(fields.get("color"), QColor)


def sound_page(page):
    return isinstance(page.get("props"), dict) and isinstance(page.get("items"), dict) \
        and isinstance(page.get("order"), list) and set(page["props"]) <= set(PAGE_FIELDS) \
        and all(isinstance(item, dict) and sound_item(item) for item in page["items"].values())


class Peer:
    """A guest, as the one who shares knows them."""

    def __init__(self, line, who, name):
        self.line, self.id, self.name = line, who, name
        self.at, self.items, self.done = 0, set(), 0         # their slide, what they hold, their last change that is in


class Host(Together):
    """The side that shares: it gives the code, lets people in and orders the changes."""
    first = True                   # of two who take one object at the same moment, this one keeps it

    def __init__(self, view, name, title, folder, parent=None):
        super().__init__(view, name, folder, parent)
        self.title = title
        self.server = None
        self.address = ""
        self.codes = {}                 # by address: the code that leads there
        self.wrong = 0
        self.peers = []                 # in the order they came
        self.owners = {}                # (slide id, object id) -> the Peer who took it first
        self.checked = None
        self.strangers = []
        self.quiet = QTimer(self, interval=5000)
        self.quiet.timeout.connect(self.compare)

    def lines(self):
        return [peer.line for peer in self.peers]

    def forget_lines(self):
        self.peers, self.owners = [], {}

    def peer_of(self, line):
        return next(peer for peer in self.peers if peer.line is line)

    def open(self, addresses):
        """Start waiting for the others. False when no port is free."""
        from PySide6.QtNetwork import QHostAddress
        from PySide6.QtWebSockets import QWebSocketServer
        self.server = QWebSocketServer("ShineUp", QWebSocketServer.SslMode.NonSecureMode, self)
        self.server.newConnection.connect(self.knocked)
        if not any(self.server.listen(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), port) for port in PORTS):
            return False
        self.meet_at(addresses)
        self.shared = Shared()
        for op in self.shared.changes_to(Shared.of(self.view.pages())):
            self.shared.apply(op)
        self.ticker.start()
        self.beat.start()
        self.quiet.start()
        return True

    def meet_at(self, addresses):
        """This computer's addresses, the likeliest first; each has a code of its own."""
        self.codes = {one: self.codes.get(one) or make_code(one, self.server.serverPort()) for one in addresses}
        if self.address not in self.codes:
            self.address = next(iter(self.codes), "")
        self.changed.emit()

    @property
    def code(self):
        return self.codes.get(self.address, "")

    def knocked(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.setParent(self)
            if len(self.strangers) >= 8:
                socket.abort()
                continue
            socket.setMaxAllowedIncomingMessageSize(4096)
            line = Line(socket, self.content, self)
            self.strangers.append(line)
            line.message.connect(lambda message, one=line: self.asked(one, message))
            line.lost.connect(lambda one=line: self.strangers.remove(one) if one in self.strangers else None)
            QTimer.singleShot(8000, line, lambda one=line: None if one.trusted else one.close())

    def asked(self, line, message):
        """Someone at the door: the code first, then whether there is room."""
        if line.trusted or line not in self.strangers:
            return
        given = plain(message.get("code", "")).encode("ascii", "replace")
        right = False
        for code in self.codes.values():
            right |= hmac.compare_digest(given, plain(code).encode("ascii"))
        who = str(message.get("id", ""))[:64]
        if message["t"] != "hello" or not right:
            self.wrong += 1
            line.send("no", why="code")
            line.close()
            if self.wrong >= WRONG_TRIES:           # someone is guessing
                self.wrong = 0
                self.codes = {one: make_code(one, self.server.serverPort()) for one in self.codes}
                self.changed.emit()
            return
        if message.get("v") != VERSION:
            line.send("no", why="version")
            line.close()
            return
        back = next((peer for peer in self.peers if who and peer.id == who), None)      # their old line is not known to be dead yet
        if back is None and len(self.peers) >= MOST - 1:
            line.send("no", why="full")
            line.close()
            return
        self.strangers.remove(line)
        if back is not None:
            self.peers.remove(back)
            back.line.close()
        line.trust()
        if self.view.ready():
            self.look()                             # what goes out here still belongs to the others only
        self.peers.append(Peer(line, who, str(message.get("name", ""))[:60]))
        self.take_line(line)
        line.send("welcome", name=self.name, title=self.title, deck=self.whole())
        self.ask_for_files(line)
        self.checked = None
        self.set_status("together")
        self.told()

    def whole(self):
        return {"deck": self.shared.deck, "order": self.shared.sequence(), "pages": self.shared.pages}

    def made(self, ops, but=None):
        for line in self.lines():
            if line is not but:
                line.send("ops", ops=ops)

    def settle(self, message, line):
        peer = self.peer_of(line)
        if message["t"] == "ops":
            self.look()                 # what was done here before this arrived comes before it
            ops = self.take(self.read(message))
            if ops:
                self.made(ops, but=line)
            peer.done = message.get("n", 0)
            line.send("done", n=peer.done)
        elif message["t"] == "again":
            self.look()
            line.send("whole", deck=self.whole(), n=peer.done)
            self.checked = None

    def file_here(self, path, line):
        super().file_here(path, line)
        name = Path(path).name
        for other in self.lines():
            if name in other.owed:
                other.give(name)
                other.pump()

    # ----- who is where, and who has what: everybody hears it from here -----------------------------------------
    def others_hold(self, message, line):
        peer = self.peer_of(line)
        peer.items = {(str(one[0]), str(one[1])) for one in as_list(message.get("items"))[:5000] if isinstance(one, list) and len(one) == 2}
        peer.at = slide_number(message.get("at"))
        self.told()

    def say_holding(self, items, at):
        self.pass_on(items, at)

    def told(self):
        """Something about the guests is new."""
        self.owners = {one: peer for one, peer in self.owners.items() if peer in self.peers and one in peer.items}
        for peer in self.peers:
            for one in peer.items:
                self.owners.setdefault(one, peer)            # who had it first keeps it
        self.view.hold({one: peer.name for one, peer in self.owners.items()}, True)
        self.know([(peer.name, peer.at) for peer in self.peers])
        self.pass_on(*(self.said_holding or [[], 0]))

    def pass_on(self, items, at):
        mine = {tuple(one) for one in items}
        for peer in self.peers:
            held = [[*one, self.name] for one in sorted(mine)]
            held += [[*one, owner.name] for one, owner in self.owners.items() if owner is not peer and one not in mine]
            peer.line.send("hold", items=held, people=[[self.name, at], *([one.name, one.at] for one in self.peers if one is not peer)])

    def compare(self):
        if not self.peers or self.status != "together":
            return
        mark = self.content.fingerprint(self.shared)
        if mark != self.checked:
            self.checked = mark
            for line in self.lines():
                line.send("check", mark=mark)

    def line_lost(self, line):
        self.peers.remove(self.peer_of(line))
        if self.status != "ended":
            if not self.peers:
                self.set_status("waiting")
            self.told()

    def other_left(self, line):
        line.close()

    def end(self, why=""):
        super().end(why)
        self.quiet.stop()
        for line in list(self.strangers):
            line.close()
        if self.server is not None:
            self.server.close()


class Guest(Together):
    """The side that typed the code."""
    first = False
    arrived = Signal(str, list)            # the presentation's title and slides, the first time

    def __init__(self, view, name, code, folder, parent=None):
        super().__init__(view, name, folder, parent)
        self.code, self.id = code, uuid.uuid4().hex
        self.status = "joining"
        self.count = 0
        self.unsure = deque()              # (number, changes) the other side has not put in yet
        self.since = time.monotonic()
        self.inside = False                # was let in at least once
        self.resets = 0

    def open(self):
        self.connect_line()
        self.beat.start()

    def connect_line(self):
        from PySide6.QtWebSockets import QWebSocket
        if self.status == "ended":
            return
        found = read_code(self.code)
        if found is None:
            self.end("code")
            return
        socket = QWebSocket(parent=self)
        from PySide6.QtNetwork import QNetworkProxy
        socket.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))
        line = Line(socket, self.content, self)
        line.trust()
        self.inbox.clear()
        self.line = line
        self.take_line(line)
        socket.connected.connect(lambda: line.send("hello", v=VERSION, code=self.code, id=self.id, name=self.name))
        socket.errorOccurred.connect(lambda _error: line.end())
        QTimer.singleShot(6000, line, lambda: None if line.over or socket.isValid() else (socket.abort(), line.end()))
        socket.open(QUrl(f"ws://{found[0]}:{found[1]}/"))

    def line_lost(self, _line):
        self.line = None
        self.view.hold({}, False)
        if self.status == "ended":
            return
        if not self.inside:
            self.end("reach")
            return
        if self.status != "lost":
            self.since = time.monotonic()
            self.set_status("lost")
        if time.monotonic() - self.since > RETRY_FOR:
            self.end("lost")
        else:
            QTimer.singleShot(2000, self, self.connect_line)

    def other_left(self, _line):
        self.end("bye")

    told_people = False                    # whether the list of everybody has come

    def others_hold(self, message, _line):
        self.told_people = True
        self.view.hold({(str(one[0]), str(one[1])): str(one[2])[:60] for one in as_list(message.get("items"))
                        if isinstance(one, list) and len(one) == 3}, False)
        self.know([(str(one[0])[:60], slide_number(one[1])) for one in as_list(message.get("people"))[:MOST]
                   if isinstance(one, list) and len(one) == 2])

    def came(self, message, line):
        if message["t"] == "no":
            self.end(str(message.get("why", "code")))
        elif message["t"] == "welcome" and not self.inside:
            self.people = [(str(message.get("name", ""))[:60], 0)]
            whole = self.read_whole(message)
            if whole is None:
                self.end("version")
                return
            self.inside = True
            pages = []
            blank = Shared()
            ops = blank.changes_to(whole)
            for op in ops:
                self.shared.apply(op)
            for pid in whole.sequence():
                page = whole.pages[pid]
                pages.append({"uid": pid, **keep(page["props"]),
                              "items": [{**keep(page["items"][uid]), "uid": uid}
                                        for uid in in_order(page["order"], page["items"])]})
                pages[-1].setdefault("background", QColor("#ffffff"))
            pages[0].update(keep(whole.deck))
            self.arrived.emit(str(message.get("title", ""))[:80], pages)
            self.ticker.start()
            self.set_status("together")
        elif not self.inside:
            return
        else:
            super().came(message, line)

    def read_whole(self, message):
        found = self.content.unpack(message.get("deck"))
        if not (isinstance(found, dict) and isinstance(found.get("pages"), dict) and found["pages"]
                and isinstance(found.get("order"), list) and isinstance(found.get("deck"), dict)
                and all(isinstance(page, dict) and sound_page(page) for page in found["pages"].values())):
            return None
        whole = Shared()
        whole.order, whole.pages = [str(one) for one in found["order"]], found["pages"]
        whole.deck = {key: found["deck"][key] for key in DECK_FIELDS if found["deck"].get(key)}
        return whole

    def made(self, ops):
        self.count += 1
        self.unsure.append((self.count, ops))
        if self.line is not None and self.status == "together":
            self.line.send("ops", ops=ops, n=self.count)

    def settle(self, message, line):
        kind = message["t"]
        if kind == "done":
            while self.unsure and self.unsure[0][0] <= message.get("n", 0):
                self.unsure.popleft()
        elif kind == "ops":
            self.look()
            held = set().union(*(touched(op) for _n, ops in self.unsure for op in ops)) if self.unsure else set()
            ops = [without(op, held) for op in self.read(message)]
            self.take([op for op in ops if op is not None])
        elif kind in ("welcome", "whole"):
            self.start_over(message)
            self.ask_for_files(line)
        elif kind == "check":
            self.look()
            if self.unsure:
                return
            if message.get("mark") == self.content.fingerprint(self.shared):
                self.resets = 0
            elif self.resets < 3:
                self.resets += 1
                self.line.send("again")

    def start_over(self, message):
        """The whole presentation as the other side has it, and on it what was done here meanwhile."""
        whole = self.read_whole(message)
        if whole is None:
            return
        self.look()
        done = message.get("n", 0) if message["t"] == "whole" else None
        mine = [op for number, ops in self.unsure if done is None or number > done for op in ops]
        self.unsure.clear()
        self.take(self.shared.changes_to(whole))
        self.shared = whole
        if mine:
            # On the slides only: the next look finds them there and sends them anew.
            after = copy_of(self.shared)
            self.view.take([op for op in mine if after.apply(op)], after)
        self.set_status("together")

    def tick(self):
        if self.status == "lost" and not self.inbox:
            if self.view.ready():
                self.look()
            return
        super().tick()


def copy_of(shared):
    made = Shared()
    made.order, made.pages, made.deck = list(shared.order), keep(shared.pages), keep(shared.deck)
    return made
