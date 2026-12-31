// What a screen reader is told: a copy of the app's controls in the page, made only once somebody asks for it.
#pragma once
#include "desk.h"
#include <QtCore/qtimer.h>
#include <qpa/qplatformaccessibility.h>
#include <QtGui/qaccessible.h>

QT_BEGIN_NAMESPACE

class ShineVoice : public QPlatformAccessibility
{
public:
    void notifyAccessibilityUpdate(QAccessibleEvent *event) override;
    void hear(const val &record);            // the person asked for it, or used a control through it

private:
    void later();
    void tell();
    void walk(QAccessibleInterface *one, int parent, QJsonArray &into, int depth, int &left);
    void say(QAccessibleInterface *one);
    QTimer timer;
    QByteArray told;
    bool ready = false;
};

QT_END_NAMESPACE
