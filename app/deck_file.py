"""A whole presentation in one file, name.shineup: slides, pictures, videos, music, 3D models and notes.

It is a zip with a small note in front (which way it is written, and which presentation it is), then the presentation's own
folder. One with a password goes in as it lies on the disk, encrypted. The file may come from anybody, so opening it trusts
nothing: it is unpacked in a place of its own, looked through, and only then stands among the presentations."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath

SUFFIX = ".shineup"
NOTE = "shineup.json"
FORMAT = 1                                       # one that older versions cannot read gets the next number
HOLD = ".opening"                                # in the presentations folder: what is being unpacked
KNOWN = "shineup_files.json"                     # there too: which folder is which presentation
PLACES = ("slides", "media", "audio", "locked")
MOST_FILES, MOST_SLIDES = 20000, 1000
MOST_TEXT = 512 * 2 ** 20                        # project.json, with the pictures inside it
SPARE = 300 * 2 ** 20                            # room that stays free on the disk
PIECE = 1024 * 1024
MEDIA = {".png", ".jpg", ".jpeg", ".jfif", ".webp", ".bmp", ".gif", ".svg", ".mp4", ".m4v", ".mov", ".webm", ".mkv", ".avi", ".wmv",
         ".glb", ".gltf", ".obj", ".stl"}
SMALLER = {".json", ".svg", ".bmp", ".gltf", ".obj", ".stl", ".wav"}        # the other kinds are compressed already
RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


class NotOurs(ValueError):
    """Damaged, or no presentation at all."""


class TooNew(ValueError):
    """Written by a version of Shine Up that came later."""


class NoRoom(OSError):
    pass


class Stopped(Exception):
    pass


# ----- the files a presentation points to ------------------------------------------------------------------
def repath(value, change):
    """The value with change(path, holder) in place of every "path". What stays the same is not copied."""
    if isinstance(value, dict):
        made = {}
        for key, held in value.items():
            new = change(held, value) if key == "path" and isinstance(held, str) else repath(held, change)
            if new is not held:
                made[key] = new
        return {**value, **made} if made else value
    if isinstance(value, (list, tuple)):
        made = [repath(one, change) for one in value]
        return made if any(a is not b for a, b in zip(made, value)) else value
    return value


def inside(path, place="media"):
    """Whether it is written as a file of the presentation's own folder."""
    parts = PurePosixPath(path).parts
    return len(parts) == 2 and parts[0] == place and "\\" not in path and ":" not in path and parts[1] != ".."


_taken = {}                                      # (folder, file) -> (changed, size, name): saving again copies nothing


def take_in(folder, source):
    """Copies a file into the presentation's media, under a name made of its content. Its place there, or None when it is
    neither here nor known from an earlier save."""
    source, media = Path(source), Path(folder) / "media"
    if source.parent == media:
        return f"media/{source.name}" if source.is_file() else None
    key, known = (str(media), str(source)), _taken.get((str(media), str(source)))
    try:
        facts = source.stat()
        if not source.is_file():
            raise FileNotFoundError(str(source))
    except OSError:                              # moved or deleted since; the copy stays
        return f"media/{known[2]}" if known and (media / known[2]).is_file() else None
    if known and known[:2] == (facts.st_mtime_ns, facts.st_size) and (media / known[2]).is_file():
        return f"media/{known[2]}"
    media.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=media, suffix=".tmp")
    try:
        digest = hashlib.sha256()
        with os.fdopen(handle, "wb") as out, source.open("rb") as stream:
            while piece := stream.read(PIECE):
                digest.update(piece)
                out.write(piece)
        name = digest.hexdigest() + source.suffix.lower()
        if not (media / name).exists():
            os.replace(temporary, media / name)
    finally:
        Path(temporary).unlink(missing_ok=True)
    _taken[key] = facts.st_mtime_ns, facts.st_size, name
    return f"media/{name}"


# ----- which presentation is which -------------------------------------------------------------------------
def _marks(projects):
    try:
        kept = json.loads((Path(projects) / KNOWN).read_text(encoding="utf-8"))
        return kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        return {}


_marking = threading.Lock()


def _mark(folder, **words):
    """Remembers something about this folder. Another one that later has the same name is not taken for it."""
    from app.core import write_text_atomic
    folder = Path(folder)
    with _marking:                               # a backup marks them from its own thread
        kept = {name: one for name, one in _marks(folder.parent).items() if (folder.parent / name).is_dir()}
        born, old = folder.stat().st_ctime_ns, kept.get(folder.name)
        kept[folder.name] = {**(old if isinstance(old, dict) and old.get("born") == born else {}), "born": born, **words}
        write_text_atomic(folder.parent / KNOWN, json.dumps(kept, ensure_ascii=False, indent=1))


def mark_of(folder):
    folder = Path(folder)
    one = _marks(folder.parent).get(folder.name)
    try:
        return one if isinstance(one, dict) and one.get("born") == folder.stat().st_ctime_ns else {}
    except OSError:
        return {}


