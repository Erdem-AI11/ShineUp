"""Takes the background out of a picture, on this computer: which pixels belong to the thing in front is found by
the ormbg model through ONNX Runtime, the same library the live captions run on.

A cut-out picture is an item with its pixels inside ("poster") and what it was before under "uncut"."""
import ctypes
import hashlib
import os
import threading
from ctypes import POINTER, byref, c_char_p, c_int, c_int64, c_size_t, c_uint32, c_void_p, c_wchar_p

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt, Signal
from PySide6.QtGui import QImage, QPixmap

PACKS = ["hear", "cut"]                         # the library, the model (app/caption_models.py)
SIDE = 1024                                     # what the model looks at
LARGEST = 2400                                  # the longer side of a cut-out picture; it is kept inside the presentation
KEPT = ("path", "poster", "media_name", "image_colors")


def missing():
    from app.caption_models import ready
    return [pack for pack in PACKS if not ready(pack)]


class Model:
    """ONNX Runtime by its C interface; the numbers are the places of the functions in its table, which never change."""
    STATUS_TEXT, ENV, SESSION, RUN, OPTIONS, THREADS = 2, 3, 7, 9, 10, 24
    NO_ARENA, TENSOR, DATA, CPU = 19, 49, 51, 69
    FREE_ENV, FREE_STATUS, FREE_MEMORY, FREE_SESSION, FREE_VALUE, FREE_OPTIONS = 92, 93, 94, 95, 96, 100
    VERSION, FLOAT = 17, 1

    def __init__(self, library, model):
        class Base(ctypes.Structure):
            _fields_ = [("api", ctypes.CFUNCTYPE(c_void_p, c_uint32)), ("version", c_void_p)]
        self.lib = ctypes.CDLL(str(library))
        self.lib.OrtGetApiBase.restype = POINTER(Base)
        table = self.lib.OrtGetApiBase().contents.api(self.VERSION)
        if not table:
            raise RuntimeError("ONNX Runtime is too old")
        self.table = ctypes.cast(table, POINTER(c_void_p))
        self.env, self.session, self.memory = c_void_p(), c_void_p(), c_void_p()
        options = c_void_p()
        self.call(self.ENV, c_int(3), c_char_p(b"shineup"), byref(self.env))
        self.call(self.OPTIONS, byref(options))
        try:
            self.call(self.THREADS, options, c_int(max(1, min(4, (os.cpu_count() or 2) // 2))))
            self.call(self.NO_ARENA, options)   # what it needed is given back at once
            self.call(self.SESSION, self.env, c_wchar_p(str(model)), options, byref(self.session))
        finally:
            self.free(self.FREE_OPTIONS, options)
        self.call(self.CPU, c_int(0), c_int(0), byref(self.memory))

    def call(self, place, *given):
        status = ctypes.CFUNCTYPE(c_void_p, *[type(one) if not hasattr(one, "_obj") else c_void_p for one in given])(
            self.table[place])(*given)
        if status:
            words = ctypes.CFUNCTYPE(c_char_p, c_void_p)(self.table[self.STATUS_TEXT])(status).decode("utf-8", "replace")
            self.free(self.FREE_STATUS, c_void_p(status))
            raise RuntimeError(words)

    def free(self, place, what):
        if what:
            ctypes.CFUNCTYPE(None, c_void_p)(self.table[place])(what)

    def run(self, picture):
        """`picture` is a float32 array (1, 3, SIDE, SIDE) from 0 to 1; gives (SIDE, SIDE) from 0 to 1."""
        import numpy as np
        picture = np.ascontiguousarray(picture, np.float32)
        shape, given, got = (c_int64 * 4)(*picture.shape), c_void_p(), c_void_p()
        self.call(self.TENSOR, self.memory, c_void_p(picture.ctypes.data), c_size_t(picture.nbytes),
                  ctypes.cast(shape, c_void_p), c_size_t(4), c_int(self.FLOAT), byref(given))
        try:
            self.call(self.RUN, self.session, c_void_p(), ctypes.cast((c_char_p * 1)(b"pixel_values"), c_void_p),
                      ctypes.cast((c_void_p * 1)(given.value), c_void_p), c_size_t(1),
                      ctypes.cast((c_char_p * 1)(b"alphas"), c_void_p), c_size_t(1), byref(got))
            data = c_void_p()
            self.call(self.DATA, got, byref(data))
            found = np.ctypeslib.as_array(ctypes.cast(data, POINTER(ctypes.c_float)), (SIDE, SIDE)).copy()
        finally:
            self.free(self.FREE_VALUE, given)
            self.free(self.FREE_VALUE, got)
        return found

    def close(self):
        for place, what in ((self.FREE_SESSION, self.session), (self.FREE_MEMORY, self.memory), (self.FREE_ENV, self.env)):
            self.free(place, what)
            what.value = None


def array(image, layout, depth):
    import numpy as np
    image = image.convertToFormat(layout)
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine())
    return rows[:, :image.width() * depth].reshape(image.height(), image.width(), depth).copy()


def picture(values, layout):
    import numpy as np
    values = np.ascontiguousarray(values)
    return QImage(values.data, values.shape[1], values.shape[0], values.strides[0], layout).copy()


def spread(marked):
    """The marked places and their neighbours."""
    grown = marked.copy()
    grown[1:] |= marked[:-1]
    grown[:-1] |= marked[1:]
    grown[:, 1:] |= marked[:, :-1]
    grown[:, :-1] |= marked[:, 1:]
    return grown


def solid(mask):
    """A thing must not be seen through: where the model is only half sure inside it, it is made whole. What is reached
    from the picture's border is outside; true holes, as within a bent arm, are places the model is sure of. The edge
    stays soft, and is drawn in a little so that no rim of the background comes along."""
    import numpy as np
    step = 4
    open_ = mask.reshape(SIDE // step, step, SIDE // step, step).min(axis=(1, 3)) < .5
    outside = np.zeros_like(open_)
    outside[[0, -1]], outside[:, [0, -1]] = open_[[0, -1]], open_[:, [0, -1]]
    while True:
        grown = spread(outside) & open_
        if (grown == outside).all():
            break
        outside = grown
    near = spread(spread(outside)).repeat(step, 0).repeat(step, 1)
    return np.where(~near & (mask > .04), 1, np.clip((mask - .3) / .55, 0, 1)).astype(np.float32)


def look(image, model):
    """The mask of a picture, as large as the picture: a grey QImage, white where the thing in front is."""
    import numpy as np
    small = image.scaled(SIDE, SIDE, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    seen = array(small, QImage.Format.Format_RGB888, 3).astype(np.float32).transpose(2, 0, 1)[None] / 255
    mask = picture((solid(model.run(seen)) * 255).round().astype(np.uint8), QImage.Format.Format_Grayscale8)
    return mask.scaled(image.size(), Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_Grayscale8)


def blurred(values, reach):
    """The mean of each value's neighbours up to `reach` away."""
    import numpy as np
    for axis in (0, 1):
        pad = [(0, 0)] * values.ndim
        pad[axis] = (reach + 1, reach)
        total = np.cumsum(np.pad(values, pad, mode="edge"), axis=axis, dtype=np.float32 if values.shape[axis] < 200 else np.float64)
        size = 2 * reach + 1
        values = ((np.take(total, range(size, total.shape[axis]), axis) - np.take(total, range(total.shape[axis] - size), axis))
                  / size).astype(np.float32)
    return values


def cleaned(image, mask):
    """The picture's colours without the old background shining through at the edge: there, those of the thing itself."""
    import numpy as np
    colours, alpha = array(image, QImage.Format.Format_RGB888, 3), array(mask, QImage.Format.Format_Grayscale8, 1)
    edge = (alpha[..., 0] > 0) & (alpha[..., 0] < 250)
    rows, columns = np.nonzero(edge)
    if not len(rows):
        return picture(colours, QImage.Format.Format_RGB888)
    reach = max(2, round(max(image.width(), image.height()) / 250))
    top, left = max(0, rows.min() - 2 * reach), max(0, columns.min() - 2 * reach)
    part = np.s_[top:rows.max() + 2 * reach + 1, left:columns.max() + 2 * reach + 1]
    sure = (blurred((alpha[part] >= 250).astype(np.float32), max(1, reach // 3)) > .95).astype(np.float32)   # not its very rim
    weight = blurred(sure, reach)
    inside = blurred(colours[part] * sure, reach) / np.maximum(weight, 1e-4)
    use = edge[part][..., None] & (weight > .01)
    share = (1 - alpha[part].astype(np.float32) / 255) ** .35         # the more it is background, the less it is believed
    colours[part] = np.where(use, colours[part] * (1 - share) + inside * share, colours[part]).round().astype(np.uint8)
    return picture(colours, QImage.Format.Format_RGB888)


def cut(image, mask):
    """The picture with everything the mask leaves out made clear; what was clear before stays clear."""
    result = cleaned(image, mask).convertToFormat(QImage.Format.Format_ARGB32)
    alpha = mask
    if image.hasAlphaChannel():
        import numpy as np
        both = array(mask, QImage.Format.Format_Grayscale8, 1).astype(np.uint16) * array(image, QImage.Format.Format_Alpha8, 1)
        alpha = picture((both // 255).astype(np.uint8)[..., 0], QImage.Format.Format_Grayscale8)
    result.setAlphaChannel(alpha)
    return result


# ---- the item on the slide ---------------------------------------------------------------------------
def original(item):
    """The picture as it was before anything was cut out of it, not larger than what is kept."""
    held = item.get("uncut") or item
    image = QImage()
    if held.get("poster"):
        image.loadFromData(QByteArray.fromBase64(held["poster"].encode("ascii")))
    else:
        from PySide6.QtGui import QImageReader
        reader = QImageReader(str(held.get("path", "")))
        reader.setAutoTransform(False)          # as it is on the slide
        image = reader.read()
    if max(image.width(), image.height()) > LARGEST:
        image = image.scaled(LARGEST, LARGEST, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return image


def png(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def put(item, image, cache=None):
    """The item shows the cut-out picture from now on, in the same place and with the same crop."""
    import base64
    data = png(image)
    held = item.get("uncut") or {key: item[key] for key in KEPT if key in item}
    for key in KEPT:
        item.pop(key, None)
    item.update(path="cutout-" + hashlib.sha256(data).hexdigest(), poster=base64.b64encode(data).decode("ascii"), uncut=held)
    if cache is not None:
        cache[item["path"]] = QPixmap.fromImage(image)


def back(item):
    """The picture with its background again."""
    held = item.pop("uncut", None)
    if held:
        for key in KEPT:
            item.pop(key, None)
        item.update(held)


class Finder(QObject):
    """Finds the mask on a thread of its own: `found(QImage or None)`."""
    found = Signal(object)

    def start(self, image):
        def work():
            try:
                from app.caption_engines import runtime
                from app.caption_models import folder, files
                model = Model(runtime(folder(PACKS[0])), folder(PACKS[1]) / files(PACKS[1])[0][3])
                try:
                    mask = look(image, model)
                finally:
                    model.close()
            except Exception:                   # a damaged file, not enough memory: the window says so
                import traceback
                traceback.print_exc()
                mask = None
            try:
                self.found.emit(mask)
            except RuntimeError:                # the window is gone
                pass
        threading.Thread(target=work, name="shineup-cutout", daemon=True).start()
