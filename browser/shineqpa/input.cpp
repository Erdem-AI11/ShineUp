// Pointer, fingers, pen, wheel, keys and input methods: from the page's records to Qt's events.
#include "input.h"
#include "desk.h"
#include <QtGui/qevent.h>
#include <QtGui/qtextformat.h>
#include <cmath>

QT_BEGIN_NAMESPACE
using namespace Qt::StringLiterals;

static Qt::KeyboardModifiers modifiersOf(const val &r)
{
    const int m = r["mods"].as<int>();       // 1 shift, 2 control, 4 alt, 8 meta, 16 keypad: desk.js
    Qt::KeyboardModifiers all;
    all.setFlag(Qt::ShiftModifier, m & 1);
    all.setFlag(Qt::ControlModifier, m & 2);
    all.setFlag(Qt::AltModifier, m & 4);
    all.setFlag(Qt::MetaModifier, m & 8);
    all.setFlag(Qt::KeypadModifier, m & 16);
    return all;
}

QPointF ShineDesk::global(const val &r) const
{
    ShineScreen *s = screenFor(int(number(r, "screen")));
    const QPointF at(number(r, "x"), number(r, "y"));
    return s ? at + s->area.topLeft() : at;
}

static QPointF inside(QWindow *window, const QPointF &global)
{
    return window->handle() ? window->handle()->mapFromGlobalF(global) : global;
}

// ---- What lies under the pointer

void ShineDesk::hover(ShineWindow *window)
{
    if (window) {
        const ShineWindow *open = popup();
        bool ours = !open || window->isPopup();
        for (ShineWindow *w = window; !ours && w; w = w->above())
            ours = w->isPopup();
        if (!ours || window->blocked())
            window = nullptr;
    }
    QWindow *now = window ? window->window() : nullptr, *before = hovered;
    if (now == before)
        return;
    hovered = now;
    if (before && before->handle())
        QWindowSystemInterface::handleLeaveEvent(before);
    if (now && now == hovered && now->handle())
        QWindowSystemInterface::handleEnterEvent(now, inside(now, pointer), pointer);
}

void ShineDesk::look()
{
    if (looking)
        return;
    looking = true;
    page().call<void>("popped", bool(popup()));
    if (popup() && hovered && !shine(hovered)->isPopup())
        hover(nullptr);
    if (!buttons && page()["over"].as<bool>())
        hover(at(pointer));
    looking = false;
}

// A press makes the window the active one and brings it to the front.
void ShineDesk::touched(ShineWindow *window)
{
    if (!window || window->blocked() || window->isPopup())
        return;
    if (window->isTop() && !popup() && ordered.last() != window)
        raise(window);
    if (window != active && window->takesFocus())
        activate(window);
    else
        page().call<void>("listen");
}

bool ShineDesk::carry(ShineWindow *window, Qt::Edges edges)
{
    if (!buttons && !fingers.size())
        return false;
    carried = {window->window(), edges, pointer, window->geometry(), true};
    page().call<void>("grip", int(edges), true);
    return true;
}

void ShineDesk::drag()
{
    ShineWindow *w = shine(carried.window);
    if (!w) {
        carried.window = nullptr;
        return;
    }
    const QPoint by = (pointer - carried.from).toPoint();
    QRect g = carried.was;
    if (!carried.edges) {
        if (w->window()->windowStates() & (Qt::WindowMaximized | Qt::WindowFullScreen))
            return;
        g.translate(by);
        if (w->frameMargins().top())
            for (const ShineScreen *s : std::as_const(screens))
                if (s->area.contains(pointer.toPoint()))
                    g.moveTop(qMax(g.top(), s->area.top() + w->frameMargins().top()));
    } else {
        const QSize least = w->windowMinimumSize().expandedTo(QSize(40, 24)), most = w->windowMaximumSize().expandedTo(least);
        if (carried.edges & Qt::LeftEdge) g.setLeft(g.right() + 1 - qBound(least.width(), g.width() - by.x(), most.width()));
        if (carried.edges & Qt::RightEdge) g.setWidth(qBound(least.width(), g.width() + by.x(), most.width()));
        if (carried.edges & Qt::TopEdge) g.setTop(g.bottom() + 1 - qBound(least.height(), g.height() - by.y(), most.height()));
        if (carried.edges & Qt::BottomEdge) g.setHeight(qBound(least.height(), g.height() + by.y(), most.height()));
    }
    if (g != w->geometry())
        w->place(g);
}

