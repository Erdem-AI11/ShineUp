#pragma once
#include "desk.h"
#include <qpa/qplatformopenglcontext.h>
QT_BEGIN_NAMESPACE
class ShineGl : public QPlatformOpenGLContext
{
public:
    explicit ShineGl(const QSurfaceFormat &wanted);
    ~ShineGl() override;
    QSurfaceFormat format() const override { return shape; }
    bool makeCurrent(QPlatformSurface *surface) override;
    void doneCurrent() override;
    void swapBuffers(QPlatformSurface *) override {}      // the browser shows the picture by itself
    bool isValid() const override;
    QFunctionPointer getProcAddress(const char *name) override;
private:
    QSurfaceFormat shape;
    int handle = 0, window = 0;
};
QT_END_NAMESPACE
