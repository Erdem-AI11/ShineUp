"""Presentations with a password: their files are really encrypted, not only hidden behind a question.

A protected presentation's folder holds
    project.json   only its name, the number of slides and "locked": true
    locked.bin     the real project.json and the list of its files, encrypted
    locked/        every other file (slide pictures, videos, music, 3D models), each encrypted under a name that says nothing

The key is made from the password with scrypt; the files are sealed with AES-256-GCM by Windows itself (bcrypt.dll).
The password is kept nowhere. Without it nobody can open the presentation, Shine Up's makers included.

While a presentation is open its files lie readable in its folder, since the editor and the show work from them. Every
save renews the encrypted copy as well, so closing (or the next start, after a crash) only has to remove the readable ones."""
import ctypes
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import unicodedata
from pathlib import Path

INDEX, BLOBS, PENDING = "locked.bin", "locked", "locked.pending"
MAGIC = b"SHINEUP-LOCK-1\n"
COST = (15, 8, 1)               # scrypt: 2^15 rounds of 8 blocks, 32 MB and about a tenth of a second for each guess
CHUNK = 4 * 1024 * 1024
KEYS = {}                       # folder -> (key, salt, cost) of the presentations that are open now


class WrongPassword(Exception):
    pass


class Damaged(Exception):
    pass


def available():
    return sys.platform == "win32"


# ----- AES-256-GCM of Windows -----------------------------------------------------------------------
class _AuthInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_ulong), ("dwInfoVersion", ctypes.c_ulong), ("pbNonce", ctypes.c_void_p), ("cbNonce", ctypes.c_ulong),
                ("pbAuthData", ctypes.c_void_p), ("cbAuthData", ctypes.c_ulong), ("pbTag", ctypes.c_void_p), ("cbTag", ctypes.c_ulong),
                ("pbMacContext", ctypes.c_void_p), ("cbMacContext", ctypes.c_ulong), ("cbAAD", ctypes.c_ulong),
                ("cbData", ctypes.c_ulonglong), ("dwFlags", ctypes.c_ulong)]


TAG_MISMATCH = 0xC000A002


class Aes:
    """One key; seal() and open() work on whole pieces of up to a few megabytes."""

    def __init__(self, key):
        assert len(key) == 32
        b = self.b = ctypes.WinDLL("bcrypt")
        pointer, number = ctypes.c_void_p, ctypes.c_ulong
        b.BCryptOpenAlgorithmProvider.argtypes = [ctypes.POINTER(pointer), ctypes.c_wchar_p, ctypes.c_wchar_p, number]
        b.BCryptSetProperty.argtypes = [pointer, ctypes.c_wchar_p, pointer, number, number]
        b.BCryptGenerateSymmetricKey.argtypes = [pointer, ctypes.POINTER(pointer), pointer, number, pointer, number, number]
        for call in (b.BCryptEncrypt, b.BCryptDecrypt):
            call.argtypes = [pointer, pointer, number, pointer, pointer, number, pointer, number, ctypes.POINTER(number), number]
        b.BCryptDestroyKey.argtypes = [pointer]
        b.BCryptCloseAlgorithmProvider.argtypes = [pointer, number]
        self.provider, self.key = pointer(), pointer()
        self.check(b.BCryptOpenAlgorithmProvider(ctypes.byref(self.provider), "AES", None, 0))
        mode = ctypes.create_unicode_buffer("ChainingModeGCM")
        self.check(b.BCryptSetProperty(self.provider, "ChainingMode", mode, ctypes.sizeof(mode), 0))
        self.check(b.BCryptGenerateSymmetricKey(self.provider, ctypes.byref(self.key), None, 0, ctypes.c_char_p(key), 32, 0))

    @staticmethod
    def check(status):
        if status:
            raise OSError(f"bcrypt {status & 0xFFFFFFFF:08x}")

    def close(self):
        if self.key:
            self.b.BCryptDestroyKey(self.key)
            self.key = None
        if self.provider:
            self.b.BCryptCloseAlgorithmProvider(self.provider, 0)
            self.provider = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _run(self, call, data, nonce, aad, tag):
        parts = [ctypes.create_string_buffer(part, max(1, len(part))) for part in (nonce, aad)]
        info = _AuthInfo(cbSize=ctypes.sizeof(_AuthInfo), dwInfoVersion=1, pbNonce=ctypes.addressof(parts[0]), cbNonce=len(nonce),
                         pbAuthData=ctypes.addressof(parts[1]), cbAuthData=len(aad), pbTag=ctypes.addressof(tag), cbTag=16)
        out, written = ctypes.create_string_buffer(max(1, len(data))), ctypes.c_ulong()
        status = call(self.key, ctypes.cast(ctypes.c_char_p(data), ctypes.c_void_p), len(data), ctypes.byref(info), None, 0, out, len(data),
                      ctypes.byref(written), 0) & 0xFFFFFFFF
        if status == TAG_MISMATCH:
            raise Damaged()
        self.check(status)
        return out.raw[:written.value]

    def seal(self, data, nonce, aad):
        tag = ctypes.create_string_buffer(16)
        return self._run(self.b.BCryptEncrypt, data, nonce, aad, tag) + tag.raw

    def open(self, data, nonce, aad):
        if len(data) < 16:
            raise Damaged()
        return self._run(self.b.BCryptDecrypt, data[:-16], nonce, aad, ctypes.create_string_buffer(data[-16:], 16))


