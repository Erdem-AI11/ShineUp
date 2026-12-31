// Clipboard and drag and drop.
#include "carry.h"
#include <QtCore/qbuffer.h>
#include <QtCore/qurl.h>
#include <QtCore/private/qstdweb_p.h>
#include <QtGui/qdrag.h>
#include <QtGui/qimage.h>
QT_BEGIN_NAMESPACE
using namespace Qt::StringLiterals;

// items: [{type, text}|{type, bytes}|{urls: [...]}], see desk.js
QMimeData *mimeFrom(const val &items)
{
    auto *data = new QMimeData;
    const int count = items["length"].as<int>();
    QList<QUrl> urls;
    for (int i = 0; i < count; ++i) {
        const val item = items[i];
        const QString type = qt(item["type"]);
        if (type == u"url") {
            urls.append(QUrl(qt(item["text"])));
        } else if (!item["text"].isUndefined()) {
            const QString text = qt(item["text"]);
            if (type == u"text/plain") data->setText(text);
            else if (type == u"text/html") data->setHtml(text);
            else data->setData(type, text.toUtf8());
        } else {
            const QByteArray bytes = qstdweb::Uint8Array(item["bytes"]).copyToQByteArray();
            if (type.startsWith(u"image/")) {
                const QImage image = QImage::fromData(bytes);
                if (!image.isNull())
                    data->setImageData(image);
            }
            data->setData(type, bytes);
        }
    }
    if (!urls.isEmpty())
        data->setUrls(urls);
    return data;
}

QMimeData *ShineClipboard::mimeData(QClipboard::Mode mode)
{
    if (mode != QClipboard::Clipboard)
        return nullptr;
    if (!held)
        held = new QMimeData;
    return held;
}

static val bytesOf(const QByteArray &data) { return qstdweb::Uint8Array::copyFrom(data).val(); }

void ShineClipboard::setMimeData(QMimeData *data, QClipboard::Mode mode)
{
    if (mode != QClipboard::Clipboard) {
        delete data;
        return;
    }
    if (data != held)
        delete held;
    held = data;
    own = data;
    val items = val::array();
    const auto add = [&](const QString &type, const char *kind, const val &value) {
        val one = val::object();
        one.set("type", js(type));
        one.set(kind, value);
        items.call<void>("push", one);
    };
    if (data) {
        if (data->hasText()) add(u"text/plain"_s, "text", js(data->text()));
        if (data->hasHtml()) add(u"text/html"_s, "text", js(data->html()));
        if (data->hasImage()) {
            QByteArray png;
            QBuffer to(&png);
            if (qvariant_cast<QImage>(data->imageData()).save(&to, "PNG"))
                add(u"image/png"_s, "bytes", bytesOf(png));
        }
        for (const QString &type : data->formats())
            if (type.startsWith(u"application/") && !type.startsWith(u"application/x-qt-image"))
                add(type, "bytes", bytesOf(data->data(type)));
    }
    page().call<void>("copied", items);
    emitChanged(mode);
}

// After a visit to other programs the browser hands over what lies on the clipboard. If that is still what the app
// put there, the app keeps its own, which knows more than the browser gives back.
bool ShineClipboard::same(const QMimeData &other) const
{
    if (!own || !held)
        return false;
    const auto plain = [](QString text) { return text.replace(u"\r\n"_s, u"\n"_s).trimmed(); };
    if (held->hasText() || other.hasText())
        return plain(held->text()) == plain(other.text());
    if (held->hasImage() && other.hasImage())
        return qvariant_cast<QImage>(held->imageData()).convertToFormat(QImage::Format_ARGB32) == qvariant_cast<QImage>(other.imageData()).convertToFormat(QImage::Format_ARGB32);
    return other.formats().isEmpty();
}

void ShineClipboard::came(const val &items)
{
    std::unique_ptr<QMimeData> data(mimeFrom(items));
    if (same(*data))
        return;
    delete held;
    held = data.release();
    own = false;
    emitChanged(QClipboard::Clipboard);
}

// ---- Dragging within the app

