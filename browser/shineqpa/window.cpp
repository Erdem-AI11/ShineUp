// A window: an element of the page, with a frame of ours where Qt asks for one.
#include "desk.h"
#include "paint.h"
#include <QtCore/qbuffer.h>
#include <QtCore/private/qwasmsuspendresumecontrol_p.h>
#include <QtGui/qicon.h>

QT_BEGIN_NAMESPACE

static int nextId = 0;
static constexpr int TitleHeight = 32, CloseWidth = 44, Grip = 5;      // in the page's units

ShineWindow::ShineWindow(QWindow *window) : QPlatformWindow(window), id(++nextId)
{
    page().call<void>("open", id);
    desk()->add(this);
}

void ShineWindow::initialize()
{
    QWindow *w = window();
    states = w->windowStates() & ~Qt::WindowMinimized;
    page().call<void>("nest", id, isTop() ? 0 : static_cast<ShineWindow *>(QPlatformWindow::parent())->id, on()->id);
    frame = framed(states);
    const qreal f = on()->factor();
    QRect rect = isTop() ? initialGeometry(w, windowGeometry(), qRound(160 * f), qRound(160 * f)) : windowGeometry();
    if (isTop() && QWindowPrivate::get(w)->positionPolicy == QWindowPrivate::WindowFrameInclusive)
        rect.translate(frame.left(), frame.top());
    else if (isTop() && frame.top() && rect.top() - frame.top() < on()->area.top() && on()->area.intersects(rect))
        rect.moveTop(on()->area.top() + frame.top());                  // a title bar out of reach helps nobody
    normal = rect;
    if (rect.size().isEmpty())
        rect.setSize(rect.size().expandedTo(QSize(1, 1)));
    QPlatformWindow::setGeometry(rect);
    if (states & (Qt::WindowMaximized | Qt::WindowFullScreen))
        fit();
    layOut();
    dress();
    setWindowTitle(w->title());
    setWindowIcon(w->icon());
    if (w->opacity() < 1)
        setOpacity(w->opacity());
    if (!w->mask().isEmpty())
        setMask(QHighDpi::toNativeLocalRegion(w->mask(), w));
    // Qt hears of a place found here when the window is shown: told now, a widget would take it for the size somebody gave it.
    news = geometry() != windowGeometry();
}

ShineWindow::~ShineWindow()
{
    if (drawing)
        QWasmAnimationFrameMultiHandler::instance()->unregisterDrawCallback(drawing);
    if (!desk())
        return;
    shown = false;
    desk()->gone(this);
    desk()->remove(this);
    page().call<void>("close", id);
}

QMargins ShineWindow::framed(Qt::WindowStates state) const
{
    const Qt::WindowFlags flags = window()->flags();
    const auto type = window()->type();
    if (!isTop() || (state & Qt::WindowFullScreen) || (flags & (Qt::FramelessWindowHint | Qt::BypassWindowManagerHint))
        || !(type == Qt::Window || type == Qt::Dialog || type == Qt::Tool || type == Qt::Sheet))
        return {};
    const qreal ratio = on()->ratio;
    const int line = qMax(1, qRound(ratio));
    const bool title = !(flags & Qt::CustomizeWindowHint) || (flags & Qt::WindowTitleHint);
    return QMargins(line, line + (title ? qRound(TitleHeight * ratio) : 0), line, line);
}

bool ShineWindow::resizable() const
{
    if (!frame.top() || (window()->flags() & Qt::MSWindowsFixedSizeDialogHint) || (states & (Qt::WindowMaximized | Qt::WindowFullScreen)))
        return false;
    const QSize least = windowMinimumSize(), most = windowMaximumSize();
    return least.width() < most.width() || least.height() < most.height();
}

void ShineWindow::layOut()
{
    const QRect g = geometry();
    const QPoint at = isTop() ? g.topLeft() - on()->area.topLeft() : g.topLeft();
    page().call<void>("place", id, at.x(), at.y(), g.width(), g.height(), frame.left(), frame.top());
}

void ShineWindow::dress()
{
    const Qt::WindowFlags flags = window()->flags();
    const bool closes = !(flags & Qt::CustomizeWindowHint) || (flags & Qt::WindowCloseButtonHint);
    const char now[] = {char(frame.top() ? 1 : 0), char(frame.top() > frame.left() ? 1 : 0), char(closes ? 1 : 0), char(resizable() ? 1 : 0),
                        char(flags & Qt::WindowTransparentForInput ? 1 : 0), char(states & (Qt::WindowMaximized | Qt::WindowFullScreen) ? 1 : 0)};
    const QByteArray key(now, sizeof now);
    if (key == dressed)
        return;
    dressed = key;
    page().call<void>("dress", id, bool(now[0]), bool(now[1]), bool(now[2]), bool(now[3]), bool(now[4]), bool(now[5]));
}

