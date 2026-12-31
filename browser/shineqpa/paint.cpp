// The picture of a window, kept by Qt's painter in memory; the changed part goes straight from there to the page.
#include "paint.h"
#include <QtGui/qpainter.h>
#include <emscripten.h>
#include <wasm_simd128.h>
#include <vector>

QT_BEGIN_NAMESPACE

Q_GUI_EXPORT void qt_scrollRectInImage(QImage &, const QRect &, const QPoint &);

EM_JS(void, shinePut, (int id, const void *from, int x, int y, int w, int h, int wide, int tall), {
    Module.shineDesk.put(id, new ImageData(new Uint8ClampedArray(HEAPU8.buffer, from >>> 0, w * h * 4), w, h), x, y, wide, tall);
});

// Qt keeps blue, green, red, alpha; the page wants red first, and colours that alpha has not been multiplied into.
static void solidRow(const quint32 *from, quint32 *to, int count)
{
    const v128_t full = wasm_u32x4_splat(0xff000000);
    int i = 0;
    for (; i + 4 <= count; i += 4) {
        const v128_t p = wasm_v128_load(from + i);
        wasm_v128_store(to + i, wasm_v128_or(full, wasm_i8x16_shuffle(p, p, 2, 1, 0, 3, 6, 5, 4, 7, 10, 9, 8, 11, 14, 13, 12, 15)));
    }
    for (; i < count; ++i)
        to[i] = 0xff000000 | (from[i] & 0xff00) | (from[i] & 0xff) << 16 | (from[i] >> 16 & 0xff);
}

static void clearRow(const quint32 *from, quint32 *to, int count)
{
    const v128_t alpha = wasm_u32x4_splat(0xff000000);
    int i = 0;
    const auto one = [](quint32 p) { p = qUnpremultiply(p); return (p & 0xff00ff00) | (p & 0xff) << 16 | (p >> 16 & 0xff); };
    for (; i + 4 <= count; i += 4) {
        const v128_t p = wasm_v128_load(from + i), a = wasm_v128_and(p, alpha);
        if (!wasm_v128_any_true(a)) {
            wasm_v128_store(to + i, wasm_i32x4_splat(0));
        } else if (wasm_i32x4_all_true(wasm_i32x4_eq(a, alpha))) {
            wasm_v128_store(to + i, wasm_i8x16_shuffle(p, p, 2, 1, 0, 3, 6, 5, 4, 7, 10, 9, 8, 11, 14, 13, 12, 15));
        } else {
            for (int k = i; k < i + 4; ++k)
                to[k] = one(from[k]);
        }
    }
    for (; i < count; ++i)
        to[i] = one(from[i]);
}

ShineBacking::~ShineBacking()
{
    if (desk())
        for (ShineWindow *w : desk()->stack())
            if (w->backing == this)
                w->backing = nullptr;
}

void ShineBacking::resize(const QSize &size, const QRegion &)
{
    const auto format = window()->requestedFormat().hasAlpha() ? QImage::Format_ARGB32_Premultiplied : QImage::Format_RGB32;
    if (image.size() != size || image.format() != format) {
        image = QImage(size, format);
        image.fill(format == QImage::Format_RGB32 ? Qt::white : Qt::transparent);
    }
}

void ShineBacking::beginPaint(const QRegion &region)
{
    if (!image.hasAlphaChannel())
        return;
    QPainter painter(&image);
    painter.setCompositionMode(QPainter::CompositionMode_Source);
    for (const QRect &rect : region)
        painter.fillRect(rect, Qt::transparent);
}

bool ShineBacking::scroll(const QRegion &area, int dx, int dy)
{
    if (area.rectCount() != 1 || image.isNull())
        return false;
    qt_scrollRectInImage(image, area.boundingRect() & image.rect(), QPoint(dx, dy));
    return true;
}

void ShineBacking::flush(QWindow *target, const QRegion &region, const QPoint &offset)
{
    ShineWindow *on = shine(target);
    if (!on || image.isNull())
        return;
    on->backing = this;
    const QSize size = on->geometry().size();
    const QRect whole = QRect(QPoint(), size) & image.rect().translated(-offset);
    QRegion wanted = region & whole;
    if (on->canvas != size) {                 // the page's picture starts afresh
        on->canvas = size;
        wanted = whole;
    }
    const QRect around = wanted.boundingRect();
    qint64 area = 0;
    for (const QRect &r : wanted)
        area += qint64(r.width()) * r.height();
    if (wanted.rectCount() > 16 || area * 5 > qint64(around.width()) * around.height() * 4)
        wanted = around;

    static std::vector<quint32> spare;
    const bool alpha = image.hasAlphaChannel();
    for (const QRect &r : wanted) {
        const size_t need = size_t(r.width()) * r.height();
        if (!need)
            continue;
        if (spare.size() < need)
            spare.resize(need);
        for (int y = 0; y < r.height(); ++y) {
            const auto *from = reinterpret_cast<const quint32 *>(image.constScanLine(r.y() + y + offset.y())) + r.x() + offset.x();
            (alpha ? clearRow : solidRow)(from, spare.data() + size_t(y) * r.width(), r.width());
        }
        shinePut(on->id, spare.data(), r.x(), r.y(), r.width(), r.height(), size.width(), size.height());
    }
}

QPixmap ShineScreen::grabWindow(WId id, int x, int y, int width, int height) const
{
    QRect part = area;
    if (id) {
        if (ShineWindow *w = desk()->find(int(id)))
            part = QRect(w->mapToGlobal(QPoint()), w->geometry().size());
        else
            return QPixmap();
    }
    const QRect wanted(part.topLeft() + QPoint(x, y), QSize(width < 0 ? part.width() - x : width, height < 0 ? part.height() - y : height));
    QImage shot(wanted.size(), QImage::Format_ARGB32_Premultiplied);
    shot.fill(id ? Qt::transparent : Qt::white);
    QPainter painter(&shot);
    for (ShineWindow *w : desk()->stack()) {
        if (!w->shown || !w->backing || !w->isTop() || (id && WId(w->id) != id))
            continue;
        painter.setOpacity(w->opacity);
        painter.setClipping(false);
        const QPoint at = w->geometry().topLeft() - wanted.topLeft();
        if (!w->mask.isEmpty())
            painter.setClipRegion(w->mask.translated(at));
        painter.drawImage(at, w->backing->image);
    }
    painter.end();
    return QPixmap::fromImage(shot);
}

QT_END_NAMESPACE
