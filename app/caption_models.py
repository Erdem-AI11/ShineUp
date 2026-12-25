"""The files behind the live captions: which ones a choice of languages needs, and fetching them once.

They are large, so they do not come with the app. Each file is checked against its fingerprint before it is used."""
import hashlib
import json
import shutil
import tarfile
import threading
import zipfile
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, QUrl, Signal

from app.core import APP_DIR

SPEECH = "speech"
SPEECH_NAME = "sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11"
SPEECH_FILE = (f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{SPEECH_NAME}.tar.bz2", 475271763,
               "sha256:c6bf5e0df765f9d5b43bc9e0536d4b4b3e7d40bdf5ecf13e45f134c51c05ae3a")
SPEECH_INSIDE = {"encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt"}
SPEECH_UNPACKED = 690_000_000
HEAR = "hear"                                   # what runs the speech models of single languages; "hear-en" is one
HEAR_INSIDE = {"moonshine.dll", "onnxruntime.dll"}
HUB = "https://huggingface.co/{0}/resolve/{1}/{2}"


def home():
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)) / "ShineUp"


def models_folder():
    """Where the files are kept: on another drive if the user chose one. The choice belongs to this computer, so it
    is not among the settings, which follow the account."""
    try:
        chosen = Path((home() / "captions-folder.txt").read_text(encoding="utf-8").strip())
        if chosen.is_absolute() and Path(chosen.anchor).exists():
            return chosen
    except (OSError, ValueError):
        pass
    return home() / "captions"


def keep_in(chosen):
    """From now on in this folder; files already fetched elsewhere stay where they are."""
    if any(chosen.iterdir()) and not (chosen / SPEECH).exists():
        chosen = chosen / "Shine Up captions"     # never loose among someone's own files
    home().mkdir(parents=True, exist_ok=True)
    (home() / "captions-folder.txt").write_text(str(chosen), encoding="utf-8")


def translators():
    """{"tr-en": [(address, size, fingerprint, name)]}, and "hear", "hear-en"… for the speech models of one language."""
    found = {}
    for line in (APP_DIR / "assets" / "caption_models.tsv").read_text(encoding="utf-8").splitlines():
        way, source, version, name, size, mark = line.split("\t")
        found.setdefault(way, []).append(
            (f"{source}/{version}/{name}" if source.startswith("https:") else HUB.format(source, version, name), int(size), mark, name))
    return found


def ways(speak, into):
    """The translators from one language to the other: straight, or by way of English. [] when there is no need, None when there is no way."""
    if not into or into == speak:
        return []
    route = [f"{speak}-{into}"] if "en" in (speak, into) else [f"{speak}-en", f"en-{into}"]
    known = translators()
    return route if all(way in known for way in route) else None


def spoken(speak):
    """Whether captions are offered for this spoken language yet: only those with a model of their own are good enough."""
    return f"{HEAR}-{speak}" in translators()


def speech(speak):
    """What recognises this language: a model of its own, or the one for all of them."""
    own = f"{HEAR}-{speak}"
    return [HEAR, own] if own in translators() else [SPEECH]


def files(pack):
    return [(*SPEECH_FILE, SPEECH_NAME + ".tar.bz2")] if pack == SPEECH else translators()[pack]


def folder(pack):
    return models_folder() / pack


def version(pack):
    return hashlib.sha256("".join(mark for _url, _size, mark, _name in files(pack)).encode()).hexdigest()


def ready(pack):
    try:
        return json.loads((folder(pack) / "ready.json").read_text(encoding="utf-8")).get("version") == version(pack)
    except (OSError, ValueError, AttributeError):
        return False


def missing(speak, into):
    return [pack for pack in [*speech(speak), *(ways(speak, into) or [])] if not ready(pack)]


def size(packs):
    return sum(entry[1] for pack in packs for entry in files(pack))


def fingerprint(kind, length):
    if kind == "git":
        made = hashlib.sha1()
        made.update(f"blob {length}\0".encode())
        return made
    return hashlib.sha256()