def same_presentation(projects, deck):
    """The folder of this presentation when it is here already; the one worked on last."""
    found = []
    for name in _marks(projects):
        folder = Path(projects) / name
        if folder.parent == Path(projects) and mark_of(folder).get("id") == deck and (folder / "project.json").is_file():
            found.append(((folder / "project.json").stat().st_mtime, folder))
    return max(found)[1] if found else None


# ----- writing ---------------------------------------------------------------------------------------------
def _stop(stopped):
    if stopped is not None and stopped():
        raise Stopped()


def pack(folder, target, stopped=None):
    """Writes the presentation as one file. An older file with that name stays until the new one is whole."""
    from app import vault
    from app.core import RELEASE
    folder, target = Path(folder), Path(target)
    deck = mark_of(folder).get("id") or uuid.uuid4().hex
    protected = vault.is_protected(folder)
    manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
    files, extra = [], {}
    if not protected:
        def bring(path, _holder):
            """A picture that is still somewhere else on this computer comes along."""
            if inside(path) or inside(path, "audio"):
                return path
            source = Path(path)
            if not source.is_absolute() or source.suffix.lower() not in MEDIA or not source.is_file():
                return path
            if source not in extra:
                digest = hashlib.sha256()
                with source.open("rb") as stream:
                    while piece := stream.read(PIECE):
                        _stop(stopped)
                        digest.update(piece)
                extra[source] = f"media/{digest.hexdigest()}{source.suffix.lower()}"
            return extra[source]
        manifest = repath(manifest, bring)
        text = json.dumps(manifest, ensure_ascii=False)
        for path in sorted(folder.rglob("*")):
            name = path.relative_to(folder).as_posix()
            place = name.split("/")[0]
            if place in PLACES[:3] and path.is_file() and not name.endswith((".tmp", ".lock")) and path.name in text:
                files.append((path, name))           # what was taken off the slides long ago stays behind
        here = {name for _path, name in files}
        files += [(source, name) for source, name in sorted(extra.items(), key=lambda one: one[1])
                  if name not in here and not here.add(name)]
    half = target.with_name(target.name + ".part")
    try:
        with zipfile.ZipFile(half, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.writestr(NOTE, json.dumps({"format": FORMAT, "id": deck, "version": RELEASE}))
            if protected:
                for name, data in vault.locked_files(folder):
                    _stop(stopped)
                    archive.writestr(name, data, zipfile.ZIP_DEFLATED if name == "project.json" else zipfile.ZIP_STORED)
            else:
                archive.writestr("project.json", text)
            for path, name in files:
                about = zipfile.ZipInfo.from_file(path, name, strict_timestamps=False)
                about.compress_type = zipfile.ZIP_DEFLATED if path.suffix.lower() in SMALLER else zipfile.ZIP_STORED
                with path.open("rb") as stream, archive.open(about, "w") as out:
                    while piece := stream.read(PIECE):
                        _stop(stopped)
                        out.write(piece)
        os.replace(half, target)
    finally:
        half.unlink(missing_ok=True)
    _mark(folder, id=deck)
    return target


# ----- reading ---------------------------------------------------------------------------------------------
def _no_number(_word):
    return 0                                     # NaN and Infinity have no place on a slide


def _json(data):
    try:
        return json.loads(data.decode("utf-8"), parse_constant=_no_number)
    except (ValueError, RecursionError):
        raise NotOurs() from None


def _entries(archive):
    """The files in it, each looked at before anything is written."""
    entries, seen, total = [], set(), 0
    if len(archive.infolist()) > MOST_FILES:
        raise NotOurs()
    for one in archive.infolist():
        name, parts = one.filename, one.filename.split("/")
        if one.is_dir():
            continue
        if (one.flag_bits & 1 or one.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or name.casefold() in seen
                or len(name) > 200 or re.search(r'[\\:*?"<>|\x00-\x1f]', name)
                or any(part in ("", ".", "..") or part[-1] in ". " or RESERVED.fullmatch(part) for part in parts)):
            raise NotOurs()
        seen.add(name.casefold())
        if name in ("project.json", "locked.bin") or (len(parts) == 2 and parts[0] in PLACES):
            entries.append(one)                  # anything else is not for this version
            total += one.file_size
    if not {"project.json", NOTE} <= {one.filename for one in archive.infolist()}:
        raise NotOurs()
    return entries, total


def read_note(path):
    """{"format", "id"} of the file. Raises NotOurs or TooNew."""
    try:
        with zipfile.ZipFile(path) as archive:
            about = archive.getinfo(NOTE)
            if about.file_size > 65536:
                raise NotOurs()
            note = _json(archive.read(about))
    except (zipfile.BadZipFile, KeyError, NotImplementedError, RuntimeError, EOFError, zipfile.zlib.error):
        raise NotOurs() from None
    if not isinstance(note, dict) or type(note.get("format")) is not int or not re.fullmatch(r"[0-9a-f]{32}", str(note.get("id"))):
        raise NotOurs()
    if note["format"] > FORMAT:
        raise TooNew()
    return note


def clean(manifest):
    """The presentation without anything that points to a place on this computer or the network, and only when it is one:
    slides that hold objects with a place and a size."""
    def own(path, _holder):
        return path if inside(path) or inside(path, "audio") or not re.search(r"[/\\:]", path) else ""

    def number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e7

    def track(one):
        return isinstance(one, dict) and isinstance(one.get("path"), str) and inside(one["path"], "audio")

    def sound(page):
        for key in ("slide_audio", "music"):
            if page.get(key) is not None and not track(page[key]):
                page.pop(key)
        if "playlist" in page:
            page["playlist"] = [one for one in page["playlist"] or [] if track(one)]

    if not isinstance(manifest, dict):
        raise NotOurs()
    manifest = dict(repath(manifest, own))
    pages = manifest.get("design_pages") or ([manifest["design"]] if manifest.get("design") else [])
    if not isinstance(pages, list) or len(pages) > MOST_SLIDES:
        raise NotOurs()
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("items", []), list):
            raise NotOurs()
        for item in page.get("items", []):
            if (not isinstance(item, dict) or not isinstance(item.get("type"), str)
                    or not all(number(item.get(key, 0)) for key in ("x", "y", "w", "h", "font"))):
                raise NotOurs()
            if item["type"] == "table" and isinstance(item.get("source"), dict) and not item["source"].get("path"):
                item.pop("source")               # the Excel file it followed is on the other computer
        try:
            for state in [page, *(one["page"] for one in page.get("versions") or [])]:
                sound(state)
        except (TypeError, KeyError, AttributeError):
            raise NotOurs() from None
    if "presentation_playlist" in manifest:
        listed = manifest["presentation_playlist"]
        manifest["presentation_playlist"] = [one for one in listed if track(one)] if isinstance(listed, list) else []
    for key in ("slides", "design_files", "design_keys"):
        if not isinstance(manifest.get(key, []), list):
            raise NotOurs()
        if key in manifest:
            manifest[key] = [one for one in manifest[key] if isinstance(one, str) and not re.search(r"[/\\\\:]", one) and one != ".."]
    manifest["name"] = " ".join(str(manifest.get("name") or "").split())[:120]
    return manifest


