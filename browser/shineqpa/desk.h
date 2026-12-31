// Shine Up's own window system for the browser. The page's half is desk.js.
// Everything here counts in the screen's real pixels; desk.js turns them into the page's units.
#pragma once
#include <QtCore/qhash.h>
#include <QtCore/qpointer.h>
#include <QtGui/qpointingdevice.h>
#include <QtGui/private/qguiapplication_p.h>
#include <QtGui/private/qhighdpiscaling_p.h>
#include <QtGui/private/qwindow_p.h>
#include <qpa/qplatformcursor.h>
#include <qpa/qplatformscreen.h>
#include <qpa/qplatformwindow.h>
#include <qpa/qwindowsysteminterface.h>
#include <emscripten/val.h>

QT_BEGIN_NAMESPACE

using emscripten::val;

class ShineWindow;
class ShineBacking;
class ShineClipboard;
class ShineTheme;
class ShineInput;
class ShineVoice;

val page();                                  // desk.js's object
val js(const QString &text);
QString qt(const val &text);
inline double number(const val &record, const char *name) { return record[name].as<double>(); }

class ShineCursor : public QPlatformCursor
{
public:
    void changeCursor(QCursor *cursor, QWindow *window) override;
    QPoint pos() const override;
    void setPos(const QPoint &pos) override;
};

class ShineScreen : public QPlatformScreen
{
public:
    explicit ShineScreen(const val &record) : id(int(number(record, "id"))) { take(record); }
    void take(const val &record);
    QRect geometry() const override { return area; }
    int depth() const override { return 32; }
    QImage::Format format() const override { return QImage::Format_RGB32; }
    QSizeF physicalSize() const override { return QSizeF(area.size()) / ratio / 96 * 25.4; }
    QDpi logicalDpi() const override { const qreal d = 96 * factor(); return {d, d}; }
    QDpi logicalBaseDpi() const override { return {96, 96}; }
    qreal devicePixelRatio() const override { return 1; }
    QString name() const override { return QStringLiteral("page-%1").arg(id); }
    QPlatformCursor *cursor() const override { return const_cast<ShineCursor *>(&arrow); }
    QWindow *topLevelAt(const QPoint &at) const override;
    QList<QPlatformScreen *> virtualSiblings() const override;
    QPixmap grabWindow(WId window, int x, int y, int width, int height) const override;
    qreal factor() const { return qMax<qreal>(1, ratio); }     // Qt never shrinks its interface

    const int id;
    QRect area;
    qreal ratio = 1;
private:
    ShineCursor arrow;
};

class ShineWindow : public QPlatformWindow
{
public:
    explicit ShineWindow(QWindow *window);
    ~ShineWindow() override;
    void initialize() override;

    void setGeometry(const QRect &rect) override;
    QRect normalGeometry() const override { return normal; }
    QMargins frameMargins() const override { return frame; }
    void setVisible(bool on) override;
    void setWindowFlags(Qt::WindowFlags flags) override;
    void setWindowState(Qt::WindowStates state) override;
    void setParent(const QPlatformWindow *parent) override;
    void setWindowTitle(const QString &title) override;
    void setWindowIcon(const QIcon &icon) override;
    void raise() override;
    void lower() override;
    void propagateSizeHints() override { dress(); }
    void setOpacity(qreal level) override;
    void setMask(const QRegion &region) override;
    void requestActivateWindow() override;
    void requestUpdate() override;
    bool setKeyboardGrabEnabled(bool) override { return true; }
    bool setMouseGrabEnabled(bool) override { return true; }
    bool startSystemMove() override;
    bool startSystemResize(Qt::Edges edges) override;
    WId winId() const override { return id; }
    bool isActive() const override;
    QSurfaceFormat format() const override { return window()->requestedFormat(); }

    enum Part { Nowhere, Inside, Title, Close, Edge };
    Part partAt(const QPointF &global, Qt::Edges *edges = nullptr) const;
    void place(const QRect &rect);           // moves it and tells Qt
    void fit();                              // the screen or the state changed
    void dress();                            // frame, grips, flags
    bool isTop() const { return !QPlatformWindow::parent(); }
    bool isPopup() const { return window()->type() == Qt::Popup; }
    bool takesFocus() const;
    bool resizable() const;
    bool blocked() const { return QWindowPrivate::get(window())->blockedByModalWindow; }
    ShineScreen *on() const { return static_cast<ShineScreen *>(screen()); }
    ShineWindow *above() const;              // the window it must stay in front of
    int layer() const;