class Fetch(QObject):
    """Fetches the packs one file after another. A file that was cut off goes on from where it stopped."""
    progress = Signal(float)
    finished = Signal(str)                      # "" or what went wrong: "disk", "network" or "damaged"
    _unpacked = Signal(str)

    def __init__(self, packs, parent=None):
        super().__init__(parent)
        from PySide6.QtNetwork import QNetworkAccessManager
        self.network = QNetworkAccessManager(self)
        self.todo = [(pack, entry) for pack in packs for entry in files(pack)]
        self.packs, self.total, self.before = list(packs), max(1, size(packs)), 0
        self.reply = self.file = self.sum = None
        self.stopped = False
        self._unpacked.connect(self.unpacked)

    def start(self):
        room = self.total + (SPEECH_UNPACKED if SPEECH in self.packs else 0) + 100_000_000
        try:
            models_folder().mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(models_folder()).free < room:
                self.end("disk")
                return
        except OSError:
            self.end("disk")
            return
        self.next()

    def next(self):
        from PySide6.QtNetwork import QNetworkRequest
        if not self.todo:
            self.end("")
            return
        pack, (address, length, mark, name) = self.todo[0]
        self.path = folder(pack) / name
        kept = self.path.with_name(name + ".part")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.sum, self.got = fingerprint(mark.split(":")[0], length), 0
            if kept.exists() and kept.stat().st_size < length:
                with open(kept, "rb") as old:
                    while piece := old.read(1 << 20):
                        self.sum.update(piece)
                        self.got += len(piece)
            self.file = open(kept, "ab" if self.got else "wb")
        except OSError:
            self.end("disk")
            return
        request = QNetworkRequest(QUrl(address))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(30000)
        if self.got:
            request.setRawHeader(b"Range", f"bytes={self.got}-".encode())
        self.reply = self.network.get(request)
        self.reply.setReadBufferSize(8 << 20)
        self.reply.readyRead.connect(self.read)
        self.reply.finished.connect(self.arrived)

    def read(self):
        from PySide6.QtNetwork import QNetworkRequest
        if self.reply is None or self.file is None:
            return
        status = self.reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status not in (200, 206):
            return
        length, mark = self.todo[0][1][1:3]
        try:
            if status == 200 and self.got and not getattr(self.reply, "_whole", False):
                self.file.seek(0)               # the server sends the whole file again
                self.file.truncate()
                self.sum, self.got = fingerprint(mark.split(":")[0], length), 0
            self.reply._whole = True
            data = bytes(self.reply.readAll())
            self.file.write(data)
        except OSError:
            self.end("disk")
            return
        self.sum.update(data)
        self.got += len(data)
        if self.got > length:
            self.end("damaged")
            return
        self.progress.emit(min(1.0, (self.before + self.got) / self.total))

    def arrived(self):
        from PySide6.QtNetwork import QNetworkReply
        reply = self.reply
        if reply is None:
            return
        self.read()
        if self.reply is None:
            return
        self.reply = None
        reply.deleteLater()
        self.file.close()
        self.file = None
        pack, (_address, length, mark, name) = self.todo[0]
        kept = self.path.with_name(name + ".part")
        if reply.error() != QNetworkReply.NetworkError.NoError or self.got < length:
            self.end("network")                 # what came stays, the next try goes on from there
            return
        if self.sum.hexdigest() != mark.split(":")[1]:
            kept.unlink(missing_ok=True)
            self.end("damaged")
            return
        self.before += length
        self.todo.pop(0)
        last = not any(other == pack for other, _entry in self.todo)

        def put_away():
            try:
                kept.replace(self.path)
                if name.endswith((".tar.bz2", ".whl")):
                    unpack(self.path)
                if last:
                    (folder(pack) / "ready.json").write_text(json.dumps({"version": version(pack)}), encoding="utf-8")
                problem = ""
            except (OSError, tarfile.TarError, zipfile.BadZipFile, EOFError):
                problem = "disk"
            try:
                self._unpacked.emit(problem)
            except RuntimeError:                # the app is closing
                pass
        threading.Thread(target=put_away, name="shineup-unpack", daemon=True).start()

    def unpacked(self, problem):
        if self.stopped:
            return
        if problem:
            self.end(problem)
        else:
            self.next()

    def cancel(self):
        """Stops without a word; what has come is kept for the next time."""
        self.stopped = True
        self.release()

    def release(self):
        reply, self.reply = self.reply, None
        if reply is not None:
            reply.abort()
            reply.deleteLater()
        if self.file is not None:
            self.file.close()
            self.file = None

    def end(self, problem):
        self.release()
        if problem == "damaged" and self.todo:
            try:
                self.path.with_name(self.path.name + ".part").unlink(missing_ok=True)
            except OSError:
                pass
        if not self.stopped:
            self.stopped = True
            self.finished.emit(problem)


def unpack(archive):
    """Only the files that are needed, straight beside the archive, whatever paths it names; then the archive goes."""
    if archive.suffix == ".whl":
        with zipfile.ZipFile(archive) as inside:
            for name in HEAR_INSIDE:
                with inside.open(f"moonshine_voice/{name}") as source, open(archive.with_name(name), "wb") as target:
                    shutil.copyfileobj(source, target, 1 << 20)
        archive.unlink()
        return
    found = set()
    with tarfile.open(archive, "r:bz2") as inside:
        for member in inside:
            name = Path(member.name).name
            if member.isfile() and name in SPEECH_INSIDE:
                with inside.extractfile(member) as source, open(archive.with_name(name), "wb") as target:
                    shutil.copyfileobj(source, target, 1 << 20)
                found.add(name)
    if found != SPEECH_INSIDE:
        raise tarfile.TarError("files are missing")
    archive.unlink()
