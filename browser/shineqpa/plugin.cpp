// Shine Up's own Qt platform for the browser: what Qt asks for, and who answers.
#include "carry.h"
#include "desk.h"
#include "gl.h"
#include "input.h"
#include "paint.h"
#include "theme.h"
#include "voice.h"
#include <QtCore/private/qeventdispatcher_wasm_p.h>
#include <QtCore/private/qwasmsuspendresumecontrol_p.h>
#include <QtCore/qelapsedtimer.h>
#include <QtCore/qurl.h>
#include <QtGui/private/qfreetypefontdatabase_p.h>
#include <qpa/qplatformintegration.h>
#include <qpa/qplatformintegrationplugin.h>
#include <qpa/qplatformkeymapper.h>
#include <qpa/qplatformoffscreensurface.h>
#include <qpa/qplatformservices.h>

QT_BEGIN_NAMESPACE

// The app brings its fonts itself; a family that nobody knows is drawn in the interface's own.
class ShineFonts : public QFreeTypeFontDatabase
{
public:
    void populateFontDatabase() override {}
    QFont defaultFont() const override { return interfaceFont(); }
    QStringList fallbacksForFamily(const QString &family, QFont::Style style, QFont::StyleHint hint, QFontDatabasePrivate::ExtendedScript script) const override
    {
        QStringList all = QFreeTypeFontDatabase::fallbacksForFamily(family, style, hint, script);
        const QString own = interfaceFont().family();
        if (all.removeAll(own) || !family.isEmpty())
            all.prepend(own);
        return all;
    }
};

class ShineServices : public QPlatformServices
{
public:
    bool openUrl(const QUrl &url) override
    {
        page().call<void>("visit", js(url.toString(QUrl::FullyEncoded)));
        return true;
    }
    bool openDocument(const QUrl &url) override { return openUrl(url); }
};

// Timers that are always late (a 3D model on a slow computer) keep Qt's loop from ever waiting, and then the page
// shows nothing and hears nothing. When the browser had no turn for a while, it gets one.
class ShineLoop : public QEventDispatcherWasm
{
public:
    bool processEvents(QEventLoop::ProcessEventsFlags flags) override
    {
        const bool did = QEventDispatcherWasm::processEvents(flags);
        if (did && flags & QEventLoop::WaitForMoreEvents && desk() && !(asked.isValid() && asked.elapsed() < 15)) {
            asked.start();
            if (page().call<bool>("starved"))
                QWasmSuspendResumeControl::get()->suspend();
        }
        return did;
    }
private:
    QElapsedTimer asked;
};

class ShineIntegration : public QPlatformIntegration
{
public:
    ShineIntegration() { QWindowSystemInterface::setSynchronousWindowSystemEvents(true); }
    ~ShineIntegration() override { ownDesk.reset(); }
    void initialize() override
    {
        ownDesk->clipboard = &board;
        ownDesk->input = &typing;
        ownDesk->theme = &look;
        ownDesk->voice = &voice;
        ownDesk->begin();
        look.sees(page()["dark"].as<bool>());
    }
    bool hasCapability(Capability what) const override
    {
        switch (what) {
        case ThreadedPixmaps: case OpenGL: case MultipleWindows: case NonFullScreenWindows: case NativeWidgets: case ChildWindows:
        case WindowManagement: case WindowActivation: case WindowMasks: case ApplicationState: case OpenGLOnRasterSurface:
        case TopStackedNativeChildWindows: case RhiBasedRendering: case ScreenWindowGrabbing: case OffscreenSurface: case ApplicationIcon:
            return true;
        default:
            return false;
        }
    }
    QPlatformWindow *createPlatformWindow(QWindow *window) const override { return new ShineWindow(window); }
    QPlatformBackingStore *createPlatformBackingStore(QWindow *window) const override { return new ShineBacking(window); }
    QPlatformOpenGLContext *createPlatformOpenGLContext(QOpenGLContext *context) const override { return new ShineGl(context->format()); }
    QPlatformOffscreenSurface *createPlatformOffscreenSurface(QOffscreenSurface *surface) const override { return new QPlatformOffscreenSurface(surface); }
    QOpenGLContext::OpenGLModuleType openGLModuleType() override { return QOpenGLContext::LibGLES; }
    QAbstractEventDispatcher *createEventDispatcher() const override { return new ShineLoop; }
    QPlatformFontDatabase *fontDatabase() const override { return &fonts; }
    QPlatformClipboard *clipboard() const override { return &board; }
    QPlatformDrag *drag() const override { return &dragging; }
    QPlatformInputContext *inputContext() const override { return &typing; }
    QPlatformAccessibility *accessibility() const override { return &voice; }
    QPlatformServices *services() const override { return &links; }
    QPlatformKeyMapper *keyMapper() const override { return &keys; }
    QStringList themeNames() const override { return {QStringLiteral("shine")}; }
    QPlatformTheme *createPlatformTheme(const QString &) const override { return new ShineThemeFace(&look); }
    QVariant styleHint(StyleHint hint) const override
    {
        if (hint == MouseDoubleClickInterval)
            return 500;
        return QPlatformIntegration::styleHint(hint);
    }
    void beep() const override {}

private:
    std::unique_ptr<ShineDesk> ownDesk = std::make_unique<ShineDesk>();
    mutable ShineFonts fonts;
    mutable ShineClipboard board;
    mutable ShineDrag dragging;
    mutable ShineInput typing;
    mutable ShineServices links;
    mutable ShineKeys keys;
    mutable ShineTheme look;
    mutable ShineVoice voice;
};

class ShinePlugin : public QPlatformIntegrationPlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QPlatformIntegrationFactoryInterface_iid FILE "shine.json")
public:
    QPlatformIntegration *create(const QString &, const QStringList &) override { return new ShineIntegration; }
};

QT_END_NAMESPACE
#include "plugin.moc"
