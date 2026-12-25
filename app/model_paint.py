"""Draws 3D models (app/model_file.py) with the graphics card, into plain pictures.

A model on a slide is painted like any other picture, so everything that shows a slide (the editor, the
show, thumbnails, PDF, phone) shows it too. Windows' own Direct3D is used through Qt; nothing is installed.
All drawing happens on the interface's thread with one small device that is made at the first model."""
import math
import struct

import numpy as np
from PySide6.QtCore import QFile, QIODevice, QSize, Qt
from PySide6.QtGui import (QColor, QImage, QMatrix4x4, QRhi, QRhiBuffer, QRhiColorAttachment, QRhiCommandBuffer, QRhiD3D11InitParams,
                           QRhiDepthStencilClearValue, QRhiDriverInfo, QRhiGraphicsPipeline, QRhiReadbackDescription,
                           QRhiReadbackResult, QRhiRenderBuffer, QRhiSampler,
                           QRhiShaderResourceBinding, QRhiShaderStage, QRhiTexture, QRhiTextureRenderTargetDescription, QRhiVertexInputAttribute,
                           QRhiVertexInputBinding, QRhiVertexInputLayout, QRhiViewport, QShader, QSurface, QVector3D, QWindow)

from app.core import APP_DIR

MAPS = ("colour", "surface", "bump", "glow", "shade")
ANGLE = 28.0                            # the lens: long, so that things are not bent
LOOK = 96                               # bytes of one material's numbers


class NoDevice(Exception):
    pass


def shader(name):
    file = QFile(str(APP_DIR / "assets" / "shaders" / name))
    if not file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise NoDevice(name)
    return QShader.fromSerialized(file.readAll())


class Painter:
    """The graphics device and what every model shares."""

    def __init__(self):
        self.rhi = QRhi.create(QRhi.Implementation.D3D11, QRhiD3D11InitParams())
        if self.rhi is None:
            raise NoDevice("Direct3D")
        # Drawing orders come with a window's frame, so there is a small one that is never shown or drawn into.
        self.window = QWindow()
        self.window.setSurfaceType(QSurface.SurfaceType.Direct3DSurface)
        self.window.resize(16, 16)
        self.window.create()
        self.chain = self.rhi.newSwapChain()
        self.chain.setWindow(self.window)
        self.chain_step = self.chain.newCompatibleRenderPassDescriptor()
        self.chain.setRenderPassDescriptor(self.chain_step)
        if not self.chain.createOrResize():
            raise NoDevice("window")
        self.samples = max(one for one in self.rhi.supportedSampleCounts() if one <= 4)
        self.target, self.size = None, QSize()
        info = self.rhi.driverInfo()
        self.card = bytes(info.deviceName).decode("utf-8", "replace")
        self.imitated = info.deviceType == QRhiDriverInfo.DeviceType.CpuDevice      # drawn by the processor: far too slow
        self.largest = self.rhi.resourceLimit(QRhi.ResourceLimit.TextureSizeMax)
        self.stages = [QRhiShaderStage(QRhiShaderStage.Type.Vertex, shader("model.vert.qsb")),
                       QRhiShaderStage(QRhiShaderStage.Type.Fragment, shader("model.frag.qsb"))]
        f, m, a = QRhiSampler.Filter, QRhiSampler.Filter.Linear, QRhiSampler.AddressMode.Repeat
        self.sampler = self.rhi.newSampler(f.Linear, f.Linear, m, a, a)
        self.sampler.create()
        self.view = self.rhi.newBuffer(QRhiBuffer.Type.Dynamic, QRhiBuffer.UsageFlag.UniformBuffer, 144)
        self.view.create()
        self.pending = self.rhi.nextResourceUpdateBatch()
        self.plain = {}
        for name, colour in (("white", (255, 255, 255)), ("flat", (128, 128, 255))):
            image = QImage(4, 4, QImage.Format.Format_RGBA8888)
            image.fill(QColor(*colour))
            texture = self.rhi.newTexture(QRhiTexture.Format.RGBA8, QSize(4, 4))
            texture.create()
            self.pending.uploadTexture(texture, image)
            self.plain[name] = texture

    def surface(self, size):
        """What models are drawn on; kept while the size stays."""
        if self.target is not None and size == self.size:
            return
        self.free_surface()
        rhi, flag = self.rhi, QRhiTexture.Flag
        self.shown = rhi.newTexture(QRhiTexture.Format.RGBA8, size, 1, flag.RenderTarget | flag.UsedAsTransferSource)
        drawn = rhi.newRenderBuffer(QRhiRenderBuffer.Type.Color, size, self.samples)
        depth = rhi.newRenderBuffer(QRhiRenderBuffer.Type.DepthStencil, size, self.samples)
        if not (self.shown.create() and drawn.create() and depth.create()):
            raise NoDevice("memory")
        attachment = QRhiColorAttachment(drawn)
        attachment.setResolveTexture(self.shown)
        about = QRhiTextureRenderTargetDescription(attachment)
        about.setDepthStencilBuffer(depth)
        target = rhi.newTextureRenderTarget(about)
        step = target.newCompatibleRenderPassDescriptor()
        target.setRenderPassDescriptor(step)
        if not target.create():
            raise NoDevice("target")
        self.target, self.size, self.parts = target, QSize(size), (step, drawn, depth, self.shown)
        if getattr(self, "step", None) is None:
            self.step = target.newCompatibleRenderPassDescriptor()      # outlives any size; pipelines refer to it

    def free_surface(self):
        if self.target is not None:
            for one in (self.target, *self.parts):
                one.destroy()
            self.target = None

    def close(self):
        self.free_surface()
        self.chain.destroy()
        self.window.destroy()

    def picture(self, size, orders):
        """One picture of this size, drawn by orders(commands)."""
        rhi, good = self.rhi, QRhi.FrameOpResult.FrameOpSuccess
        self.surface(size)
        updates = self.uploads()
        self.pending = None
        if rhi.beginFrame(self.chain) != good:
            raise NoDevice("lost")
        got = self.chain.currentFrameCommandBuffer()
        got.beginPass(self.target, QColor(0, 0, 0, 0), QRhiDepthStencilClearValue(1.0, 0), updates)
        failed = None
        try:
            orders(got)
        except Exception as error:
            failed = error
        after, result = rhi.nextResourceUpdateBatch(), QRhiReadbackResult()
        after.readBackTexture(QRhiReadbackDescription(self.shown), result)
        got.endPass(after)
        ended = rhi.endFrame(self.chain, QRhi.EndFrameFlag.SkipPresent)
        rhi.finish()
        if failed is not None:
            raise failed
        data = result.data
        if ended != good or rhi.isDeviceLost() or data.size() < size.width() * size.height() * 4:
            raise NoDevice("lost")
        return QImage(data, size.width(), size.height(), size.width() * 4,
                      QImage.Format.Format_RGBA8888_Premultiplied).copy()

    def uploads(self):
        """What is to be sent to the card with the next picture."""
        if self.pending is None:
            self.pending = self.rhi.nextResourceUpdateBatch()
        return self.pending