void ShineDrag::startDrag()
{
    setExecutedDropAction(Qt::IgnoreAction);
    QBasicDrag::startDrag();
    m_windowUnderCursor = nullptr;
    ShineWindow *from = desk()->at(desk()->pointer);
    m_sourceWindow = from ? from->window() : nullptr;
    move(desk()->pointer.toPoint(), desk()->buttons, desk()->modifiers);
}

void ShineDrag::leave()
{
    if (m_windowUnderCursor)
        QWindowSystemInterface::handleDrag(m_windowUnderCursor, nullptr, QPoint(), Qt::IgnoreAction, {}, {});
    m_windowUnderCursor = nullptr;
}

void ShineDrag::cancel()
{
    QBasicDrag::cancel();
    leave();
}

static QPoint fromNative(const QPoint &at)
{
    for (const ShineScreen *s : desk()->screens)
        if (s->area.contains(at))
            return QHighDpi::fromNativePixels(at, s->screen());
    return at;
}

void ShineDrag::move(const QPoint &, Qt::MouseButtons buttons, Qt::KeyboardModifiers modifiers)
{
    if (!drag())
        return;
    const QPoint at = desk()->pointer.toPoint();                     // no way through rounded coordinates
    moveShapedPixmapWindow(fromNative(at));
    ShineWindow *under = desk()->at(at);
    if (under && under->blocked())
        under = nullptr;
    if (!under || under->window() != m_windowUnderCursor)
        leave();
    if (!under) {
        setCanDrop(false);
        updateCursor(Qt::IgnoreAction);
        return;
    }
    m_windowUnderCursor = under->window();
    const auto answer = QWindowSystemInterface::handleDrag(under->window(), drag()->mimeData(), under->mapFromGlobal(at), drag()->supportedActions(), buttons, modifiers);
    setCanDrop(answer.isAccepted());
    updateCursor(answer.acceptedAction());
}

void ShineDrag::drop(const QPoint &position, Qt::MouseButtons buttons, Qt::KeyboardModifiers modifiers)
{
    if (!drag())
        return;
    QBasicDrag::drop(position, buttons, modifiers);
    const QPoint at = desk()->pointer.toPoint();
    ShineWindow *under = desk()->at(at);
    if (!under)
        return;
    const auto answer = QWindowSystemInterface::handleDrop(under->window(), drag()->mimeData(), under->mapFromGlobal(at), drag()->supportedActions(), buttons, modifiers);
    setExecutedDropAction(answer.isAccepted() ? answer.acceptedAction() : Qt::IgnoreAction);
}

// ---- Things dragged in from the computer

void ShineDesk::onDrag(const val &r)
{
    const std::string what = r["what"].as<std::string>();
    const auto leave = [this] {
        if (dragWindow)
            QWindowSystemInterface::handleDrag(dragWindow, nullptr, QPoint(), Qt::IgnoreAction, {}, {});
        dragWindow = nullptr;
    };
    if (what == "leave") {
        leave();
        page().call<void>("welcome", false);
        dragged.reset();
        return;
    }
    if (!r["items"].isUndefined())
        dragged.reset(mimeFrom(r["items"]));
    if (!dragged)
        return;
    pointer = global(r);
    const int m = r["mods"].as<int>();
    modifiers = {};
    modifiers.setFlag(Qt::ShiftModifier, m & 1);
    modifiers.setFlag(Qt::ControlModifier, m & 2);
    modifiers.setFlag(Qt::AltModifier, m & 4);
    ShineWindow *under = at(pointer);
    if (under && under->blocked())
        under = nullptr;
    if (dragWindow && (!under || under->window() != dragWindow))
        leave();
    if (!under) {
        page().call<void>("welcome", false);
        return;
    }
    QWindow *window = under->window();
    dragWindow = window;
    const QPoint where = under->mapFromGlobal(pointer.toPoint());
    const Qt::DropActions can = Qt::CopyAction | Qt::MoveAction | Qt::LinkAction;
    const auto answer = QWindowSystemInterface::handleDrag(window, dragged.get(), where, can, Qt::LeftButton, modifiers);
    page().call<void>("welcome", answer.isAccepted());
    if (what != "drop")
        return;
    // The one that gets it may open a dialog and stay there, while the next thing is dragged in.
    const std::unique_ptr<QMimeData> data = std::move(dragged);
    dragWindow = nullptr;
    if (answer.isAccepted()) {
        touched(under);
        QWindowSystemInterface::handleDrop(window, data.get(), where, can, Qt::NoButton, modifiers);
    } else {
        QWindowSystemInterface::handleDrag(window, nullptr, QPoint(), Qt::IgnoreAction, {}, {});
    }
}

