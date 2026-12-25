"""3D model files (GLB, glTF, OBJ, STL) read into plain arrays, with nothing but numpy.

Everything is brought into one space, centred, made to fit a ball of radius 1 and gathered by material,
so that drawing a model takes as few steps as it has materials."""
import base64
import json
import struct
from pathlib import Path
from urllib.parse import unquote

import numpy as np

SUFFIXES = {".glb", ".gltf", ".obj", ".stl"}
MAX_BYTES = 150 * 1024 * 1024
MAX_TRIANGLES = 3_000_000
KINDS = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTHS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
READABLE = {"KHR_materials_unlit", "KHR_texture_transform", "KHR_mesh_quantization", "EXT_texture_webp",
            "KHR_lights_punctual"}


class ModelError(Exception):
    """kind: 'damaged', 'large', 'packed' (a compression we cannot read) or 'empty'."""

    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class Material:
    def __init__(self):
        self.colour, self.metal, self.rough = (.8, .8, .8, 1.0), 0.0, .55
        self.glow, self.unlit, self.both = (0.0, 0.0, 0.0), False, False
        self.alpha, self.cutoff, self.bump, self.shade = "OPAQUE", .5, 1.0, 1.0
        self.maps = {}                  # colour, surface (rough/metal), bump, glow, shade -> picture number


class Part:
    """All triangles of one material: vertices n x 11 (place, normal, picture place, tint)
    and their order."""

    def __init__(self, material, vertices, order):
        self.material, self.vertices, self.order = material, vertices, order


class Model:
    def __init__(self, parts, pictures):
        self.parts, self.pictures = parts, pictures     # pictures: encoded bytes, or None
        self.triangles = sum(len(part.order) // 3 for part in parts)
        self.size = (1.0, 1.0, 1.0)


def read(path):
    path = Path(path)
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ModelError("large")
        suffix = path.suffix.lower()
        if suffix == ".stl":
            parts, pictures = read_stl(path.read_bytes()), []
        elif suffix == ".obj":
            parts, pictures = read_obj(path)
        else:
            parts, pictures = Gltf(path).read()
        return fitted(parts, pictures)
    except ModelError:
        raise
    except MemoryError:
        raise ModelError("large") from None
    except Exception as error:
        raise ModelError("damaged") from error


def fitted(parts, pictures):
    parts = [part for part in parts if len(part.order) >= 3]
    if not parts:
        raise ModelError("empty")
    if sum(len(part.order) for part in parts) // 3 > MAX_TRIANGLES:
        raise ModelError("large")
    # Only the points that are drawn count: files often carry stray ones.
    for part in parts:
        if int(part.order.max()) >= len(part.vertices):
            raise ModelError("damaged")
    low = np.min([part.vertices[part.order, :3].min(0) for part in parts], axis=0)
    high = np.max([part.vertices[part.order, :3].max(0) for part in parts], axis=0)
    if not (np.isfinite(low).all() and np.isfinite(high).all()) or not (high - low).max() > 0:
        raise ModelError("damaged")
    middle = (low + high) / 2
    reach = max(float(np.sqrt(((part.vertices[part.order, :3] - middle) ** 2).sum(1).max())) for part in parts)
    for part in parts:
        part.vertices[:, :3] = (part.vertices[:, :3] - middle) / reach
    model = Model(parts, pictures)
    model.size = tuple(float(one) for one in (high - low) / reach)
    return model


def unit(vectors):
    length = np.sqrt((vectors ** 2).sum(1, keepdims=True))
    return np.divide(vectors, length, out=np.zeros_like(vectors), where=length > 1e-20)


def flat(corners):
    """Every triangle with its own three points and one direction: how a printed (STL) model looks right.
    Points that meet at a shallow angle share a direction, so round things stay round."""
    places = corners.reshape(-1, 3)
    face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    straight = np.repeat(unit(face), 3, axis=0)
    span = float((places.max(0) - places.min(0)).max()) or 1.0
    keys = np.round((places - places.min(0)) / span * (2 ** 20 - 1)).astype(np.uint64)
    keys = keys[:, 0] << np.uint64(40) | keys[:, 1] << np.uint64(20) | keys[:, 2]
    _, same = np.unique(keys, return_inverse=True)
    same = same.ravel()
    weight = np.repeat(face, 3, axis=0)
    smooth = unit(np.stack([np.bincount(same, weight[:, axis]) for axis in range(3)], 1))[same]
    keep = (smooth * straight).sum(1, keepdims=True) > .82      # about 35 degrees
    return places, np.where(keep, smooth, straight)


def read_stl(data):
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if len(data) >= 84 and 84 + count * 50 <= len(data) and not (data[:5] == b"solid" and b"facet" in data[:600]):
        if count > MAX_TRIANGLES:
            raise ModelError("large")
        record = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("extra", "<u2")])
        corners = np.frombuffer(data, record, count, 84)["corners"].astype(np.float32)
    else:
        rows = [line.split()[1:4] for line in data.splitlines() if line.lstrip().startswith(b"vertex")]
        corners = np.array(rows, np.float32)
        corners = corners[:len(corners) // 3 * 3].reshape(-1, 3, 3)
    if not len(corners):
        raise ModelError("empty")
    places, normals = flat(corners)
    # Printed things stand on their Z axis; here up is Y.
    turn = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)
    vertices = np.concatenate([turn(places), turn(normals), np.zeros((len(places), 2)),
                               np.ones((len(places), 3))], 1).astype(np.float32)
    return [Part(Material(), vertices, np.arange(len(vertices), dtype=np.uint32))]