class Loaded:
    """One model on the graphics card."""

    def __init__(self, painter, model, sharpest=2048):
        self.painter, self.size, self.triangles = painter, model.size, model.triangles
        rhi, updates = painter.rhi, painter.uploads()
        self.kept, self.pictures, self.bytes = [], {}, 0
        sharpest = min(sharpest, painter.largest)
        self.draws = []
        usage, still = QRhiBuffer.UsageFlag, QRhiBuffer.Type.Immutable
        stride = rhi.ubufAligned(LOOK)
        self.looks = self.keep(rhi.newBuffer(QRhiBuffer.Type.Dynamic, usage.UniformBuffer, stride * len(model.parts)))
        blended = lambda part: part.material.alpha == "BLEND"
        for number, part in enumerate(sorted(model.parts, key=blended)):
            one = part.material
            points = np.ascontiguousarray(part.vertices)
            short = len(points) <= 0xFFFF
            order = part.order.astype(np.uint16 if short else np.uint32)
            vertices = self.keep(rhi.newBuffer(still, usage.VertexBuffer, points.nbytes))
            indices = self.keep(rhi.newBuffer(still, usage.IndexBuffer, order.nbytes))
            updates.uploadStaticBuffer(vertices, points.tobytes())
            updates.uploadStaticBuffer(indices, order.tobytes())
            self.bytes += points.nbytes + order.nbytes
            move = (0, 0, 1, 1, 0)
            textures = []
            for name in MAPS:
                texture = None
                if name in one.maps:
                    source, move_ = one.maps[name]
                    if name == "colour" or "colour" not in one.maps:
                        move = move_
                    texture = self.picture(model, source, sharpest)
                textures.append(texture)
            has_bump = textures[2] is not None
            metal, rough = one.metal, one.rough
            glow = one.glow if any(one.glow) else (0, 0, 0)
            numbers = struct.pack("<24f", *one.colour, *glow, float(one.unlit), metal, rough, one.bump, one.shade if textures[4] else 0,
                                  one.cutoff if one.alpha == "MASK" else -1, float(blended(part)), float(has_bump), 0,
                                  *move[:4], math.cos(move[4]), math.sin(move[4]), 0, 0)
            updates.updateDynamicBuffer(self.looks, number * stride, numbers)
            stage = QRhiShaderResourceBinding.StageFlag
            rows = [QRhiShaderResourceBinding.uniformBuffer(0, stage.VertexStage | stage.FragmentStage, painter.view),
                    QRhiShaderResourceBinding.uniformBuffer(1, stage.FragmentStage, self.looks, number * stride, LOOK)]
            for place, texture in enumerate(textures):
                texture = texture or painter.plain["flat" if place == 2 else "white"]
                rows.append(QRhiShaderResourceBinding.sampledTexture(2 + place, stage.FragmentStage, texture, painter.sampler))
            bindings = self.keep(rhi.newShaderResourceBindings(), False)
            bindings.setBindings(rows)
            bindings.create()
            self.draws.append((vertices, indices, short, len(order), bindings, blended(part), one.both, {}))

    def keep(self, one, create=True):
        if create and not one.create():
            raise NoDevice("memory")
        self.kept.append(one)
        return one

    def picture(self, model, number, sharpest):
        if number in self.pictures:
            return self.pictures[number]
        data = model.pictures[number] if number < len(model.pictures) else None
        image = QImage.fromData(data) if data else QImage()
        texture = None
        if not image.isNull():
            if max(image.width(), image.height()) > sharpest:
                image = image.scaled(sharpest, sharpest, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            image = image.convertToFormat(QImage.Format.Format_RGBA8888)
            flag = QRhiTexture.Flag
            texture = self.keep(self.painter.rhi.newTexture(QRhiTexture.Format.RGBA8, image.size(), 1,
                                                            flag.MipMapped | flag.UsedWithGenerateMips))
            self.painter.pending.uploadTexture(texture, image)
            self.painter.pending.generateMips(texture)
            self.bytes += image.sizeInBytes() * 4 // 3
        self.pictures[number] = texture
        return texture

    def pipeline(self, draw, back):
        vertices, indices, short, count, bindings, blend, both, made = draw
        if back in made:
            return made[back]
        line = self.keep(self.painter.rhi.newGraphicsPipeline(), False)
        line.setShaderStages(self.painter.stages)
        layout = QRhiVertexInputLayout()
        layout.setBindings([QRhiVertexInputBinding(44)])
        kind = QRhiVertexInputAttribute.Format
        layout.setAttributes([QRhiVertexInputAttribute(0, 0, kind.Float3, 0), QRhiVertexInputAttribute(0, 1, kind.Float3, 12),
                              QRhiVertexInputAttribute(0, 2, kind.Float2, 24), QRhiVertexInputAttribute(0, 3, kind.Float3, 32)])
        line.setVertexInputLayout(layout)
        line.setShaderResourceBindings(bindings)
        line.setRenderPassDescriptor(self.painter.step)
        line.setSampleCount(self.painter.samples)
        line.setDepthTest(True)
        line.setDepthWrite(not blend)
        line.setDepthOp(QRhiGraphicsPipeline.CompareOp.LessOrEqual)
        line.setCullMode({None: QRhiGraphicsPipeline.CullMode.Back if not both else QRhiGraphicsPipeline.CullMode.None_,
                          True: QRhiGraphicsPipeline.CullMode.Front, False: QRhiGraphicsPipeline.CullMode.Back}[back])
        if blend:
            mix = QRhiGraphicsPipeline.TargetBlend()
            mix.enable = True
            mix.srcColor = mix.srcAlpha = QRhiGraphicsPipeline.BlendFactor.One
            mix.dstColor = mix.dstAlpha = QRhiGraphicsPipeline.BlendFactor.OneMinusSrcAlpha
            line.setTargetBlends([mix])
        if not line.create():
            raise NoDevice("pipeline")
        made[back] = line
        return line

    def free(self):
        for one in self.kept:
            one.destroy()
        self.kept, self.draws = [], []


def turned(yaw, pitch, roll=0.0):
    turn = QMatrix4x4()
    turn.rotate(roll, 0, 0, 1)
    turn.rotate(pitch, 1, 0, 0)
    turn.rotate(yaw, 0, 1, 0)
    return turn


def draw(painter, loaded, size, yaw=0.0, pitch=0.0, roll=0.0, zoom=1.0):
    """The model as a transparent picture of this size."""
    size = QSize(max(8, min(size.width(), painter.largest)), max(8, min(size.height(), painter.largest)))
    rhi = painter.rhi
    # The ball the model fits in touches the nearer edges of the box.
    ratio = size.width() / size.height()
    half = math.radians(ANGLE / 2)
    if ratio < 1:
        half = math.atan(math.tan(half) / ratio)
    away = 1.0 / math.sin(math.radians(ANGLE / 2)) / max(.05, zoom)
    away = max(1.02, away)
    lens = QMatrix4x4(rhi.clipSpaceCorrMatrix())
    lens.perspective(math.degrees(half) * 2, ratio, max(.02, away - 1.05), away + 1.05)
    lens.lookAt(QVector3D(0, 0, away), QVector3D(0, 0, 0), QVector3D(0, 1, 0))
    turn = turned(yaw, pitch, roll)
    painter.uploads().updateDynamicBuffer(painter.view, 0, struct.pack("<36f", *lens.data(), *turn.data(), 0, 0, away, 0))

    def orders(got):
        form = QRhiCommandBuffer.IndexFormat
        for one in loaded.draws:
            # Glass is drawn twice, its far side first, so that it does not hide itself.
            for back in ((True, False) if one[5] and one[6] else (None,)):
                got.setGraphicsPipeline(loaded.pipeline(one, back))
                got.setViewport(QRhiViewport(0, 0, size.width(), size.height()))
                got.setShaderResources(one[4])
                got.setVertexInput(0, [(one[0], 0)], one[1], 0, form.IndexUInt16 if one[2] else form.IndexUInt32)
                got.drawIndexed(one[3])

    return painter.picture(size, orders)