// ---- The mouse

void ShineDesk::onPointer(const val &r)
{
    const QByteArray what = QByteArray::fromStdString(r["what"].as<std::string>());
    const std::string by = r["by"].as<std::string>();
    const QPointF at = global(r);
    static ulong before = 0;                 // two presses in one millisecond are still a double click to Qt only if the clock moved
    const ulong time = before = qMax(ulong(number(r, "time")), before + (what == "down"));
    modifiers = modifiersOf(r);
    if (by == "touch")
        onTouch(r, at, what, time);
    else if (by == "pen")
        onPen(r, at, what, time);
    else
        onMouse(r, at, what, time);
}

void ShineDesk::onMouse(const val &r, const QPointF &at, const QByteArray &what, ulong time)
{
    pointer = at;
    const auto now = Qt::MouseButtons(r["buttons"].as<int>());
    if (what == "cancel") {                  // the browser took the pointer away: nothing is held any more
        while (buttons)
            release(Qt::MouseButton(int(buttons) & -int(buttons)), time);
        carried.window = nullptr;
        return;
    }
    // Which buttons changed is worked out here, so one that went up unseen is let go as well.
    const int up = buttons & ~now, down = now & ~buttons;
    if (!up && !down) {
        if (carried.window) {
            drag();
        } else if (held) {
            QWindowSystemInterface::handleMouseEvent(held, time, inside(held, at), at, buttons, Qt::NoButton, QEvent::MouseMove, modifiers);
        } else {
            ShineWindow *under = this->at(at);
            hover(under);
            if (!under)
                under = popup();
            if (under)
                QWindowSystemInterface::handleMouseEvent(under->window(), time, inside(under->window(), at), at, buttons, Qt::NoButton, QEvent::MouseMove, modifiers);
        }
        return;
    }
    for (int b = 1; b <= Qt::ForwardButton; b <<= 1)
        if (up & b)
            release(Qt::MouseButton(b), time);
    for (int b = 1; b <= Qt::ForwardButton; b <<= 1)
        if (down & b)
            press(Qt::MouseButton(b), time);
}

void ShineDesk::press(Qt::MouseButton button, ulong time)
{
    const bool first = !buttons;
    if (!first) {
        buttons |= button;
        if (held && !carried.window)
            QWindowSystemInterface::handleMouseEvent(held, time, inside(held, pointer), pointer, buttons, button, QEvent::MouseButtonPress, modifiers);
        return;
    }
    ShineWindow::Part part = ShineWindow::Nowhere;
    Qt::Edges edges;
    ShineWindow *under = at(pointer, &part, &edges), *open = popup();
    buttons = button;
    if (open && part != ShineWindow::Inside) {
        // A press beside everything, or on a frame, closes what is open.
        held = open->window();
        QWindowSystemInterface::handleMouseEvent(held, time, inside(held, pointer), pointer, buttons, button, QEvent::MouseButtonPress, modifiers);
        return;
    }
    if (!under) {
        page().call<void>("listen");
        return;
    }
    touched(under);
    if (part == ShineWindow::Inside) {
        held = under->window();
        hover(under);
        QWindowSystemInterface::handleMouseEvent(held, time, inside(held, pointer), pointer, buttons, button, QEvent::MouseButtonPress, modifiers);
    } else if (button == Qt::LeftButton && !under->blocked()) {
        if (part == ShineWindow::Close) {
            closing = under->window();
            return;
        }
        if (part == ShineWindow::Title && under->window()->flags() & Qt::WindowMaximizeButtonHint && under->window()->type() == Qt::Window && time - titleTime < 500) {
            titleTime = 0;
            QWindow *w = under->window();
            w->setWindowStates(w->windowStates() ^ Qt::WindowMaximized);
            return;
        }
        titleTime = time;
        if (part == ShineWindow::Title)
            edges = {};
        carry(under, edges);
        carried.told = false;
    }
}

