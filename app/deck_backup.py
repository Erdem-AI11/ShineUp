"""Every presentation once more in a folder the person chose, such as one on a USB stick: each as its own .shineup file, so
any of them opens with a double click. Only what changed is written again, and nothing in that folder is ever removed."""
import json
import os
import threading
import uuid
from pathlib import Path

from app import core, deck_file, vault

NOTE = "shineup_backup.json"                     # in the folder: which one it is, however Windows calls the stick today
INSIDE = "Shine Up"
_one = threading.Lock()


def _store():
    return Path(core.USER_DATA_DIR) / "backup.json"


def _kept():
    try:
        kept = json.loads(_store().read_text(encoding="utf-8"))
        return kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        return {}


def _ident(place):
    try:
        return str(json.loads((Path(place) / NOTE).read_text(encoding="utf-8"))["id"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def prepare(chosen):
    """(folder, its id) for the backup inside the folder that was chosen."""
    place = Path(chosen)
    if place.name != INSIDE and not _ident(place):
        place = place / INSIDE
    place.mkdir(parents=True, exist_ok=True)
    ident = _ident(place)
    if not ident:
        ident = uuid.uuid4().hex
        core.write_text_atomic(place / NOTE, json.dumps({"id": ident}))
    return place, ident


def _sticks():
    """The letters of the sticks that are plugged in."""
    import ctypes
    drives = ctypes.windll.kernel32.GetLogicalDrives()
    for number in range(2, 26):
        root = f"{chr(65 + number)}:\\"
        if drives >> number & 1 and ctypes.windll.kernel32.GetDriveTypeW(root) == 2:
            yield Path(root)


def find(place, ident):
    """Where that folder is now: a stick may come with another letter. None when it is not here."""
    if not place or not ident:
        return None
    place = Path(place)
    if _ident(place) == ident:
        return place
    try:
        for root in _sticks():
            if _ident(root / place.relative_to(place.anchor)) == ident:
                return root / place.relative_to(place.anchor)
    except (AttributeError, OSError, ValueError):
        pass
    return None


def _state(folder):
    """What tells that a presentation was changed, and that it is the same one."""
    return [folder.stat().st_ctime_ns, *(one.stat().st_mtime_ns if (one := folder / name).is_file() else 0
                                         for name in ("project.json", "locked.bin"))]


def _file_for(place, folder, taken):
    """Its own file there. One that another computer put there is left alone."""
    deck, number = deck_file.mark_of(folder).get("id"), 1
    while True:
        path = place / (folder.name + (f" ({number})" if number > 1 else "") + deck_file.SUFFIX)
        number += 1
        if path.name.casefold() in taken:
            continue
        if not path.exists():
            return path
        try:
            if deck and deck_file.read_note(path)["id"] == deck:
                return path
        except (OSError, ValueError):
            continue


def run(projects, place, ident, stopped=None):
    """Writes what changed since the last time. (how many are safe there now, how many could not be written)"""
    projects, place = Path(projects), Path(place)
    with _one:
        done = _kept().get(ident) or {}
        safe, failed = 0, 0
        for folder in sorted(projects.iterdir()):
            if folder.name.startswith(".") or not (folder / "project.json").is_file():
                continue
            if stopped is not None and stopped():
                break
            known = done.get(folder.name) or {}
            new = None
            try:
                state = _state(folder)
                if known.get("state") == state and (place / known["file"]).is_file():
                    safe += 1
                    continue
                if (folder / vault.PENDING).is_file():
                    continue                     # being saved right now: the next time
                same = known.get("state", [0])[0] == state[0]
                path = place / known["file"] if same else _file_for(place, folder, {one["file"].casefold() for one in done.values()})
                new = path.with_name(path.name + ".new")
                deck_file.pack(folder, new, stopped)
                if _state(folder) != state or (folder / vault.PENDING).is_file():
                    continue                     # saved meanwhile
                os.replace(new, path)
                done[folder.name] = {"state": state, "file": path.name}
                safe += 1
                core.write_text_atomic(_store(), json.dumps({**_kept(), ident: done}, ensure_ascii=False))
            except deck_file.Stopped:
                break
            except (OSError, ValueError, KeyError):
                failed += 1                      # damaged, or the stick was taken out; what is there already stays
            finally:
                if new is not None:
                    try:
                        new.unlink(missing_ok=True)
                    except OSError:
                        pass
        return safe, failed


def restore(place, projects, names, stopped=None):
    """Brings the presentations of a backup that are not here. (how many came, how many could not be read)"""
    place, projects = Path(place), Path(projects)
    if not any(place.glob("*" + deck_file.SUFFIX)) and (place / INSIDE).is_dir():
        place = place / INSIDE
    came, failed, names = 0, 0, set(names)
    for path in sorted(place.glob("*" + deck_file.SUFFIX)):
        try:
            deck = deck_file.read_note(path)["id"]
            if deck_file.same_presentation(projects, deck) is not None:
                continue
            hold = deck_file.unpack(path, projects, stopped)
            name = json.loads((hold / "project.json").read_text(encoding="utf-8")).get("name") or path.stem
            free, number = name, 2
            while free.casefold() in names:
                free, number = f"{name} ({number})", number + 1
            names.add(free.casefold())
            deck_file.settle(hold, projects, free, deck)
            came += 1
        except deck_file.Stopped:
            break
        except (OSError, ValueError):
            failed += 1
    return came, failed
