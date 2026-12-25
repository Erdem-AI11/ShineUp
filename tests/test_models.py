"""3D models: reading the files, drawing them, and the object on the slide.
Drawing needs Direct3D; without it those checks are skipped. Run: python tests/test_models.py, or pytest."""
import base64
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402
from PySide6.QtCore import QBuffer, QIODevice, QSize  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from app import model_file, models  # noqa: E402
from app.model_file import Material, ModelError, Part, fitted, pack, read  # noqa: E402


def box(colours=None):
    """A cube with six faces; its front (+Z) can carry a picture."""
    places, normals, marks, order = [], [], [], []
    for axis in range(3):
        for sign in (1, -1):
            n = np.zeros(3)
            n[axis] = sign
            t = np.roll(n, 1)
            b = np.cross(n, t)
            k = len(places)
            for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                places.append(n + x * t + y * b)
                normals.append(n)
                marks.append(((x + 1) / 2, (1 - y) / 2))
            order += [k, k + 1, k + 2, k, k + 2, k + 3]
    return np.concatenate([places, normals, marks, np.ones((24, 3))], 1).astype(np.float32), np.array(order, np.uint32)


def cube(**look):
    material = Material()
    for name, value in look.items():
        setattr(material, name, value)
    vertices, order = box()
    return fitted([Part(material, vertices, order)], [])


def refused(path):
    try:
        read(path)
    except ModelError as error:
        return error.kind
    return None


def test_a_packed_model_reads_back_the_same():
    image = QImage(8, 8, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    model = cube(metal=.5, rough=.25, both=True, alpha="MASK", cutoff=.3, maps={"colour": (0, (.5, 0, 2, 1, 0))})
    model.pictures = [bytes(buffer.data())]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "küp.glb"
        path.write_bytes(pack(model))
        back = read(path)
    one = back.parts[0].material
    assert back.triangles == 12 and np.allclose(back.parts[0].vertices, model.parts[0].vertices, atol=1e-5)
    assert (one.metal, one.rough, one.both, one.alpha, one.cutoff) == (.5, .25, True, "MASK", .3)
    assert one.maps["colour"] == (0, (.5, 0, 2, 1, 0)) and back.pictures == model.pictures
    assert max(np.linalg.norm(back.parts[0].vertices[:, :3], axis=1)) < 1.0001


def test_nodes_move_turn_and_mirror_what_hangs_on_them():
    model = cube()
    data = pack(model)
    size = struct.unpack_from("<I", data, 12)[0]
    doc, rest = json.loads(data[20:20 + size]), data[20 + size:]
    doc["nodes"] = [{"children": [1, 2]}, {"mesh": 0, "scale": [-1, 1, 1]}, {"mesh": 0, "translation": [10, 0, 0], "children": [0]}]
    words = json.dumps(doc).encode()
    words += b" " * (-len(words) % 4)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "two.glb"
        path.write_bytes(struct.pack("<4sII", b"glTF", 2, 20 + len(words) + len(rest)) + struct.pack("<II", len(words), 0x4E4F534A) + words + rest)
        back = read(path)
    part = back.parts[0]
    assert back.triangles == 24 and back.size[0] > 5 * back.size[1]
    corner = part.vertices[part.order, :3].reshape(-1, 3, 3)
    face = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    assert (np.einsum("ij,ij->i", face, part.vertices[part.order[::3], 3:6]) > 0).all()     # mirrored ones too face outwards


def test_stl_and_obj():
    vertices, order = box()
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        corners = vertices[order, :3].reshape(-1, 9)
        (folder / "a.stl").write_bytes(b"\0" * 80 + struct.pack("<I", 12) + b"".join(
            struct.pack("<12fH", 0, 0, 0, *row, 0) for row in corners))
        words = "solid a\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join("vertex %f %f %f\n" % tuple(p) for p in row.reshape(3, 3))
                                      + "endloop\nendfacet\n" for row in corners) + "endsolid\n"
        (folder / "b.stl").write_text(words)
        for name in ("a.stl", "b.stl"):
            model = read(folder / name)
            assert model.triangles == 12
            assert np.allclose(np.abs(model.parts[0].vertices[:, 3:6]).max(1), 1)       # a cube's corners stay sharp
        (folder / "c.obj").write_text("mtllib c.mtl\nv 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nusemtl m\nf 1 2 3 4\nf -4 -3 -2\n")
        (folder / "c.mtl").write_text("newmtl m\nKd 1 0 0\nd 0.5\nmap_Kd ../../secret.png\n")
        model = read(folder / "c.obj")
        assert model.triangles == 3 and model.parts[0].material.alpha == "BLEND" and not model.pictures