def read_obj(path):
    places, marks, normals = [], [], []
    faces, name, materials, pictures = {}, "", {}, []
    for line in path.read_text(encoding="utf-8", errors="replace").replace("\\\n", " ").splitlines():
        words = line.split()
        if not words:
            continue
        head = words[0]
        if head == "v":
            places.append(tuple(map(float, words[1:4])))
        elif head == "vt":
            marks.append((float(words[1]), 1 - float(words[2]) if len(words) > 2 else 0.0))
        elif head == "vn":
            normals.append(tuple(map(float, words[1:4])))
        elif head == "f":
            ring = []
            for word in words[1:]:
                bits = (word.split("/") + ["", ""])[:3]
                one = []
                for bit, source in zip(bits, (places, marks, normals)):
                    number = int(bit) if bit else 0
                    one.append(number - 1 if number > 0 else len(source) + number if number else -1)
                ring.append(one)
            into = faces.setdefault(name, [])
            for i in range(1, len(ring) - 1):
                into += (ring[0], ring[i], ring[i + 1])
        elif head == "usemtl":
            name = " ".join(words[1:])
        elif head == "mtllib":
            read_mtl(path.parent, " ".join(words[1:]), materials, pictures)
    places = np.array(places, np.float32).reshape(-1, 3)
    marks = np.array(marks + [(0, 0)], np.float32)
    normals = np.array(normals + [(0, 0, 0)], np.float32)
    parts = []
    for name, ring in faces.items():
        ring = np.array(ring, np.int64)
        if ring[:, 0].min() < 0 or ring[:, 0].max() >= len(places):
            raise ModelError("damaged")
        used, order = np.unique(ring, axis=0, return_inverse=True)
        order = order.ravel().astype(np.uint32)
        if (used[:, 2] < 0).any():
            spots, normal = flat(places[ring[:, 0]].reshape(-1, 3, 3))
            uv, order = marks[ring[:, 1]], np.arange(len(ring), dtype=np.uint32)
        else:
            spots, normal, uv = places[used[:, 0]], normals[used[:, 2]], marks[used[:, 1]]
        columns = [spots, normal, uv, np.ones((len(spots), 3))]
        parts.append(Part(materials.get(name) or Material(), np.concatenate(columns, 1).astype(np.float32), order))
    return parts, pictures


