#pragma once
#include "desk.h"
#include <QtGui/qinputmethod.h>
#include <qpa/qplatforminputcontext.h>
#include <qpa/qplatformkeymapper.h>
QT_BEGIN_NAMESPACE
// The page's hidden field: where the browser thinks the typing goes, so that input methods and on-screen keyboards work.
class ShineInput : public QPlatformInputContext
{
public:
    bool isValid() const override { return true; }
    void update(Qt::InputMethodQueries queries) override;
    void setFocusObject(QObject *object) override;
    void reset() override { page().call<void>("forget"); }
    void commit() override;
    void showInputPanel() override { panel(true); }
    void hideInputPanel() override { panel(false); }
    bool isInputPanelVisible() const override { return open; }

    void draft(const QString &text, int cursor);
    void done(const QString &text);
private:
    void panel(bool on);
    bool open = false;
    QString drafted;
};

class ShineKeys : public QPlatformKeyMapper
{
public:
    QList<QKeyCombination> possibleKeyCombinations(const QKeyEvent *event) const override;
    Qt::KeyboardModifiers queryKeyboardModifiers() const override { return desk() ? desk()->modifiers : Qt::KeyboardModifiers(); }
};
QT_END_NAMESPACE