    const int id;
    bool shown = false;
    qint64 turn = 0;                         // when it was last raised
    qreal opacity = 1;
    QRegion mask;
    QSize canvas;                            // the size the page's picture has now
    ShineBacking *backing = nullptr;
private:
    void layOut();
    QMargins framed(Qt::WindowStates state) const;
    QRect normal;
    QMargins frame;
    Qt::WindowStates states;
    QByteArray dressed;
    uint32_t drawing = 0;
    bool news = false;                       // Qt has not been told where it is
};

// The one that keeps all windows in order and hears what happens in the page.
class ShineDesk
{
public:
    ShineDesk();
    ~ShineDesk();
    void begin();
    static ShineDesk *get() { return self; }

    void add(ShineWindow *window);
    void remove(ShineWindow *window);
    void raise(ShineWindow *window, bool top = true);
    void order();
    ShineWindow *at(const QPointF &global, ShineWindow::Part *part = nullptr, Qt::Edges *edges = nullptr) const;
    ShineWindow *popup() const;
    ShineWindow *find(int id) const { return windows.value(id); }
    const QList<ShineWindow *> &stack() const { return ordered; }        // the lowest first
    ShineScreen *screenFor(int id) const;

    void activate(ShineWindow *window);
    void gone(ShineWindow *window);          // hidden or closed: focus and pointer go elsewhere
    void look();                             // what lies under the pointer may have changed
    bool carry(ShineWindow *window, Qt::Edges edges);

    QPointF pointer;
    Qt::MouseButtons buttons;
    Qt::KeyboardModifiers modifiers;
    ShineWindow *active = nullptr;
    QList<ShineScreen *> screens;
    ShineClipboard *clipboard = nullptr;
    ShineInput *input = nullptr;
    ShineTheme *theme = nullptr;
    ShineVoice *voice = nullptr;
    bool awake = true;                       // the page has the keyboard

private:
    void hear();
    void onPointer(const val &r);
    void onMouse(const val &r, const QPointF &at, const QByteArray &what, ulong time);
    void press(Qt::MouseButton button, ulong time);
    void release(Qt::MouseButton button, ulong time);
    void onTouch(const val &r, const QPointF &at, const QByteArray &what, ulong time);
    void onPen(const val &r, const QPointF &at, const QByteArray &what, ulong time);
    void onWheel(const val &r);
    void onKey(const val &r);
    void onCompose(const val &r);
    void onScreen(const val &r);
    void onAwake(bool on);
    void onDrag(const val &r);
    void hover(ShineWindow *window);
    void touched(ShineWindow *window);
    void drag();
    QPointF global(const val &r) const;

    static ShineDesk *self;
    uint32_t ear = 0;
    QHash<int, ShineWindow *> windows;
    QList<ShineWindow *> ordered, history;
    qint64 turns = 0;
    bool stale = true;                       // the page has not heard of a new window yet
    QPointer<QWindow> hovered, held;         // held: gets the pointer until every button is up
    struct { QPointer<QWindow> window; Qt::Edges edges; QPointF from; QRect was; bool told = false; } carried;
    QPointer<QWindow> closing;
    ulong titleTime = 0;
    QPointF spin;                            // parts of a wheel step that are left over
    QHash<int, QWindowSystemInterface::TouchPoint> fingers;
    QPointer<QWindow> fingerWindow;
    QPointingDevice *touchscreen = nullptr, *pen = nullptr, *eraser = nullptr;
    QPointer<QWindow> penWindow;
    bool composing = false;
    QPointer<QWindow> dragWindow;
    std::unique_ptr<QMimeData> dragged;
    bool looking = false;
};

inline ShineDesk *desk() { return ShineDesk::get(); }
inline ShineWindow *shine(QWindow *window) { return window ? static_cast<ShineWindow *>(window->handle()) : nullptr; }

QMimeData *mimeFrom(const val &items);

QT_END_NAMESPACE
