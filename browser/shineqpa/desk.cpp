// The order of the windows, which one is active, the screens, and what the page reports.
#include "desk.h"
#include "voice.h"
#include "carry.h"
#include "input.h"
#include "theme.h"
#include <QtCore/private/qwasmsuspendresumecontrol_p.h>
#include <algorithm>

QT_BEGIN_NAMESPACE

ShineDesk *ShineDesk::self = nullptr;

val page()
{
    static const val kept = val::module_property("shineDesk");
    return kept;
}
val js(const QString &text) { return val(text.toStdU16String()); }
QString qt(const val &text) { return text.isUndefined() || text.isNull() ? QString() : QString::fromStdU16String(text.as<std::u16string>()); }

ShineDesk::ShineDesk() { self = this; }

ShineDesk::~ShineDesk()
{
    page().call<void>("stop");
    if (ear)
        QWasmSuspendResumeControl::get()->removeEventHandler(ear);
    while (!screens.isEmpty())
        QWindowSystemInterface::handleScreenRemoved(screens.takeLast());
    self = nullptr;
}

void ShineDesk::begin()
{
    auto *control = QWasmSuspendResumeControl::get();
    ear = control->registerEventHandler([this](val) { hear(); });
    const val first = page().call<val>("start", control->jsEventHandlerAt(ear));
    const int count = first["length"].as<int>();
    for (int i = 0; i < count; ++i) {
        screens.append(new ShineScreen(first[i]));
        QWindowSystemInterface::handleScreenAdded(screens.last(), i == 0);
    }
    awake = page()["awake"].as<bool>();
    touchscreen = new QPointingDevice(QStringLiteral("touch"), 11, QInputDevice::DeviceType::TouchScreen, QPointingDevice::PointerType::Finger,
        QInputDevice::Capability::Position | QInputDevice::Capability::Area | QInputDevice::Capability::Pressure | QInputDevice::Capability::NormalizedPosition, 10, 0);
    const auto can = QInputDevice::Capability::Position | QInputDevice::Capability::Pressure | QInputDevice::Capability::XTilt | QInputDevice::Capability::YTilt
        | QInputDevice::Capability::Rotation | QInputDevice::Capability::TangentialPressure | QInputDevice::Capability::Hover | QInputDevice::Capability::MouseEmulation;
    pen = new QPointingDevice(QStringLiteral("pen"), 12, QInputDevice::DeviceType::Stylus, QPointingDevice::PointerType::Pen, can, 1, 3, QString(), QPointingDeviceUniqueId::fromNumericId(12));
    eraser = new QPointingDevice(QStringLiteral("eraser"), 13, QInputDevice::DeviceType::Stylus, QPointingDevice::PointerType::Eraser, can, 1, 3, QString(), QPointingDeviceUniqueId::fromNumericId(13));
    for (QPointingDevice *one : {touchscreen, pen, eraser})
        QWindowSystemInterface::registerInputDevice(one);
    QWindowSystemInterfacePrivate::TabletEvent::setPlatformSynthesizesMouse(false);
}

void ShineDesk::hear()
{
    const val r = page().call<val>("take");
    if (r.isUndefined())
        return;
    const std::string kind = r["k"].as<std::string>();
    if (kind == "pointer") onPointer(r);
    else if (kind == "wheel") onWheel(r);
    else if (kind == "leave") { if (!buttons) hover(nullptr); }
    else if (kind == "key") onKey(r);
    else if (kind == "compose") onCompose(r);
    else if (kind == "screen") onScreen(r);
    else if (kind == "awake") onAwake(r["on"].as<bool>());
    else if (kind == "scheme") theme->sees(r["dark"].as<bool>());
    else if (kind == "clip") clipboard->came(r["items"]);
    else if (kind == "drag") onDrag(r);
    else if (kind == "voice") voice->hear(r);
}

// ---- Screens

void ShineScreen::take(const val &r)
{
    area = QRect(int(number(r, "left")), 0, qMax(1, int(number(r, "width"))), qMax(1, int(number(r, "height"))));
    ratio = number(r, "ratio");
}