# ----- keys and streams -----------------------------------------------------------------------------
def make_key(password, salt, cost=COST):
    rounds, block, lanes = cost
    if not (10 <= rounds <= 20 and 1 <= block <= 16 and 1 <= lanes <= 4):
        raise Damaged()
    words = unicodedata.normalize("NFKC", password).encode("utf-8")
    return hashlib.scrypt(words, salt=salt, n=1 << rounds, r=block, p=lanes, maxmem=(1 << rounds) * block * 256 + (1 << 21), dklen=32)


def _part(key, label):
    return hmac.new(key, label, hashlib.sha256).digest()


def _seal_stream(key, name, read, out):
    """Each file has a key of its own (from a random salt), so the counting nonces never come twice for one key. The number
    of the piece, the last one's mark and the name are sealed in: nothing can be cut off, reordered or swapped unnoticed."""
    salt = os.urandom(16)
    out.write(salt)
    with Aes(_part(key, b"file" + salt)) as aes:
        number, piece = 0, read(CHUNK)
        while True:
            following = read(CHUNK)
            last = not following
            sealed = aes.seal(piece, struct.pack(">IQ", 0, number), name + struct.pack(">Q?", number, last))
            out.write(struct.pack(">I?", len(sealed), last) + sealed)
            if last:
                return
            number, piece = number + 1, following


def _open_stream(key, name, source, write):
    salt = source.read(16)
    if len(salt) != 16:
        raise Damaged()
    with Aes(_part(key, b"file" + salt)) as aes:
        number = 0
        while True:
            head = source.read(5)
            if len(head) != 5:
                raise Damaged()
            length, last = struct.unpack(">I?", head)
            if length > CHUNK + 16:
                raise Damaged()
            write(aes.open(source.read(length), struct.pack(">IQ", 0, number), name + struct.pack(">Q?", number, last)))
            if last:
                return
            number += 1