void ShineWindow::place(const QRect &wanted)
{
    const QRect old = geometry();
    const QRect rect(wanted.topLeft(), wanted.size().expandedTo(QSize(1, 1)));
    QPlatformWindow::setGeometry(rect);
    if (isTop()) {
        QPlatformScreen *there = screenForGeometry(rect);
        if (there && there != screen()) {
            QWindowSystemInterface::handleWindowScreenChanged(window(), there->screen());
            page().call<void>("nest", id, 0, on()->id);
            frame = framed(states);
        }
    }
    layOut();
    // While hidden, a widget may have been moved here and resized only in its own books: reporting our size would undo that.
    news = !shown;
    if (shown)
        QWindowSystemInterface::handleGeometryChange(window(), rect);
    if (shown && rect.size() != old.size())
        QWindowSystemInterface::handleExposeEvent(window(), QRect(QPoint(), rect.size()));
}

void ShineWindow::setGeometry(const QRect &rect)
{
    QRect to = rect;
    if (isTop() && QWindowPrivate::get(window())->positionPolicy == QWindowPrivate::WindowFrameInclusive)
        to.translate(frame.left(), frame.top());
    normal = to;
    if (states & (Qt::WindowMaximized | Qt::WindowFullScreen))
        return;
    place(to);
    desk()->look();
}

void ShineWindow::fit()
{
    const QRect whole = on()->area;
    frame = framed(states);
    if (states & Qt::WindowFullScreen)
        QPlatformWindow::setGeometry(whole);
    else if (states & Qt::WindowMaximized)
        QPlatformWindow::setGeometry(whole.marginsRemoved(frame));
    else
        QPlatformWindow::setGeometry(normal);
}

void ShineWindow::setWindowState(Qt::WindowStates state)
{
    state &= ~Qt::WindowMinimized;           // there is no taskbar to bring it back from
    const QRect old = geometry();
    if (!(states & (Qt::WindowMaximized | Qt::WindowFullScreen)))
        normal = old;
    states = state;
    fit();
    const QRect now = geometry();
    layOut();
    dress();
    QWindowSystemInterface::handleWindowStateChanged(window(), state);
    if (now != old)
        QWindowSystemInterface::handleGeometryChange(window(), now);
    if (shown && now.size() != old.size())
        QWindowSystemInterface::handleExposeEvent(window(), QRect(QPoint(), now.size()));
    desk()->look();
}

void ShineWindow::setWindowFlags(Qt::WindowFlags)
{
    const QMargins old = frame;
    frame = framed(states);
    if (old != frame && (states & Qt::WindowMaximized))
        place(on()->area.marginsRemoved(frame));
    layOut();
    dress();
    desk()->order();
}

void ShineWindow::setParent(const QPlatformWindow *parent)
{
    page().call<void>("nest", id, parent ? static_cast<const ShineWindow *>(parent)->id : 0, on()->id);
    frame = framed(states);
    layOut();
    dress();
    desk()->order();
}

void ShineWindow::setVisible(bool on)
{
    if (on == shown)
        return;
    shown = on;
    if (!on) {
        page().call<void>("show", id, false);
        QWindowSystemInterface::handleExposeEvent(window(), QRegion());
        desk()->gone(this);
        return;
    }
    if (std::exchange(news, false))
        QWindowSystemInterface::handleGeometryChange(window(), geometry());
    dress();
    desk()->raise(this);
    if (isPopup())
        desk()->look();                      // a button that opened it must not stay lit
    QWindowSystemInterface::handleExposeEvent(window(), QRect(QPoint(), geometry().size()));
    if (!shown)
        return;
    page().call<void>("show", id, true);
    if (takesFocus() && !window()->property("_q_showWithoutActivating").toBool())
        desk()->activate(this);
    desk()->look();
}

bool ShineWindow::takesFocus() const
{
    const auto type = window()->type();
    return isTop() && type != Qt::ToolTip && type != Qt::SplashScreen && type != Qt::Popup && type != Qt::Desktop
        && !(window()->flags() & (Qt::WindowDoesNotAcceptFocus | Qt::WindowTransparentForInput));
}

bool ShineWindow::isActive() const
{
    for (const QPlatformWindow *w = this; w; w = w->parent())
        if (w == desk()->active)
            return true;
    return false;
}