void ShineDesk::release(Qt::MouseButton button, ulong time)
{
    buttons &= ~button;
    const QPointer<QWindow> to = held;
    if (!buttons)
        held = nullptr;
    if (carried.window && !buttons) {
        carried.window = nullptr;
        page().call<void>("grip", 0, false);
    }
    if (closing && button == Qt::LeftButton) {
        const QPointer<QWindow> window = std::exchange(closing, nullptr);
        ShineWindow::Part part;
        ShineWindow *under = at(pointer, &part);
        if (under && under->window() == window && part == ShineWindow::Close)
            QWindowSystemInterface::handleCloseEvent(window);
    } else if (to && to->handle()) {
        QWindowSystemInterface::handleMouseEvent(to, time, inside(to, pointer), pointer, buttons, button, QEvent::MouseButtonRelease, modifiers);
    }
    if (!buttons)
        look();
}

void ShineDesk::onWheel(const val &r)
{
    pointer = global(r);
    modifiers = modifiersOf(r);
    ShineWindow *under = held ? shine(held) : at(pointer), *open = popup();
    if (open && under && !under->isPopup() && under->above() != open)
        under = open;
    if (!under)
        return;
    const QPointF angle = QPointF(number(r, "ax"), number(r, "ay")) + spin;
    const QPoint steps(int(std::trunc(angle.x())), int(std::trunc(angle.y())));
    spin = angle - steps;
    const QPoint pixels(qRound(number(r, "px")), qRound(number(r, "py")));
    if (steps.isNull() && pixels.isNull())
        return;
    QWindow *to = under->window();
    QWindowSystemInterface::handleWheelEvent(to, ulong(number(r, "time")), inside(to, pointer), pointer, pixels, steps, modifiers);
}

// ---- Fingers and pen

void ShineDesk::onTouch(const val &r, const QPointF &at, const QByteArray &what, ulong time)
{
    const int id = int(number(r, "id"));
    using State = QEventPoint::State;
    if (what == "cancel") {
        fingers.clear();
        if (carried.window)
            carried.window = nullptr;
        if (fingerWindow)
            QWindowSystemInterface::handleTouchCancelEvent(fingerWindow, time, touchscreen, modifiers);
        fingerWindow = nullptr;
        return;
    }
    if (what == "down") {
        if (fingers.isEmpty()) {
            pointer = at;
            ShineWindow::Part part;
            Qt::Edges edges;
            ShineWindow *under = this->at(at, &part, &edges), *open = popup();
            fingerWindow = nullptr;
            if (part != ShineWindow::Inside || (open && open != under)) {
                // Frames, and presses that close a popup, act as the mouse's left button.
                press(Qt::LeftButton, time);
                fingers.insert(id, {});
                return;
            }
            touched(under);
            fingerWindow = under->window();
        }
    } else if (!fingers.contains(id)) {
        return;
    }
    if (carried.window || !fingerWindow) {
        pointer = at;
        if (what == "up") {
            fingers.remove(id);
            if (buttons && fingers.isEmpty())
                release(Qt::LeftButton, time);
            else if (fingers.isEmpty())
                carried.window = nullptr;
        } else if (carried.window) {
            drag();
        }
        if (!fingerWindow || what != "up")
            return;
    }
    ShineScreen *screen = static_cast<ShineScreen *>(fingerWindow->screen()->handle());
    QWindowSystemInterface::TouchPoint &point = fingers[id];
    const QSizeF size(qMax(1., number(r, "w")), qMax(1., number(r, "h")));
    point.id = id;
    point.area = QRectF(at - QPointF(size.width(), size.height()) / 2, size);
    point.normalPosition = QPointF((at.x() - screen->area.x()) / screen->area.width(), at.y() / screen->area.height());
    point.pressure = what == "up" ? 0 : qMax(.01, number(r, "pressure"));
    point.state = what == "down" ? State::Pressed : what == "up" ? State::Released : State::Updated;
    if (fingers.size() == 1)
        pointer = at;
    const auto all = fingers.values();
    if (what == "up")
        fingers.remove(id);
    else
        point.state = State::Stationary;
    const QPointer<QWindow> to = fingerWindow;
    if (fingers.isEmpty())
        fingerWindow = nullptr;
    QWindowSystemInterface::handleTouchEvent(to, time, touchscreen, all, modifiers);
}

