"""Earlier versions of a whole presentation. Every save leaves one in the presentation's folder:

    versions/<when>-<slides>-<content>.gz   which slides it had, in order, and its music
    versions/parts/<content>.gz             a slide, or a long text inside one (a picture), kept once however often it is used

A slide that did not change between two saves is the same part, so a version costs little more than what was changed.
Videos, music and 3D models stay in the presentation's media folder under names made of their content; nobody removes them there."""
import gzip
import hashlib
import json
import os
import time
from pathlib import Path

FOLDER, PARTS = "versions", "parts"
LONG = 2000                                      # letters: from here a text is a part of its own
NEWEST, MOST = 10, 60                            # always kept; and how many at the very most
ROOM = 150 * 1024 * 1024                         # what the versions of one presentation may take on the disk
HOUR, DAY = 3600, 86400


class Version:
    def __init__(self, path):
        when, count, content = path.stem.split("-")
        self.path, self.at, self.count, self.content = path, int(when) / 1000, int(count), content


def versions(folder):
    """Newest first."""
    found = []
    for path in (Path(folder) / FOLDER).glob("*-*-*.gz"):
        try:
            found.append(Version(path))
        except ValueError:
            continue
    return sorted(found, key=lambda one: one.path.name, reverse=True)


def _write(path, data):
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    half = path.with_name(path.name + ".tmp")
    with open(half, "wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=5, mtime=0) as out:
        out.write(data)
    os.replace(half, path)


def _text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8", "surrogatepass")


def keep(folder, manifest, at=None):
    """Keeps the slides of this project.json as a version. The new Version, or None when it is the newest one already."""
    pages = manifest.get("design_pages")
    if not pages:
        return None
    folder = Path(folder) / FOLDER
    used = {}                                    # part -> what it holds, only where it still has to be written

    def part(data):
        name = hashlib.sha256(data).hexdigest()[:32]
        if name not in used:
            used[name] = True
            _write(folder / PARTS / f"{name}.gz", data)
        return name

    def shorter(value):
        if isinstance(value, str) and len(value) > LONG:
            return {"$part": part(value.encode("utf-8", "surrogatepass"))}
        if isinstance(value, dict):
            return {key: shorter(one) for key, one in value.items()}
        if isinstance(value, (list, tuple)):
            return [shorter(one) for one in value]
        return value
    listed = [part(_text(shorter(page))) for page in pages]
    data = _text({"pages": listed, "parts": sorted(used), "playlist": manifest.get("presentation_playlist") or []})
    content = hashlib.sha256(data).hexdigest()[:16]
    there = versions(folder.parent)
    if there and there[0].content == content:
        return None
    stamp = round((time.time() if at is None else at) * 1000)
    if there:
        stamp = max(stamp, round(there[0].at * 1000) + 1)       # the clock was set back: the order still holds
    path = folder / f"{stamp:014d}-{len(pages)}-{content}.gz"
    _write(path, data)
    return Version(path)


def _read(path):
    with gzip.open(path, "rb") as stream:
        return stream.read()


def load(version):
    """{"design_pages", "presentation_playlist"} as project.json had them. ValueError when a part of it is gone or damaged."""
    parts = version.path.parent / PARTS

    def read(name):
        if not (isinstance(name, str) and name.isalnum()):
            raise ValueError(name)
        return _read(parts / f"{name}.gz").decode("utf-8", "surrogatepass")

    def whole(value):
        if isinstance(value, dict):
            return read(value["$part"]) if set(value) == {"$part"} else {key: whole(one) for key, one in value.items()}
        return [whole(one) for one in value] if isinstance(value, list) else value
    try:
        about = json.loads(_read(version.path))
        return {"design_pages": [whole(json.loads(read(name))) for name in about["pages"]], "presentation_playlist": about["playlist"]}
    except (OSError, EOFError, KeyError, TypeError, ValueError) as problem:
        raise ValueError(str(problem)) from problem


def chosen(found, now):
    """Which of these (newest first) stay: the newest ones, then one for each hour of the last day, each day of the last
    month and each week before it."""
    kept, seen = [], set()
    for number, one in enumerate(found):
        age = now - one.at
        span = HOUR if age < DAY else DAY if age < 30 * DAY else 7 * DAY
        slot = span, int(one.at // span)
        if number < NEWEST or slot not in seen:
            kept.append(one)
        seen.add(slot)
    return kept[:MOST]


def thin(folder, now=None):
    """Takes away the versions nobody will miss, and the parts only they used."""
    found = versions(folder)
    kept = chosen(found, time.time() if now is None else now)
    parts = Path(folder) / FOLDER / PARTS
    sizes = {}
    if parts.is_dir():
        with os.scandir(parts) as entries:
            sizes = {entry.name: entry.stat().st_size for entry in entries}
    if len(kept) == len(found) and sum(sizes.values()) <= ROOM:
        return
    used, room, stay = set(), 0, []
    for one in kept:
        try:
            mine = {f"{name}.gz" for name in json.loads(_read(one.path))["parts"]}
        except (OSError, EOFError, KeyError, TypeError, ValueError):
            continue                             # unreadable: it goes
        room += sum(sizes.get(name, 0) for name in mine - used)
        if stay and room > ROOM:
            break
        used |= mine
        stay.append(one)
    for one in found:
        if one not in stay:
            one.path.unlink(missing_ok=True)
    for name in sizes:
        if name not in used:
            (parts / name).unlink(missing_ok=True)


def saved(folder, before, now):
    """After a save: `before` is the project.json that was there, `now` the new one. A presentation from before there were
    versions keeps the state it had as its first. Trouble here never spoils a save."""
    try:
        if before.get("design_pages") and not versions(folder):
            keep(folder, before, before.get("edited_at") or time.time() - 1)
        if keep(folder, now) is not None:
            thin(folder)
    except (OSError, ValueError, TypeError):
        pass