QWindow *ShineScreen::topLevelAt(const QPoint &at) const
{
    ShineWindow *w = desk()->at(at);
    return w ? w->window() : nullptr;
}

QList<QPlatformScreen *> ShineScreen::virtualSiblings() const
{
    QList<QPlatformScreen *> all;
    for (ShineScreen *s : desk()->screens)
        all.append(s);
    if (!all.contains(this))
        all.append(const_cast<ShineScreen *>(this));
    return all;
}

ShineScreen *ShineDesk::screenFor(int id) const
{
    for (ShineScreen *s : screens)
        if (s->id == id)
            return s;
    return nullptr;
}

void ShineDesk::onScreen(const val &r)
{
    const std::string what = r["what"].as<std::string>();
    ShineScreen *screen = screenFor(int(number(r, "id")));
    if (what == "add") {
        if (screen)
            return;
        screens.append(new ShineScreen(r));
        QWindowSystemInterface::handleScreenAdded(screens.last());
        return;
    }
    if (!screen)
        return;
    if (what == "remove") {
        if (screens.size() < 2)
            return;
        screens.removeOne(screen);
        for (ShineWindow *w : QList<ShineWindow *>(ordered))
            if (w->isTop() && w->on() == screen)
                page().call<void>("nest", w->id, 0, screens.first()->id);
        QWindowSystemInterface::handleScreenRemoved(screen);           // Qt moves its windows to another one
        for (ShineWindow *w : QList<ShineWindow *>(ordered))
            if (w->isTop() && screens.contains(w->on()))
                w->setWindowState(w->window()->windowStates());
        return;
    }
    const QRect old = screen->area;
    const qreal before = screen->ratio;
    screen->take(r);
    if (old == screen->area && before == screen->ratio)
        return;
    if (before != screen->ratio)
        QWindowSystemInterface::handleScreenLogicalDotsPerInchChange(screen->screen(), 96 * screen->factor(), 96 * screen->factor());
    QWindowSystemInterface::handleScreenGeometryChange(screen->screen(), screen->area, screen->area);
    const qreal grow = screen->factor() / qMax<qreal>(1, before);
    for (ShineWindow *w : QList<ShineWindow *>(ordered)) {
        if (!w->isTop() || w->on() != screen)
            continue;
        const Qt::WindowStates state = w->window()->windowStates();
        if (state & (Qt::WindowMaximized | Qt::WindowFullScreen)) {
            w->setWindowState(state);
            continue;
        }
        QRect g = w->geometry();
        if (grow != 1)
            g = QRect(screen->area.topLeft() + ((g.topLeft() - old.topLeft()) * grow), (QSizeF(g.size()) * grow).toSize());
        // It keeps its size, and stays where it can be reached.
        const int some = qRound(80 * screen->ratio);
        if (old.intersects(w->geometry())) {
            g.moveLeft(qBound(screen->area.left() + some - g.width(), g.left(), qMax(screen->area.left(), screen->area.right() - some)));
            g.moveTop(qBound(screen->area.top() + w->frameMargins().top(), g.top(), qMax(screen->area.top() + w->frameMargins().top(), screen->area.bottom() - some)));
        }
        w->setWindowFlags(w->window()->flags());                       // the frame's own thickness
        w->canvas = QSize();
        w->place(g);
        if (w->shown && grow != 1)
            QWindowSystemInterface::handleExposeEvent(w->window(), QRect(QPoint(), g.size()));
    }
}

// ---- Order

void ShineDesk::add(ShineWindow *window)
{
    windows.insert(window->id, window);
    window->turn = ++turns;
    ordered.append(window);
    stale = true;
}

void ShineDesk::remove(ShineWindow *window)
{
    windows.remove(window->id);
    ordered.removeOne(window);
    history.removeOne(window);
}

