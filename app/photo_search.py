"""Photos from the internet: searching them, their small pictures, and fetching the chosen one.

The search goes through Shine Up's own server, which asks Pixabay (free photos, always with its filter for all ages)
with the key kept there. The key below is the project's publishable one, meant to be public."""
import json

from PySide6.QtCore import QByteArray, QObject, QSaveFile, QUrl, Signal
from PySide6.QtGui import QImage
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from app import core
from app.feedback import FEEDBACK_KEY

API = "https://fiykzrspqpibppsijkvk.supabase.co/functions/v1/photos"
HOME = "https://pixabay.com/"
MIME = "application/x-shineup-photo"
SMALL_LIMIT, LARGE_LIMIT = 2_000_000, 25_000_000


def folder():
    return core.MEDIA_DIR.parent / "photos"


def trusted(address):
    """Only Pixabay's own addresses are ever opened, whatever an answer says."""
    url = QUrl(str(address or ""))
    return url.scheme() == "https" and (url.host() == "pixabay.com" or url.host().endswith(".pixabay.com"))


def read_answer(data):
    """(photos, more) from the server's answer; entries that make no sense are left out."""
    found, photos = json.loads(data), []
    for one in found.get("photos") or []:
        try:
            photo = {"id": int(one["id"]), "by": str(one.get("by") or "")[:80], "tags": str(one.get("tags") or "")[:200],
                     "w": max(1, int(one["w"])), "h": max(1, int(one["h"])),
                     **{key: str(one.get(key) or "") for key in ("page", "tiny", "small", "large")}}
        except (KeyError, TypeError, ValueError):
            continue
        if trusted(photo["small"]) and trusted(photo["large"]):
            photo["page"] = photo["page"] if trusted(photo["page"]) else HOME
            photos.append(photo)
    return photos, bool(found.get("more"))


class PhotoSource(QObject):
    """One search at a time; an answer to an older one is dropped."""
    found = Signal(list, bool, int)          # photos, whether there are more, which page
    failed = Signal(str)                     # "offline" or "busy"
    small = Signal(int, QImage)
    fetched = Signal(int, str)               # the chosen photo's file, "" when it could not be fetched

    def __init__(self, parent=None, api=API):
        super().__init__(parent)
        self.api, self.network = api, QNetworkAccessManager(self)
        self.asking, self.small_ones, self.large_ones = None, {}, {}

    def request(self, address, seconds):
        request = QNetworkRequest(QUrl(address))
        request.setHeader(QNetworkRequest.KnownHeaders.UserAgentHeader, "ShineUp-Photos")
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(seconds * 1000)
        return request

    def search(self, text, language, page=1):
        self.stop_search()
        request = self.request(self.api, 15)
        request.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        request.setRawHeader(b"apikey", FEEDBACK_KEY.encode())
        reply = self.asking = self.network.post(request, QByteArray(json.dumps({"q": text, "lang": language, "page": page}).encode("utf-8")))

        def done():
            reply.deleteLater()
            if reply is not self.asking:
                return
            self.asking = None
            if reply.error() != QNetworkReply.NetworkError.NoError:
                # An answer with a status came from the server; without one, nobody was reached.
                status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
                self.failed.emit("busy" if status else "offline")
                return
            try:
                photos, more = read_answer(bytes(reply.readAll()))
            except (ValueError, AttributeError):
                self.failed.emit("busy")
                return
            self.found.emit(photos, more, page)
        reply.finished.connect(done)

    def stop_search(self):
        reply, self.asking = self.asking, None
        if reply is not None:
            reply.abort()

    def _get(self, address, seconds, limit, done):
        """Fetches a picture; done(bytes), b"" when it failed or was too large."""
        reply = self.network.get(self.request(address, seconds))
        reply.downloadProgress.connect(lambda got, whole: reply.abort() if max(got, whole) > limit else None)

        def finished():
            reply.deleteLater()
            fine = reply.error() == QNetworkReply.NetworkError.NoError
            done(bytes(reply.readAll()) if fine else b"")
        reply.finished.connect(finished)
        return reply

    def want_small(self, photo):
        number = photo["id"]
        if number in self.small_ones:
            return

        def done(data, last=False):
            image = QImage.fromData(data) if data else QImage()
            if image.isNull() and not last and number in self.small_ones and trusted(photo["tiny"]):
                # The better small picture's address lives a day only; the smallest one's does not end.
                self.small_ones[number] = self._get(photo["tiny"], 20, SMALL_LIMIT, lambda more: done(more, True))
                return
            self.small_ones.pop(number, None)
            self.small.emit(number, image)
        self.small_ones[number] = self._get(photo["small"], 20, SMALL_LIMIT, done)

    def forget_small(self):
        replies, self.small_ones = self.small_ones, {}
        for reply in replies.values():
            reply.abort()

    def fetch(self, photo):
        """The photo as a file of Shine Up's own, fetched once."""
        number = photo["id"]
        if number in self.large_ones:
            return
        ready = next((path for path in (folder() / f"pixabay-{number}{end}" for end in (".jpg", ".png")) if path.is_file()), None)
        if ready is not None:
            self.fetched.emit(number, str(ready))
            return

        def done(data):
            self.large_ones.pop(number, None)
            self.fetched.emit(number, self.keep(number, data))
        self.large_ones[number] = self._get(photo["large"], 60, LARGE_LIMIT, done)

    @staticmethod
    def keep(number, data):
        if not data or QImage.fromData(data).isNull():
            return ""
        path = folder() / f"pixabay-{number}{'.png' if data.startswith(b'PNG', 1) else '.jpg'}"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return ""
        file = QSaveFile(str(path))                    # whole or not at all
        if not file.open(QSaveFile.OpenModeFlag.WriteOnly) or file.write(data) != len(data) or not file.commit():
            return ""
        return str(path)
