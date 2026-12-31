#pragma once
#include "desk.h"
#include <qpa/qplatformbackingstore.h>
QT_BEGIN_NAMESPACE
class ShineBacking : public QPlatformBackingStore
{
public:
    explicit ShineBacking(QWindow *window) : QPlatformBackingStore(window) {}
    ~ShineBacking() override;
    QPaintDevice *paintDevice() override { return &image; }
    void resize(const QSize &size, const QRegion &) override;
    void beginPaint(const QRegion &region) override;
    bool scroll(const QRegion &area, int dx, int dy) override;
    void flush(QWindow *window, const QRegion &region, const QPoint &offset) override;
    QImage toImage() const override { return image; }
    QImage image;
};
QT_END_NAMESPACE
