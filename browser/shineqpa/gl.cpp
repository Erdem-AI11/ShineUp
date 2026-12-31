// OpenGL ES 3 as WebGL 2. A WebGL context draws on one canvas for good: the first window it is used with, or none.
#include "gl.h"
#include <emscripten.h>
#include <emscripten/html5.h>
#include <emscripten/html5_webgl.h>
QT_BEGIN_NAMESPACE

EM_JS(int, shineGlOpen, (int window, int alpha, int depth, int stencil, int samples), {
    const canvas = window ? Module.shineDesk.glass(window) : new OffscreenCanvas(1, 1);
    if (!canvas) return 0;
    return GL.createContext(canvas, { majorVersion: 2, minorVersion: 0, alpha: !!alpha, depth: !!depth, stencil: !!stencil, antialias: !!samples,
        premultipliedAlpha: true, preserveDrawingBuffer: false, powerPreference: 'high-performance', enableExtensionsByDefault: true });
});
EM_JS(void, shineGlSize, (int window, int w, int h), { Module.shineDesk.glass(window, w, h); });

ShineGl::ShineGl(const QSurfaceFormat &wanted) : shape(wanted)
{
    shape.setRenderableType(QSurfaceFormat::OpenGLES);
    shape.setVersion(3, 0);
    shape.setProfile(QSurfaceFormat::NoProfile);
    shape.setSwapBehavior(QSurfaceFormat::DoubleBuffer);
    shape.setRedBufferSize(8);
    shape.setGreenBufferSize(8);
    shape.setBlueBufferSize(8);
    shape.setDepthBufferSize(24);
    shape.setStencilBufferSize(8);
}

ShineGl::~ShineGl()
{
    if (handle)
        emscripten_webgl_destroy_context(handle);
}

bool ShineGl::makeCurrent(QPlatformSurface *surface)
{
    ShineWindow *on = surface->surface()->surfaceClass() == QSurface::Window ? static_cast<ShineWindow *>(static_cast<QPlatformWindow *>(surface)) : nullptr;
    if (!handle) {
        window = on ? on->id : 0;
        handle = shineGlOpen(window, shape.hasAlpha(), 1, 1, shape.samples() > 1);
        if (!handle) {
            qWarning("Shine Up: this browser gives no WebGL 2");
            return false;
        }
    } else if (on && on->id != window) {
        qWarning("Shine Up: a WebGL context can't move to another window");
        return false;
    }
    if (on)
        shineGlSize(on->id, on->geometry().width(), on->geometry().height());
    return emscripten_webgl_make_context_current(handle) == EMSCRIPTEN_RESULT_SUCCESS;
}

void ShineGl::doneCurrent() { emscripten_webgl_make_context_current(0); }
bool ShineGl::isValid() const { return !handle || !emscripten_is_webgl_context_lost(handle); }
QFunctionPointer ShineGl::getProcAddress(const char *name) { return reinterpret_cast<QFunctionPointer>(emscripten_webgl_get_proc_address(name)); }

QT_END_NAMESPACE