def test_damaged_and_odd_files_are_refused_with_a_reason():
    good = pack(cube())
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "x.glb"
        for data, kind in ((b"", "damaged"), (b"hello", "damaged"), (good[:len(good) // 2], "damaged"), (b"{}", "empty"),
                           (json.dumps({"extensionsRequired": ["KHR_draco_mesh_compression"]}).encode(), "packed")):
            path.write_bytes(data)
            assert refused(path) == kind, (data[:20], refused(path))
        generator = np.random.default_rng(3)
        for _ in range(150):                # whatever is in it: an answer, never a crash
            data = bytearray(good)
            for at in generator.integers(12, len(data), 6):
                data[at] = generator.integers(256)
            path.write_bytes(bytes(data))
            refused(path)
        (Path(folder) / "y.stl").write_bytes(b"\0" * 80 + struct.pack("<I", 0))
        assert refused(Path(folder) / "y.stl") == "empty"
        kept, model_file.MAX_BYTES = model_file.MAX_BYTES, 10
        path.write_bytes(good)
        try:
            assert refused(path) == "large"
        finally:
            model_file.MAX_BYTES = kept


def test_a_weak_computer_is_told_why():
    kept = models.memory
    models.memory = lambda: 2.0
    try:
        assert models.Models().power().reason == "memory"
    finally:
        models.memory = kept
    from app import model_paint
    real, model_paint.Painter = model_paint.Painter, lambda: (_ for _ in ()).throw(model_paint.NoDevice("none"))
    try:
        assert models.Models().power().reason == "card"
    finally:
        model_paint.Painter = real
    if models.models().power():
        kept, models.SLOWEST = models.SLOWEST, 0
        try:
            assert models.Models().power().reason == "slow"
        finally:
            models.SLOWEST = kept


def item_of(folder, **look):
    path = Path(folder) / "cube.glb"
    model = cube(**look)
    path.write_bytes(pack(model))
    models.models().take(path, model)
    return models.new_item(path, "cube", 960, 540)


def test_drawing_and_the_kept_picture():
    if not models.models().power():
        print("skipped: no Direct3D here")
        return
    with tempfile.TemporaryDirectory() as folder:
        item = item_of(folder, colour=(1, 0, 0, 1))
        poster = QImage.fromData(base64.b64decode(item["poster"]))
        middle = poster.pixelColor(poster.width() // 2, poster.height() // 2)
        assert middle.red() > 120 > 60 > middle.green() and poster.pixelColor(2, 2).alpha() == 0
        assert json.loads(json.dumps({**item, "color": ""}))["model"] == item["model"]
        first, before = item["path"], dict(item)
        assert models.settle(item) and item["path"] == first                # nothing new, nothing drawn
        models.change(item, yaw=0, pitch=0)
        assert models.settle(item) and item["path"] != first and before["model"]["yaw"] == models.START[0]
        wide = models.models().draw(item, QSize(400, 100)).toImage()
        assert (wide.width(), wide.height()) == (400, 100) and wide.pixelColor(5, 50).alpha() == 0
        assert max(models.models().draw(item, QSize(9000, 9000)).size().toTuple()) <= models.models().power().side


def test_a_slide_shows_the_picture_when_the_model_cannot_be_drawn():
    if not models.models().power():
        return
    from app.widgets.canvas import SlideCanvas
    with tempfile.TemporaryDirectory() as folder:
        item = item_of(folder, colour=(0, 0, 1, 1))
    kept = models.models()
    models._models = weak = models.Models()
    weak._power = models.Power("slow")
    try:
        canvas = SlideCanvas()
        canvas.background = QColor("white")
        canvas.items = [item]
        canvas.resize(960, 540)
        ink = canvas.grab().toImage().pixelColor(480, 270)
        assert ink.blue() > 120 > ink.red() and not canvas.can_orbit(item)
        assert canvas.saved_items() == [item]
    finally:
        models._models = kept


def test_turning_by_hand_and_by_itself():
    assert models.turned(170, 80, 40, 100) == (-170, 90)
    item, calls = {"model": {"path": "x", "yaw": 0, "pitch": 80, "spin": False}}, []
    turning = models.Turning(lambda: calls.append(1))
    turning.sync([item], True)
    assert not turning.clock.isActive() and turning.pose(item) == (0, 0)
    turning.grab(item)
    turning.pull(item, 20, 100)
    assert turning.pose(item) == (10, 10) and calls        # not over the top
    turning.drop(item)
    if models.models().power():
        item["model"] = {**item["model"], "spin": True}
        turning.sync([item], False)
        assert not turning.clock.isActive()                 # not while the slide is being made
        turning.sync([item], True)
        turning.began[id(item)] -= 1
        assert turning.clock.isActive() and 10 + models.SPEED <= turning.pose(item)[0] < 10 + models.SPEED * 2
    turning.sync([], True)
    assert not turning.clock.isActive() and not turning.moved


def test_the_file_goes_with_the_presentation():
    from app.window.projects import ProjectsMixin
    with tempfile.TemporaryDirectory() as folder:
        source, home = Path(folder) / "m.glb", Path(folder) / "deck"
        home.mkdir()
        source.write_bytes(pack(cube()))
        about = {"path": str(source), "yaw": 5}
        design = {"items": [{"type": "image", "path": "model-1", "poster": "AA", "model": about}]}
        ProjectsMixin.store_motion_paths(design, home, {})
        kept = design["items"][0]["model"]["path"]
        assert kept.startswith("media/") and (home / kept).read_bytes() == source.read_bytes() and about["path"] == str(source)
        ProjectsMixin.load_motion_paths(design, home)
        assert Path(design["items"][0]["model"]["path"]) == home / kept and design["items"][0]["path"] == "model-1"
        source.unlink()
        ProjectsMixin.store_motion_paths(design, home, {})
        assert design["items"][0]["model"]["path"] == kept


def test_every_language_has_the_words():
    from app.core import APP_DIR
    from app.window.editor_models import PROBLEMS, WHY
    keys = {line.split("\t")[0] for line in (APP_DIR / "assets" / "ui_languages.tsv").read_text(encoding="utf-8-sig").splitlines()}
    assert {"3D model", "View", "Zoom", "Turns in the show", *WHY.values(), *PROBLEMS.values(), *(one[0] for one in models.VIEWS)} <= keys


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