void ShineDesk::onPen(const val &r, const QPointF &at, const QByteArray &what, ulong time)
{
    pointer = at;
    const int raw = what == "cancel" ? 0 : r["buttons"].as<int>();       // 32: the pen's other end
    const Qt::MouseButtons now = Qt::MouseButtons((raw & 7) | (raw & 32 ? 1 : 0));
    ShineWindow::Part part = ShineWindow::Nowhere;
    ShineWindow *under = this->at(at, &part);
    if (carried.window || (part != ShineWindow::Inside && !penWindow)) {
        onMouse(r, at, what, time);
        return;
    }
    if (now && !penWindow) {
        touched(under);
        penWindow = under->window();
    }
    QWindow *to = penWindow ? penWindow.data() : under ? under->window() : nullptr;
    if (!penWindow)
        hover(under);
    if (!now)
        penWindow = nullptr;
    buttons = now;
    if (to)
        QWindowSystemInterface::handleTabletEvent(to, time, raw & 32 ? eraser : pen, inside(to, at), at, now, now ? number(r, "pressure") : 0,
            number(r, "tiltX"), number(r, "tiltY"), number(r, "tangent"), number(r, "twist"), 0, modifiers);
}

// ---- Keys

static int keyOf(const QString &name, const QString &code, bool keypad, bool shift)
{
    static const QHash<QString, int> named = {
        {u"Enter"_s, Qt::Key_Return}, {u"Tab"_s, Qt::Key_Tab}, {u"Backspace"_s, Qt::Key_Backspace}, {u"Escape"_s, Qt::Key_Escape},
        {u"Delete"_s, Qt::Key_Delete}, {u"Insert"_s, Qt::Key_Insert}, {u"Home"_s, Qt::Key_Home}, {u"End"_s, Qt::Key_End},
        {u"PageUp"_s, Qt::Key_PageUp}, {u"PageDown"_s, Qt::Key_PageDown}, {u"ArrowLeft"_s, Qt::Key_Left}, {u"ArrowRight"_s, Qt::Key_Right},
        {u"ArrowUp"_s, Qt::Key_Up}, {u"ArrowDown"_s, Qt::Key_Down}, {u"Shift"_s, Qt::Key_Shift}, {u"Control"_s, Qt::Key_Control},
        {u"Alt"_s, Qt::Key_Alt}, {u"AltGraph"_s, Qt::Key_AltGr}, {u"Meta"_s, Qt::Key_Meta}, {u"CapsLock"_s, Qt::Key_CapsLock},
        {u"NumLock"_s, Qt::Key_NumLock}, {u"ScrollLock"_s, Qt::Key_ScrollLock}, {u"ContextMenu"_s, Qt::Key_Menu}, {u"Pause"_s, Qt::Key_Pause},
        {u"PrintScreen"_s, Qt::Key_Print}, {u"Clear"_s, Qt::Key_Clear}, {u"Help"_s, Qt::Key_Help}, {u"Undo"_s, Qt::Key_Undo},
        {u"Redo"_s, Qt::Key_Redo}, {u"Copy"_s, Qt::Key_Copy}, {u"Cut"_s, Qt::Key_Cut}, {u"Paste"_s, Qt::Key_Paste}, {u"Find"_s, Qt::Key_Find},
        {u"Open"_s, Qt::Key_Open}, {u"Save"_s, Qt::Key_Save}, {u"BrowserBack"_s, Qt::Key_Back}, {u"GoBack"_s, Qt::Key_Back},
        {u"BrowserForward"_s, Qt::Key_Forward}, {u"BrowserRefresh"_s, Qt::Key_Refresh}, {u"BrowserSearch"_s, Qt::Key_Search},
        {u"MediaPlayPause"_s, Qt::Key_MediaTogglePlayPause}, {u"MediaStop"_s, Qt::Key_MediaStop}, {u"MediaTrackNext"_s, Qt::Key_MediaNext},
        {u"MediaTrackPrevious"_s, Qt::Key_MediaPrevious}, {u"AudioVolumeUp"_s, Qt::Key_VolumeUp}, {u"AudioVolumeDown"_s, Qt::Key_VolumeDown},
        {u"AudioVolumeMute"_s, Qt::Key_VolumeMute}, {u"Select"_s, Qt::Key_Select}, {u"Cancel"_s, Qt::Key_Cancel}};
    if (const int key = named.value(name)) {
        if (key == Qt::Key_Return && keypad)
            return Qt::Key_Enter;
        return key == Qt::Key_Tab && shift ? int(Qt::Key_Backtab) : key;
    }
    if (name.size() > 1 && name.at(0) == u'F' && name.at(1).isDigit()) {
        const int n = QStringView(name).mid(1).toInt();
        return n >= 1 && n <= 35 ? Qt::Key_F1 + n - 1 : 0;
    }
    const auto points = name.toUcs4();
    Q_UNUSED(code);
    return points.size() == 1 ? int(QChar::toUpper(points.first())) : 0;
}