def beside(folder, name):
    """A file next to the model, never one further up or elsewhere on the computer."""
    path = (folder / name.replace("\\", "/")).resolve()
    if folder.resolve() not in path.parents or not path.is_file() or path.stat().st_size > MAX_BYTES:
        return None
    return path


def read_mtl(folder, name, materials, pictures):
    path = beside(folder, name)
    if path is None:
        return
    one = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        words = line.split()
        if not words:
            continue
        head = words[0].lower()
        if head == "newmtl":
            one = materials[" ".join(words[1:])] = Material()
            one.both = True
        elif one is None:
            continue
        elif head == "kd":
            linear = [max(0.0, float(word)) ** 2.2 for word in words[1:4]]
            one.colour = (*linear, one.colour[3])
        elif head in ("d", "tr"):
            see = float(words[-1]) if head == "d" else 1 - float(words[-1])
            one.colour = (*one.colour[:3], see)
            one.alpha = "BLEND" if see < .999 else "OPAQUE"
        elif head == "ns":
            one.rough = float(np.clip((2 / (float(words[1]) + 2)) ** .25, .08, 1))
        elif head == "map_kd":
            picture = beside(folder, words[-1])
            if picture is not None:
                one.maps["colour"] = (len(pictures), (0, 0, 1, 1, 0))
                pictures.append(picture.read_bytes())
                one.colour = (1.0, 1.0, 1.0, one.colour[3])


def placed(node):
    if "matrix" in node:
        return np.array(node["matrix"], np.float64).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    matrix = np.eye(4)
    matrix[:3, :3] = turn * np.array(node.get("scale", (1, 1, 1)))
    matrix[:3, 3] = node.get("translation", (0, 0, 0))
    return matrix