// ---- The pointer's shape

void ShineCursor::changeCursor(QCursor *cursor, QWindow *window)
{
    ShineWindow *w = shine(window);
    if (!w)
        return;
    const char *name = "default";
    QImage picture;
    switch (cursor ? cursor->shape() : Qt::ArrowCursor) {
    case Qt::ArrowCursor: break;
    case Qt::UpArrowCursor: name = "n-resize"; break;
    case Qt::CrossCursor: name = "crosshair"; break;
    case Qt::WaitCursor: name = "wait"; break;
    case Qt::IBeamCursor: name = "text"; break;
    case Qt::SizeVerCursor: name = "ns-resize"; break;
    case Qt::SizeHorCursor: name = "ew-resize"; break;
    case Qt::SizeBDiagCursor: name = "nesw-resize"; break;
    case Qt::SizeFDiagCursor: name = "nwse-resize"; break;
    case Qt::SizeAllCursor: name = "move"; break;
    case Qt::BlankCursor: name = "none"; break;
    case Qt::SplitVCursor: name = "row-resize"; break;
    case Qt::SplitHCursor: name = "col-resize"; break;
    case Qt::PointingHandCursor: name = "pointer"; break;
    case Qt::ForbiddenCursor: name = "not-allowed"; break;
    case Qt::WhatsThisCursor: name = "help"; break;
    case Qt::BusyCursor: name = "progress"; break;
    case Qt::OpenHandCursor: name = "grab"; break;
    case Qt::ClosedHandCursor: name = "grabbing"; break;
    case Qt::DragCopyCursor: name = "copy"; break;
    case Qt::DragMoveCursor: name = "default"; break;
    case Qt::DragLinkCursor: name = "alias"; break;
    default: picture = cursor->pixmap().toImage(); break;
    }
    if (cursor && cursor->shape() == Qt::BitmapCursor && picture.isNull() && !cursor->bitmap().isNull()) {
        // Two pictures of black and white: one with the shape, one with what is seen of it.
        const QImage shape = cursor->bitmap().toImage().convertToFormat(QImage::Format_Mono), seen = cursor->mask().toImage().convertToFormat(QImage::Format_Mono);
        picture = QImage(shape.size(), QImage::Format_ARGB32);
        for (int y = 0; y < picture.height(); ++y)
            for (int x = 0; x < picture.width(); ++x)
                picture.setPixel(x, y, !seen.rect().contains(x, y) || seen.pixelIndex(x, y) ? (shape.pixelIndex(x, y) ? 0xff000000 : 0xffffffff) : 0);
    }
    if (picture.isNull()) {
        page().call<void>("cursor", w->id, val(name));
        return;
    }
    QByteArray png;
    QBuffer to(&png);
    const qreal sharp = picture.devicePixelRatio();
    picture.setDevicePixelRatio(1);
    picture.save(&to, "PNG");
    const QPoint hot = cursor->hotSpot();
    page().call<void>("cursor", w->id, js(QStringLiteral("image-set(url(data:image/png;base64,%1) %2x) %3 %4, default")
        .arg(QString::fromLatin1(png.toBase64())).arg(sharp).arg(hot.x()).arg(hot.y())));
}

QPoint ShineCursor::pos() const { return desk() ? desk()->pointer.toPoint() : QPoint(); }

void ShineCursor::setPos(const QPoint &at)
{
    desk()->pointer = at;                    // a page can't move the real one
    desk()->look();
}

QT_END_NAMESPACE