// The key that has this place on a Latin keyboard, for shortcuts.
static int latin(const QString &code)
{
    if (code.size() == 4 && code.startsWith(u"Key"))
        return code.at(3).unicode();
    if (code.size() == 6 && code.startsWith(u"Digit"))
        return code.at(5).unicode();
    static const QHash<QString, int> others = {{u"Minus"_s, '-'}, {u"Equal"_s, '='}, {u"Comma"_s, ','}, {u"Period"_s, '.'}, {u"Slash"_s, '/'},
        {u"Semicolon"_s, ';'}, {u"Quote"_s, '\''}, {u"BracketLeft"_s, '['}, {u"BracketRight"_s, ']'}, {u"Backslash"_s, '\\'}, {u"Backquote"_s, '`'}};
    return others.value(code);
}

void ShineDesk::onKey(const val &r)
{
    const QString name = qt(r["key"]), code = qt(r["code"]);
    const bool down = r["down"].as<bool>(), again = r["again"].as<bool>();
    modifiers = modifiersOf(r);
    int key = keyOf(name, code, modifiers & Qt::KeypadModifier, modifiers & Qt::ShiftModifier);
    if (!key)
        return;
    const int place = latin(code);
    const bool commands = modifiers & (Qt::ControlModifier | Qt::MetaModifier | Qt::AltModifier);
    if (commands && key > 0xff && key < 0x1000000 && place)       // a Cyrillic or Greek letter: the shortcut is the Latin one there
        key = place;
    QString text;
    if (name.toUcs4().size() == 1) {
        text = name;
        if (modifiers & Qt::ControlModifier)
            text = key >= 'A' && key <= 'Z' ? QString(QChar(key & 0x1f)) : QString();
    } else if (key == Qt::Key_Return || key == Qt::Key_Enter) {
        text = u"\r"_s;
    } else if (key == Qt::Key_Tab || key == Qt::Key_Backtab) {
        text = u"\t"_s;
    } else if (key == Qt::Key_Backspace) {
        text = u"\b"_s;
    } else if (key == Qt::Key_Escape) {
        text = u"\x1b"_s;
    } else if (key == Qt::Key_Delete) {
        text = u"\x7f"_s;
    }
    QWindow *to = QGuiApplication::focusWindow();
    if (!to) {                               // only a popup is open, say
        ShineWindow *open = popup();
        to = open ? open->window() : active ? active->window() : nullptr;
    }
    if (!to)
        return;
    QWindowSystemInterface::handleExtendedKeyEvent(to, ulong(number(r, "time")), down ? QEvent::KeyPress : QEvent::KeyRelease, key, modifiers,
        quint32(place), 0, 0, text, again);
    if (down && key == Qt::Key_Menu && (to = QGuiApplication::focusWindow())) {
        const QPoint where = inside(to, pointer).toPoint();
        QWindowSystemInterface::handleContextMenuEvent(to, false, where, pointer.toPoint(), modifiers);
    }
}