void ShineDesk::raise(ShineWindow *window, bool top)
{
    if (top) {
        // The window it belongs to comes along, or a dialog would come up over a stranger.
        for (ShineWindow *w = window; w; w = w->above())
            w->turn = turns + 1;
        window->turn = ++turns;
    } else {
        window->turn = -(++turns);
    }
    order();
}

void ShineDesk::order()
{
    QList<ShineWindow *> all = windows.values(), sorted;
    std::sort(all.begin(), all.end(), [](ShineWindow *a, ShineWindow *b) { return a->turn != b->turn ? a->turn < b->turn : a->id < b->id; });
    QHash<ShineWindow *, QList<ShineWindow *>> children;
    QHash<ShineWindow *, int> layers;
    for (ShineWindow *w : std::as_const(all))
        children[w->isTop() ? w->above() : nullptr].append(w);
    const auto walk = [&](auto &&again, ShineWindow *of, int least) -> void {
        for (ShineWindow *w : children.value(of)) {
            if (layers.contains(w))
                continue;
            layers.insert(w, qMax(least, w->layer()));
            sorted.append(w);
            again(again, w, layers.value(w));
        }
    };
    walk(walk, nullptr, 0);
    std::stable_sort(sorted.begin(), sorted.end(), [&](ShineWindow *a, ShineWindow *b) { return layers.value(a) < layers.value(b); });
    for (ShineWindow *w : std::as_const(all))
        if (!layers.contains(w))
            sorted.append(w);
    if (sorted == ordered && !stale)
        return;
    ordered = sorted;
    stale = false;
    val ids = val::array();
    for (int i = 0; i < ordered.size(); ++i)
        ids.set(i, ordered.at(i)->id);
    page().call<void>("order", ids);
}

ShineWindow *ShineDesk::at(const QPointF &global, ShineWindow::Part *part, Qt::Edges *edges) const
{
    for (auto it = ordered.crbegin(); it != ordered.crend(); ++it) {
        ShineWindow *w = *it;
        if (!w->isTop() || !w->shown || (w->window()->flags() & Qt::WindowTransparentForInput))
            continue;
        if (const auto found = w->partAt(global, edges)) {
            if (part)
                *part = found;
            else if (found != ShineWindow::Inside)
                return nullptr;
            return w;
        }
    }
    if (part)
        *part = ShineWindow::Nowhere;
    return nullptr;
}

ShineWindow *ShineDesk::popup() const
{
    for (auto it = ordered.crbegin(); it != ordered.crend(); ++it)
        if ((*it)->shown && (*it)->isPopup())
            return *it;
    return nullptr;
}

// ---- The active window

void ShineDesk::activate(ShineWindow *window)
{
    if (window) {
        history.removeOne(window);
        history.append(window);
    }
    if (active != window) {
        page().call<void>("light", window ? window->id : 0);
        active = window;
    }
    if (window)
        page().call<void>("listen");
    if (awake)
        QWindowSystemInterface::handleFocusWindowChanged(window ? window->window() : nullptr, Qt::ActiveWindowFocusReason);
}

void ShineDesk::gone(ShineWindow *window)
{
    history.removeOne(window);
    if (hovered == window->window())
        hovered = nullptr;
    if (held == window->window())
        held = nullptr;
    if (active == window) {
        ShineWindow *next = nullptr;
        for (auto it = history.crbegin(); it != history.crend() && !next; ++it)
            if ((*it)->shown && !(*it)->blocked())
                next = *it;
        activate(next);
    }
    page().call<void>("popped", bool(popup()));
    look();
}

void ShineDesk::onAwake(bool on)
{
    if (on == awake)
        return;
    awake = on;
    if (on) {
        QWindowSystemInterface::handleApplicationStateChanged(Qt::ApplicationActive);
        if (active)
            QWindowSystemInterface::handleFocusWindowChanged(active->window(), Qt::ActiveWindowFocusReason);
    } else {
        QWindowSystemInterface::handleFocusWindowChanged(nullptr, Qt::ActiveWindowFocusReason);
        QWindowSystemInterface::handleApplicationStateChanged(Qt::ApplicationInactive);
    }
}

QT_END_NAMESPACE