def unpack(path, projects, stopped=None):
    """Unpacks the file into a hidden place and looks through it. Gives that folder, for settle()."""
    projects = Path(projects)
    read_note(path)
    hold = projects / HOLD / uuid.uuid4().hex
    try:
        with zipfile.ZipFile(path) as archive:
            entries, total = _entries(archive)
            packed = Path(path).stat().st_size
            if total > packed * 200 + 100 * 2 ** 20 or archive.getinfo("project.json").file_size > MOST_TEXT:
                raise NotOurs()
            if total + SPARE > shutil.disk_usage(projects).free:
                raise NoRoom()
            hold.mkdir(parents=True)
            for one in entries:
                target = hold / one.filename
                target.parent.mkdir(exist_ok=True)
                with archive.open(one) as source, open(target, "wb") as out:
                    while piece := source.read(PIECE):
                        _stop(stopped)
                        out.write(piece)
        manifest = _json((hold / "project.json").read_bytes())
        if (hold / "locked.bin").is_file():
            if not isinstance(manifest, dict) or manifest.get("locked") is not True:
                raise NotOurs()
            (hold / "locked").mkdir(exist_ok=True)
            manifest = {"name": " ".join(str(manifest.get("name") or "").split())[:120], "locked": True, "slides": [],
                        "edited_at": time.time(), "count": manifest["count"] if type(manifest.get("count")) is int else 0}
        else:
            manifest = clean(manifest)
            manifest.pop("locked", None)
        (hold / "project.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        _stop(stopped)
        return hold
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zipfile.zlib.error):
        shutil.rmtree(hold, ignore_errors=True)
        raise NotOurs() from None
    except BaseException:
        shutil.rmtree(hold, ignore_errors=True)
        raise


def settle(hold, projects, name, deck, unread=None):
    """Gives what unpack() made its place among the presentations, never one that is taken."""
    hold, projects = Path(hold), Path(projects)
    manifest = json.loads((hold / "project.json").read_text(encoding="utf-8"))
    manifest["name"] = name
    (hold / "project.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(". ")[:80].strip(". ") or "Project"
    if RESERVED.fullmatch(safe):
        safe = "_" + safe
    target, count = projects / safe, 2
    while target.exists():
        target, count = projects / f"{safe}_{count}", count + 1
    hold.rename(target)
    _mark(target, id=deck, **({"unread": True} if (target / "locked.bin").is_file() and unread is not False else {}))
    return target


def opened(folder):
    """A presentation with a password that came in a file could only be looked through now, with its password."""
    from app import vault
    folder = Path(folder)
    if not mark_of(folder).get("unread"):
        return
    manifest = clean(_json((folder / "project.json").read_bytes()))
    vault.before_save(folder)
    from app.core import write_text_atomic
    write_text_atomic(folder / "project.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    vault.sealed(folder)
    _mark(folder, unread=False)


def sweep(projects):
    """At the start: what was being unpacked when Shine Up ended."""
    shutil.rmtree(Path(projects) / HOLD, ignore_errors=True)