def _write_whole(path, fill):
    """The file as a whole or not at all."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        with open(temporary, "wb") as out:
            fill(out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


# ----- a presentation's folder ----------------------------------------------------------------------
def _name(folder):
    return str(Path(folder).resolve())


def is_protected(folder):
    return folder is not None and (Path(folder) / INDEX).is_file()


def is_open(folder):
    return _name(folder) in KEYS


def needs_password(folder):
    return is_protected(folder) and not is_open(folder)


def _plain_files(folder):
    """The readable files of the presentation, but project.json."""
    for path in sorted(Path(folder).rglob("*")):
        relative = path.relative_to(folder)
        if path.is_file() and relative.parts[0] != BLOBS and relative.as_posix() not in (INDEX, INDEX + ".tmp", PENDING, "project.json") \
                and not path.name.endswith((".tmp", ".lock")):
            yield path, relative.as_posix()


def _head(folder):
    """(salt, cost, check, the stream after them) of locked.bin."""
    stream = open(Path(folder) / INDEX, "rb")
    head = stream.read(len(MAGIC) + 16 + 3 + 32)
    if len(head) != len(MAGIC) + 51 or not head.startswith(MAGIC):
        stream.close()
        raise Damaged()
    rest = head[len(MAGIC):]
    return rest[:16], tuple(rest[16:19]), rest[19:], stream


def _check(folder, password):
    """The key, when the password is right."""
    salt, cost, check, stream = _head(folder)
    stream.close()
    key = make_key(password, salt, cost)
    if not hmac.compare_digest(_part(key, b"check"), check):
        raise WrongPassword()
    return key, salt, cost


def _seal(folder, held):
    """Renews the encrypted copy from the readable files. A file that is sealed already is not done again: slide pictures,
    videos and music carry their content in their names, so the same name is the same file."""
    key, salt, cost = held
    folder = Path(folder)
    blobs = folder / BLOBS
    blobs.mkdir(exist_ok=True)
    files, kept = {}, set()
    for path, relative in _plain_files(folder):
        state = path.stat()
        blob = _part(key, f"name|{relative}|{state.st_size}".encode())[:16].hex()
        files[relative] = blob
        kept.add(blob)
        if not (blobs / blob).is_file():
            with open(path, "rb") as stream:
                _write_whole(blobs / blob, lambda out: _seal_stream(key, blob.encode(), stream.read, out))
    manifest = (folder / "project.json").read_bytes()
    index = json.dumps({"project": manifest.decode("utf-8"), "files": files}, ensure_ascii=False).encode("utf-8")

    def fill(out):
        from io import BytesIO
        out.write(MAGIC + salt + bytes(cost) + _part(key, b"check"))
        _seal_stream(key, INDEX.encode(), BytesIO(index).read, out)
    _write_whole(folder / INDEX, fill)
    for path in blobs.iterdir():
        if path.name not in kept:
            path.unlink(missing_ok=True)


def _public(manifest):
    """What may be read without the password."""
    return {"name": manifest.get("name", ""), "locked": True, "edited_at": manifest.get("edited_at") or time.time(),
            "count": len(manifest.get("design_pages") or manifest.get("slides") or []), "slides": []}


def _hide(folder):
    """Removes the readable files; the encrypted copy must be complete. False when one is still in use."""
    folder, clear = Path(folder), True
    try:
        manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {"name": folder.name}
    if not manifest.get("locked"):
        data = json.dumps(_public(manifest), ensure_ascii=False, indent=2).encode("utf-8")
        _write_whole(folder / "project.json", lambda out: out.write(data))
    for path, _relative in list(_plain_files(folder)):
        try:
            path.unlink()
        except OSError:
            clear = False
    for path in folder.rglob("*.tmp"):
        try:
            path.unlink()
        except OSError:
            clear = False
    return clear


def locked_files(folder):
    """(name, bytes) of a protected presentation as it is when closed, for a backup."""
    folder = Path(folder)
    manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    if not manifest.get("locked"):
        manifest = _public(manifest)
    yield "project.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    yield INDEX, (folder / INDEX).read_bytes()
    for path in sorted((folder / BLOBS).iterdir()):
        if not path.name.endswith(".tmp"):
            yield f"{BLOBS}/{path.name}", path.read_bytes()


def protect(folder, password):
    """Gives an open presentation a password, or another one."""
    folder = Path(folder)
    salt = os.urandom(16)
    held = make_key(password, salt), salt, COST
    # Other keys give other names: the older encrypted files stay until the new list is written.
    _seal(folder, held)
    KEYS[_name(folder)] = held


def unprotect(folder):
    """Back to an ordinary presentation; it must be open."""
    import shutil
    folder = Path(folder)
    if not is_open(folder):
        raise WrongPassword()
    (folder / INDEX).unlink(missing_ok=True)
    (folder / PENDING).unlink(missing_ok=True)
    shutil.rmtree(folder / BLOBS, ignore_errors=True)
    KEYS.pop(_name(folder), None)


def unlock(folder, password):
    """Makes the files readable. After a save that could not be sealed the readable ones are the newer: they stay."""
    folder = Path(folder)
    held = _check(folder, password)
    if (folder / PENDING).is_file():
        _seal(folder, held)
        (folder / PENDING).unlink(missing_ok=True)
        KEYS[_name(folder)] = held
        return
    key = held[0]
    index = bytearray()
    _salt, _cost, _known, stream = _head(folder)
    with stream:
        _open_stream(key, INDEX.encode(), stream, index.extend)
    try:
        index = json.loads(index.decode("utf-8"))
        manifest = json.loads(index["project"])
        files = dict(index["files"])
    except (ValueError, KeyError, TypeError):
        raise Damaged() from None
    try:
        public = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        if public.get("name"):
            manifest["name"] = public["name"]          # it may have been renamed while it was closed
    except (OSError, ValueError):
        pass
    root = folder.resolve()
    try:
        for relative, blob in files.items():
            target = (folder / relative).resolve()
            if root not in target.parents or not str(blob).isalnum():
                raise Damaged()
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(folder / BLOBS / blob, "rb") as source:
                    _write_whole(target, lambda out: _open_stream(key, blob.encode(), source, out.write))
            except FileNotFoundError:
                raise Damaged() from None
        data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
        _write_whole(folder / "project.json", lambda out: out.write(data))
    except (Damaged, OSError):
        _hide(folder)
        raise
    KEYS[_name(folder)] = held


def before_save(folder):
    """From here until sealed() the readable files may be newer than the encrypted copy."""
    if folder is not None and is_open(folder):
        (Path(folder) / PENDING).write_bytes(b"")


def sealed(folder):
    """After a save: the encrypted copy is renewed."""
    if folder is not None and is_open(folder):
        _seal(folder, KEYS[_name(folder)])
        (Path(folder) / PENDING).unlink(missing_ok=True)


def lock(folder):
    """The presentation was closed. True when nothing readable is left."""
    name = _name(folder)
    held = KEYS.get(name)
    if held is None:
        return True
    folder = Path(folder)
    if not (folder / INDEX).is_file():                 # moved to the bin or deleted meanwhile
        KEYS.pop(name, None)
        return True
    if (folder / "project.json").is_file() and not json.loads((folder / "project.json").read_text(encoding="utf-8")).get("locked"):
        before_save(folder)
        sealed(folder)
    if not _hide(folder):
        return False
    KEYS.pop(name, None)
    return True


def sweep(projects):
    """At the start: what a crash or a power cut left readable goes. An unsealed save is never removed."""
    for index in Path(projects).glob("*/" + INDEX):
        folder = index.parent
        if not is_open(folder) and not (folder / PENDING).is_file():
            try:
                _hide(folder)
            except OSError:
                pass


# ----- drafts of protected presentations ---------------------------------------------------------------
def seal_draft(folder, data):
    """The bytes of an unsaved draft, sealed with the presentation's own key."""
    from io import BytesIO
    out = BytesIO()
    _seal_stream(KEYS[_name(folder)][0], b"draft", BytesIO(data).read, out)
    return out.getvalue()


def open_draft(folder, data):
    from io import BytesIO
    out = bytearray()
    _open_stream(KEYS[_name(folder)][0], b"draft", BytesIO(data), out.extend)
    return bytes(out)