class Gltf:
    def __init__(self, path):
        self.folder, self.body = path.parent, b""
        data = path.read_bytes()
        if data[:4] == b"glTF":
            text, at = b"{}", 12
            while at + 8 <= len(data):
                length, kind = struct.unpack_from("<II", data, at)
                chunk = data[at + 8:at + 8 + length]
                if kind == 0x4E4F534A:
                    text = chunk
                elif kind == 0x004E4942:
                    self.body = chunk
                at += 8 + length
        else:
            text = data
        self.doc = json.loads(text)
        if set(self.doc.get("extensionsRequired", ())) - READABLE:
            raise ModelError("packed")
        self.buffers = {}

    def load(self, uri):
        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        path = beside(self.folder, unquote(uri))
        if path is None:
            raise ModelError("damaged")
        return path.read_bytes()

    def buffer(self, index):
        if index not in self.buffers:
            uri = self.doc["buffers"][index].get("uri")
            self.buffers[index] = self.load(uri) if uri else self.body
        return self.buffers[index]

    def view(self, index):
        one = self.doc["bufferViews"][index]
        start = one.get("byteOffset", 0)
        return memoryview(self.buffer(one["buffer"]))[start:start + one["byteLength"]], one.get("byteStride")

    def array(self, index, number=False):
        """An accessor as rows; whole numbers that stand for 0..1 become so, unless number."""
        one = self.doc["accessors"][index]
        kind, wide, count = KINDS[one["componentType"]], WIDTHS[one["type"]], one["count"]
        if count > MAX_TRIANGLES * 3:
            raise ModelError("large")
        if "bufferView" in one:
            data, stride = self.view(one["bufferView"])
            size = np.dtype(kind).itemsize * wide
            rows = np.ndarray((count, wide), kind, data, one.get("byteOffset", 0), (stride or size, np.dtype(kind).itemsize))
        else:
            rows = np.zeros((count, wide), kind)
        if "sparse" in one:
            rows, few = rows.copy(), one["sparse"]
            data, _ = self.view(few["indices"]["bufferView"])
            where = np.frombuffer(data, KINDS[few["indices"]["componentType"]], few["count"], few["indices"].get("byteOffset", 0))
            data, _ = self.view(few["values"]["bufferView"])
            rows[where] = np.frombuffer(data, kind, few["count"] * wide, few["values"].get("byteOffset", 0)).reshape(-1, wide)
        if number or kind is np.float32:
            return rows
        if one.get("normalized"):
            return np.maximum(rows / np.float32(np.iinfo(kind).max), -1).astype(np.float32)
        return rows.astype(np.float32)

    def read(self):
        doc = self.doc
        nodes = doc.get("nodes", [])
        scenes = doc.get("scenes") or [{"nodes": list(range(len(nodes)))}]
        self.world, stack = {}, [(root, np.eye(4)) for root in scenes[doc.get("scene", 0)].get("nodes", ())]
        while stack:
            index, above = stack.pop()
            if index in self.world:
                continue                                    # a loop in the file
            self.world[index] = above @ placed(nodes[index])
            stack += [(child, self.world[index]) for child in nodes[index].get("children", ())]
        found = {}
        for index in sorted(self.world):
            if "mesh" in nodes[index]:
                for piece in doc["meshes"][nodes[index]["mesh"]]["primitives"]:
                    self.piece(piece, nodes[index], self.world[index], found)
        parts = []
        for key, pieces in found.items():
            base, orders = 0, []
            for vertices, order in pieces:
                orders.append(order + np.uint32(base))
                base += len(vertices)
            parts.append(Part(self.material(key), np.concatenate([one[0] for one in pieces]), np.concatenate(orders)))
        return parts, [self.picture(one) for one in doc.get("images", [])]

    def piece(self, piece, node, world, found):
        shape = piece.get("mode", 4)
        if shape < 4 or "POSITION" not in piece["attributes"]:
            return                                          # points and lines
        if {"KHR_draco_mesh_compression"} & set(piece.get("extensions", ())):
            raise ModelError("packed")
        have = piece["attributes"]
        places = self.array(have["POSITION"]).astype(np.float64)
        normals = self.array(have["NORMAL"]).astype(np.float64) if "NORMAL" in have else None
        weights = node.get("weights") or self.doc["meshes"][node["mesh"]].get("weights") or ()
        for weight, target in zip(weights, piece.get("targets", ())):
            if weight and "POSITION" in target:
                places = places + weight * self.array(target["POSITION"])
            if weight and normals is not None and "NORMAL" in target:
                normals = normals + weight * self.array(target["NORMAL"])
        order = (self.array(piece["indices"], True).ravel().astype(np.uint32) if "indices" in piece
                 else np.arange(len(places), dtype=np.uint32))
        if shape == 5:                                      # a strip
            order = np.stack([order[:-2], order[1:-1], order[2:]], 1)
            order[1::2] = order[1::2, ::-1]
        elif shape == 6:                                    # a fan
            order = np.stack([np.full(len(order) - 2, order[0]), order[1:-1], order[2:]], 1)
        order = order.ravel()
        order = order[:len(order) // 3 * 3]
        if len(order) and int(order.max()) >= len(places):
            raise ModelError("damaged")
        if normals is None and len(order):
            spots, normal = flat(places[order].reshape(-1, 3, 3))
            pick, places, normals = order, spots, normal
            order = np.arange(len(places), dtype=np.uint32)
        else:
            pick = None
        if "skin" in node and "JOINTS_0" in have:
            joints, share = self.array(have["JOINTS_0"], True).astype(np.int64), self.array(have["WEIGHTS_0"])
            if pick is not None:
                joints, share = joints[pick], share[pick]
            places, normals, flip = self.skinned(node["skin"], places, normals, joints, share)
        else:
            turn = world[:3, :3]
            places = places @ turn.T + world[:3, 3]
            flip = np.linalg.det(turn) < 0
            # The inverse transpose, by the cofactors: works for a model pressed flat too.
            around = np.stack([np.cross(turn[1], turn[2]), np.cross(turn[2], turn[0]), np.cross(turn[0], turn[1])])
            normals = normals @ around.T * (-1 if flip else 1)
        if flip:
            order = order.reshape(-1, 3)[:, ::-1].ravel()
        look = self.doc.get("materials", [])
        number = piece.get("material")
        channel = 0
        if number is not None:
            channel = look[number].get("pbrMetallicRoughness", {}).get("baseColorTexture", {}).get("texCoord", 0)
        name = f"TEXCOORD_{channel}" if f"TEXCOORD_{channel}" in have else "TEXCOORD_0"
        uv = self.array(have[name])[:, :2] if name in have else np.zeros((len(self.array(have["POSITION"])), 2), np.float32)
        if pick is not None:
            uv = uv[pick]
        tint = None
        if "COLOR_0" in have:
            tint = self.array(have["COLOR_0"])[:, :3]
            tint = tint[pick] if pick is not None else tint
            if np.ptp(tint, axis=0).max() < 1e-3:
                tint = None if tint[0].min() > .999 else tint
        columns = [places, unit(normals), uv, tint if tint is not None else np.ones((len(places), 3))]
        found.setdefault(number, []).append((np.concatenate(columns, 1).astype(np.float32), order))

    def skinned(self, index, places, normals, joints, share):
        skin = self.doc["skins"][index]
        count = len(skin["joints"])
        back = (self.array(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
                if "inverseBindMatrices" in skin else np.repeat(np.eye(4)[None], count, 0))
        moves = np.stack([self.world.get(joint, np.eye(4)) @ back[i] for i, joint in enumerate(skin["joints"])])
        total = share.sum(1, keepdims=True)
        share = np.divide(share, total, out=np.zeros_like(share), where=total > 0)
        out, turned = np.zeros_like(places), np.zeros_like(normals)
        for column in range(4):
            matrix, weight = moves[np.clip(joints[:, column], 0, count - 1)], share[:, column:column + 1]
            out += weight * (np.einsum("nij,nj->ni", matrix[:, :3, :3], places) + matrix[:, :3, 3])
            turned += weight * np.einsum("nij,nj->ni", matrix[:, :3, :3], normals)
        return out, turned, False

    def picture(self, one):
        try:
            return bytes(self.view(one["bufferView"])[0]) if "bufferView" in one else self.load(one["uri"])
        except (ModelError, OSError, KeyError, ValueError):
            return None                                     # the model without that picture

    def map(self, info):
        texture = self.doc["textures"][info["index"]]
        source = texture.get("extensions", {}).get("EXT_texture_webp", {}).get("source", texture.get("source"))
        if source is None:
            return None
        move = info.get("extensions", {}).get("KHR_texture_transform", {})
        return source, (*move.get("offset", (0, 0)), *move.get("scale", (1, 1)), move.get("rotation", 0))

    def material(self, number):
        one = Material()
        if number is None:
            one.colour, one.both = (.8, .8, .8, 1.0), True
            return one
        source = self.doc["materials"][number]
        basic = source.get("pbrMetallicRoughness", {})
        one.colour = tuple(basic.get("baseColorFactor", (1, 1, 1, 1)))
        one.metal, one.rough = basic.get("metallicFactor", 1.0), basic.get("roughnessFactor", 1.0)
        one.glow, one.both = tuple(source.get("emissiveFactor", (0, 0, 0))), source.get("doubleSided", False)
        one.alpha, one.cutoff = source.get("alphaMode", "OPAQUE"), source.get("alphaCutoff", .5)
        one.unlit = "KHR_materials_unlit" in source.get("extensions", {})
        for name, info in (("colour", basic.get("baseColorTexture")), ("surface", basic.get("metallicRoughnessTexture")),
                           ("bump", source.get("normalTexture")), ("glow", source.get("emissiveTexture")),
                           ("shade", source.get("occlusionTexture"))):
            found = self.map(info) if info else None
            if found:
                one.maps[name] = found
        one.bump = source.get("normalTexture", {}).get("scale", 1.0)
        one.shade = source.get("occlusionTexture", {}).get("strength", 1.0)
        return one


def pack(model):
    """The model as one GLB file: what came as several files (OBJ, glTF) travels with the presentation whole."""
    body, views, accessors = bytearray(), [], []

    def put(data):
        body.extend(b"\0" * (-len(body) % 4))
        views.append({"buffer": 0, "byteOffset": len(body), "byteLength": len(data)})
        body.extend(data)
        return len(views) - 1

    images, used = [], {}
    for number, data in enumerate(model.pictures):
        if data:
            kind = "image/png" if data[:4] == b"\x89PNG" else "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"
            used[number] = len(images)
            images.append({"bufferView": put(data), "mimeType": kind})
    pieces, materials = [], []
    for part in model.parts:
        one, attributes = part.material, {}
        for name, first, wide in (("POSITION", 0, 3), ("NORMAL", 3, 3), ("TEXCOORD_0", 6, 2), ("COLOR_0", 8, 3)):
            rows = np.ascontiguousarray(part.vertices[:, first:first + wide])
            about = {"bufferView": put(rows.tobytes()), "componentType": 5126, "count": len(rows), "type": f"VEC{wide}"}
            if name == "POSITION":
                about.update(min=rows.min(0).tolist(), max=rows.max(0).tolist())
            attributes[name] = len(accessors)
            accessors.append(about)
        accessors.append({"bufferView": put(part.order.astype("<u4").tobytes()), "componentType": 5125,
                          "count": len(part.order), "type": "SCALAR"})
        pieces.append({"attributes": attributes, "indices": len(accessors) - 1, "material": len(materials)})

        def place(name):
            source, move = one.maps[name]
            info = {"index": used[source]}
            if tuple(move) != (0, 0, 1, 1, 0):
                info["extensions"] = {"KHR_texture_transform": {"offset": move[:2], "scale": move[2:4], "rotation": move[4]}}
            return info

        maps = {name: place(name) for name in one.maps if one.maps[name][0] in used}
        basic = {"baseColorFactor": list(one.colour), "metallicFactor": one.metal, "roughnessFactor": one.rough}
        look = {"pbrMetallicRoughness": basic, "emissiveFactor": list(one.glow), "doubleSided": one.both, "alphaMode": one.alpha}
        if "colour" in maps:
            basic["baseColorTexture"] = maps["colour"]
        if "surface" in maps:
            basic["metallicRoughnessTexture"] = maps["surface"]
        if "bump" in maps:
            look["normalTexture"] = {**maps["bump"], "scale": one.bump}
        if "glow" in maps:
            look["emissiveTexture"] = maps["glow"]
        if "shade" in maps:
            look["occlusionTexture"] = {**maps["shade"], "strength": one.shade}
        if one.alpha == "MASK":
            look["alphaCutoff"] = one.cutoff
        if one.unlit:
            look["extensions"] = {"KHR_materials_unlit": {}}
        materials.append(look)
    body.extend(b"\0" * (-len(body) % 4))
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
           "meshes": [{"primitives": pieces}], "materials": materials, "accessors": accessors, "bufferViews": views,
           "buffers": [{"byteLength": len(body)}]}
    if images:
        doc.update(images=images, textures=[{"source": number} for number in range(len(images))])
    words = json.dumps(doc, separators=(",", ":")).encode()
    words += b" " * (-len(words) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(words) + len(body)) + struct.pack("<II", len(words), 0x4E4F534A)
            + words + struct.pack("<II", len(body), 0x004E4942) + bytes(body))
