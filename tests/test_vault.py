"""Password protection: the files themselves, away from any window."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import vault as V                                                 # noqa: E402

ROOT = Path(tempfile.mkdtemp())
SECRET = "Gizli cümle: sınav soruları"


def presentation(name="Deck", big=0):
    folder = ROOT / name
    (folder / "slides").mkdir(parents=True)
    (folder / "media").mkdir()
    (folder / "slides" / "slide-1-aa.png").write_bytes(b"PICTURE" * 1000)
    (folder / "media" / "film.mp4").write_bytes(b"MOVIE-DATA" * (100 + big))
    (folder / "media" / "empty.bin").write_bytes(b"")
    (folder / "project.json").write_text(json.dumps({"name": name, "design_pages": [{"items": [{"text": SECRET}]}], "slides": ["slide-1-aa.png"],
                                                     "edited_at": 5.0}, ensure_ascii=False), encoding="utf-8")
    return folder


def everything(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def fails(kind, call, *args):
    try:
        call(*args)
    except kind:
        return True
    raise AssertionError(f"{kind.__name__} expected")


def test_known_answer():
    # NIST's AES-256-GCM vectors (test cases 13 and 14).
    with V.Aes(bytes(32)) as aes:
        assert aes.seal(b"", bytes(12), b"").hex() == "530f8afbc74536b9a963b4f1c4cb738b"
        assert aes.seal(bytes(16), bytes(12), b"").hex() == "cea7403d4d606b6e074ec5d3baf39d18d0d1c8a799996bf0265b98b5d48ab919"
        fails(V.Damaged, aes.open, bytes(32), bytes(12), b"")


def test_round():
    folder = presentation()
    before = everything(folder)
    V.protect(folder, "şifre 123")
    assert V.is_protected(folder) and V.is_open(folder) and not V.needs_password(folder)
    assert V.lock(folder) and V.needs_password(folder)
    left = everything(folder)
    blob = b"".join(left.values()) + "".join(left).encode()
    for word in (SECRET.encode(), b"PICTURE", b"MOVIE", b"film", b"slide-1", "sınav".encode()):
        assert word not in blob, word
    public = json.loads(left["project.json"])
    assert public == {"name": "Deck", "locked": True, "edited_at": 5.0, "count": 1, "slides": []}
    for wrong in ("", "şifre 124", "Şifre 123", "şifre 123 "):
        fails(V.WrongPassword, V.unlock, folder, wrong)
        assert everything(folder) == left
    V.unlock(folder, "şifre 123")
    now = everything(folder)
    assert json.loads(now.pop("project.json")) == json.loads(before.pop("project.json"))
    assert {k: v for k, v in now.items() if not k.startswith("locked")} == before
    V.unprotect(folder)
    assert not V.is_protected(folder) and set(everything(folder)) == set(before) | {"project.json"}


def test_saving_changing_and_renaming():
    folder = presentation("Two", 900_000)
    start = time.time()
    V.protect(folder, "a")
    first = time.time() - start
    blobs = {p.name: p.stat().st_mtime_ns for p in (folder / V.BLOBS).iterdir()}
    V.before_save(folder)
    manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    manifest["design_pages"][0]["items"][0]["text"] = "changed"
    (folder / "project.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "slides" / "slide-1-aa.png").unlink()
    (folder / "slides" / "slide-1-bb.png").write_bytes(b"NEW")
    start = time.time()
    V.sealed(folder)
    print(f"   9 MB: first {first:.2f} s, a later save {time.time() - start:.2f} s")
    after = {p.name: p.stat().st_mtime_ns for p in (folder / V.BLOBS).iterdir()}
    assert len(after) == 3 and sum(blobs.get(n) == t for n, t in after.items()) == 2        # the video was not done again
    V.protect(folder, "b")
    assert V.lock(folder)
    public = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    (folder / "project.json").write_text(json.dumps({**public, "name": "New name"}), encoding="utf-8")
    fails(V.WrongPassword, V.unlock, folder, "a")
    V.unlock(folder, "b")
    manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "New name" and manifest["design_pages"][0]["items"][0]["text"] == "changed"
    assert (folder / "slides" / "slide-1-bb.png").read_bytes() == b"NEW" and (folder / "media" / "film.mp4").stat().st_size == 9_001_000
    V.lock(folder)


def test_crash():
    folder = presentation("Crash")
    V.protect(folder, "x")
    V.KEYS.clear()                                          # the power went while it was open
    V.sweep(ROOT)
    assert not (folder / "slides" / "slide-1-aa.png").exists() and SECRET.encode() not in b"".join(everything(folder).values())
    V.unlock(folder, "x")
    # It went in the middle of a save: the newer readable files are kept, and sealed when it is opened again.
    V.before_save(folder)
    (folder / "slides" / "slide-2-cc.png").write_bytes(b"NEWER")
    V.KEYS.clear()
    V.sweep(ROOT)
    assert (folder / "slides" / "slide-2-cc.png").exists()
    fails(V.WrongPassword, V.unlock, folder, "y")
    V.unlock(folder, "x")
    assert V.lock(folder) and not (folder / "slides" / "slide-2-cc.png").exists()
    V.unlock(folder, "x")
    assert (folder / "slides" / "slide-2-cc.png").read_bytes() == b"NEWER"
    V.lock(folder)


def test_tampering():
    folder = presentation("Bad", 900_000)
    V.protect(folder, "x")
    V.lock(folder)
    blob = max((folder / V.BLOBS).iterdir(), key=lambda p: p.stat().st_size)
    good = blob.read_bytes()
    pieces = 16 + 5 + V.CHUNK + 16
    for bad in (good[:-1], good[:pieces], good[:5000] + bytes([good[5000] ^ 1]) + good[5001:],
                good[:16] + good[pieces:pieces * 2 - 16] + good[16:pieces] + good[pieces * 2 - 16:]):
        blob.write_bytes(bad)
        fails(V.Damaged, V.unlock, folder, "x")
        assert V.needs_password(folder) and SECRET.encode() not in b"".join(everything(folder).values())
        assert not (folder / "media" / "film.mp4").exists()
    blob.write_bytes(good)
    V.unlock(folder, "x")
    draft = V.seal_draft(folder, SECRET.encode())
    assert SECRET.encode() not in draft and V.open_draft(folder, draft) == SECRET.encode()
    V.lock(folder)


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("ok", name, flush=True)
os._exit(0)
