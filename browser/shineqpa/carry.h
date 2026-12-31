#pragma once
#include "desk.h"
#include <QtCore/qmimedata.h>
#include <QtGui/private/qsimpledrag_p.h>
#include <qpa/qplatformclipboard.h>
QT_BEGIN_NAMESPACE
class ShineClipboard : public QPlatformClipboard
{
public:
    ~ShineClipboard() override { delete held; }
    QMimeData *mimeData(QClipboard::Mode mode) override;
    void setMimeData(QMimeData *data, QClipboard::Mode mode) override;
    bool ownsMode(QClipboard::Mode mode) const override { return mode == QClipboard::Clipboard && own; }
    void came(const val &items);             // what another program copied
private:
    bool same(const QMimeData &other) const;
    QMimeData *held = nullptr;
    bool own = false;
};
// Dragging within the app; what comes from outside is ShineDesk::onDrag.
class ShineDrag : public QBasicDrag
{
protected:
    void startDrag() override;
    void cancel() override;
    void move(const QPoint &at, Qt::MouseButtons buttons, Qt::KeyboardModifiers modifiers) override;
    void drop(const QPoint &at, Qt::MouseButtons buttons, Qt::KeyboardModifiers modifiers) override;
private:
    void leave();
};
QT_END_NAMESPACE