void ShineWindow::requestActivateWindow()
{
    ShineWindow *top = this;
    while (top->QPlatformWindow::parent())
        top = static_cast<ShineWindow *>(top->QPlatformWindow::parent());
    if (top->shown && !top->blocked())
        desk()->activate(top);
}

ShineWindow *ShineWindow::above() const
{
    QWindow *owner = window()->transientParent();
    while (owner && owner->parent())
        owner = owner->parent();
    ShineWindow *w = shine(owner);
    return w && w != this && w->shown ? w : nullptr;
}

int ShineWindow::layer() const
{
    const auto type = window()->type();
    if (type == Qt::Popup || type == Qt::ToolTip)
        return 3;
    if (window()->flags() & Qt::WindowStaysOnTopHint || type == Qt::SplashScreen)
        return 2;
    return window()->flags() & Qt::WindowStaysOnBottomHint ? 0 : 1;
}

void ShineWindow::raise() { desk()->raise(this); }
void ShineWindow::lower() { desk()->raise(this, false); }

void ShineWindow::setWindowTitle(const QString &title)
{
    page().call<void>("title", id, js(formatWindowTitle(title, QStringLiteral(" - "))));
}

void ShineWindow::setWindowIcon(const QIcon &icon)
{
    if (!isTop())
        return;
    const QIcon &use = icon.isNull() ? QGuiApplication::windowIcon() : icon;
    QByteArray bytes;
    if (!use.isNull()) {
        QBuffer to(&bytes);
        const int side = qRound(16 * on()->ratio);
        use.pixmap(QSize(side, side), 1).toImage().save(&to, "PNG");
    }
    page().call<void>("icon", id, bytes.isEmpty() ? val("") : val("data:image/png;base64," + bytes.toBase64().toStdString()));
}

void ShineWindow::setOpacity(qreal level)
{
    opacity = level;
    page().call<void>("fade", id, level);
}

void ShineWindow::setMask(const QRegion &region)
{
    mask = region;
    QString path;
    const qreal u = 1 / on()->ratio;
    for (const QRect &r : region)
        path += QStringLiteral("M%1 %2h%3v%4h-%3z").arg(r.x() * u).arg(r.y() * u).arg(r.width() * u).arg(r.height() * u);
    page().call<void>("mask", id, js(path));
}

void ShineWindow::requestUpdate()
{
    if (drawing)
        return;
    drawing = QWasmAnimationFrameMultiHandler::instance()->registerDrawCallback([this](double) {
        drawing = 0;
        if (hasPendingUpdateRequest())
            deliverUpdateRequest();
    });
}

bool ShineWindow::startSystemMove() { return desk()->carry(this, {}); }
bool ShineWindow::startSystemResize(Qt::Edges edges) { return desk()->carry(this, edges); }

ShineWindow::Part ShineWindow::partAt(const QPointF &global, Qt::Edges *edges) const
{
    const QRectF inner(QPointF(geometry().topLeft()), QSizeF(geometry().size()));
    if (global.x() >= inner.left() && global.x() < inner.right() && global.y() >= inner.top() && global.y() < inner.bottom())
        return mask.isEmpty() || mask.contains((global - inner.topLeft()).toPoint()) ? Inside : Nowhere;
    if (!frame.top())
        return Nowhere;
    const QRectF outer = inner.marginsAdded(QMarginsF(frame));
    const qreal ratio = on()->ratio, reach = resizable() ? Grip * ratio : 0;
    if (!outer.adjusted(-reach, -reach, reach, reach).contains(global))
        return Nowhere;
    if (reach) {
        Qt::Edges near;
        const qreal corner = 12 * ratio;
        const bool l = global.x() < outer.left() + frame.left(), r = global.x() >= outer.right() - frame.right();
        const bool t = global.y() < outer.top() + frame.left(), b = global.y() >= outer.bottom() - frame.bottom();
        if (l || r || t || b) {
            if (l || (!r && global.x() < outer.left() + corner)) near |= Qt::LeftEdge;
            if (r || (!l && global.x() > outer.right() - corner)) near |= Qt::RightEdge;
            if (t || (!b && global.y() < outer.top() + corner)) near |= Qt::TopEdge;
            if (b || (!t && global.y() > outer.bottom() - corner)) near |= Qt::BottomEdge;
            if (edges)
                *edges = near;
            return Edge;
        }
    }
    const Qt::WindowFlags flags = window()->flags();
    const bool closes = !(flags & Qt::CustomizeWindowHint) || (flags & Qt::WindowCloseButtonHint);
    return closes && global.x() >= inner.right() - CloseWidth * ratio ? Close : Title;
}

QT_END_NAMESPACE