QList<QKeyCombination> ShineKeys::possibleKeyCombinations(const QKeyEvent *event) const
{
    const auto mods = event->modifiers() & ~Qt::KeypadModifier;
    const auto key = Qt::Key(event->key());
    QList<QKeyCombination> all{QKeyCombination(mods, key)};
    const auto also = [&](Qt::KeyboardModifiers m, Qt::Key k) {
        const QKeyCombination one(m, k);
        if (!all.contains(one))
            all.append(one);
    };
    const int place = int(event->nativeScanCode());
    const bool sign = key > ' ' && key < 0x1000000 && !QChar::isLetter(char32_t(key));
    if (mods & Qt::ShiftModifier) {
        if (sign)
            also(mods & ~Qt::ShiftModifier, key);                   // Shift+5 is "%" as well
        if (key == Qt::Key_Backtab)
            also(mods, Qt::Key_Tab), also(mods & ~Qt::ShiftModifier, key);
    }
    if (place && place != key && (sign || (place >= '0' && place <= '9')) && mods & ~Qt::ShiftModifier)
        also(mods, Qt::Key(place));
    return all;
}

// ---- Input methods

void ShineDesk::onCompose(const val &r)
{
    const std::string what = r["what"].as<std::string>();
    if (what == "draft")
        input->draft(qt(r["text"]), r["cursor"].as<int>());
    else
        input->done(qt(r["text"]));
}

void ShineInput::draft(const QString &text, int cursor)
{
    QObject *to = QGuiApplication::focusObject();
    if (!to || (text.isEmpty() && drafted.isEmpty()))
        return;
    drafted = text;
    QTextCharFormat line;
    line.setFontUnderline(true);
    QList<QInputMethodEvent::Attribute> look{{QInputMethodEvent::Cursor, cursor, 1}};
    if (!text.isEmpty())
        look.append({QInputMethodEvent::TextFormat, 0, int(text.size()), line});
    QInputMethodEvent event(text, look);
    QCoreApplication::sendEvent(to, &event);
}

void ShineInput::done(const QString &text)
{
    const bool had = !std::exchange(drafted, QString()).isEmpty();
    QObject *to = QGuiApplication::focusObject();
    if (!to || (text.isEmpty() && !had))
        return;
    QInputMethodEvent event;
    event.setCommitString(text);
    QCoreApplication::sendEvent(to, &event);
}

void ShineInput::commit()
{
    const QString text = drafted;
    page().call<void>("forget");
    if (!text.isEmpty())
        done(text);
}

void ShineInput::setFocusObject(QObject *)
{
    if (!drafted.isEmpty()) {
        drafted.clear();
        page().call<void>("forget");
    }
    update(Qt::ImQueryAll);
}

void ShineInput::update(Qt::InputMethodQueries queries)
{
    QObject *to = QGuiApplication::focusObject();
    QWindow *window = QGuiApplication::focusWindow();
    const bool on = to && window && inputMethodAccepted();
    if (queries & (Qt::ImEnabled | Qt::ImHints)) {
        const auto hints = on ? Qt::InputMethodHints(queryFocusObject(Qt::ImHints, QPointF()).toInt()) : Qt::InputMethodHints();
        const char *kind = !on ? "none" : hints & Qt::ImhEmailCharactersOnly ? "email" : hints & Qt::ImhUrlCharactersOnly ? "url"
            : hints & Qt::ImhDialableCharactersOnly ? "tel" : hints & Qt::ImhDigitsOnly ? "numeric" : hints & Qt::ImhFormattedNumbersOnly ? "decimal" : "text";
        page().call<void>("typing", val(kind), bool(hints & (Qt::ImhHiddenText | Qt::ImhSensitiveData)));
        if (!on && open)
            panel(false);
    }
    if (on && queries & Qt::ImCursorRectangle && window->handle()) {
        const QRectF at = QHighDpi::toNativePixels(cursorRectangle(), window);
        const QPointF place = window->handle()->mapToGlobalF(at.topLeft());
        auto *screen = static_cast<ShineScreen *>(window->screen()->handle());
        page().call<void>("caret", screen->id, place.x() - screen->area.x(), place.y() - screen->area.y(), at.height());
    }
}

void ShineInput::panel(bool on)
{
    page().call<void>("panel", on);
    if (open == on)
        return;
    open = on;
    emitInputPanelVisibleChanged();
}

QT_END_NAMESPACE
