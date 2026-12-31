// The app's controls for screen readers: Qt's own descriptions of them, sent to the page as a list.
#include "voice.h"
#include <QtCore/qjsonarray.h>
#include <QtCore/qjsondocument.h>
#include <QtCore/qjsonobject.h>

QT_BEGIN_NAMESPACE

using namespace Qt::StringLiterals;

// The words of WAI-ARIA for what Qt calls the thing. Nothing: only its children matter, or its name as plain text.
static QLatin1StringView word(QAccessible::Role role)
{
    switch (role) {
    case QAccessible::Button: case QAccessible::ButtonDropDown: case QAccessible::ButtonMenu: case QAccessible::ButtonDropGrid: return "button"_L1;
    case QAccessible::CheckBox: return "checkbox"_L1;
    case QAccessible::Switch: return "switch"_L1;
    case QAccessible::RadioButton: return "radio"_L1;
    case QAccessible::EditableText: case QAccessible::Document: case QAccessible::Terminal: return "textbox"_L1;
    case QAccessible::ComboBox: return "combobox"_L1;
    case QAccessible::List: return "listbox"_L1;
    case QAccessible::ListItem: return "option"_L1;
    case QAccessible::Tree: return "tree"_L1;
    case QAccessible::TreeItem: return "treeitem"_L1;
    case QAccessible::Table: return "grid"_L1;
    case QAccessible::Row: return "row"_L1;
    case QAccessible::Cell: return "gridcell"_L1;
    case QAccessible::Slider: case QAccessible::Dial: return "slider"_L1;
    case QAccessible::SpinBox: return "spinbutton"_L1;
    case QAccessible::ScrollBar: return {};
    case QAccessible::PageTab: return "tab"_L1;
    case QAccessible::PageTabList: return "tablist"_L1;
    case QAccessible::MenuBar: return "menubar"_L1;
    case QAccessible::PopupMenu: return "menu"_L1;
    case QAccessible::MenuItem: return "menuitem"_L1;
    case QAccessible::Dialog: case QAccessible::AlertMessage: return "dialog"_L1;
    case QAccessible::Graphic: case QAccessible::Canvas: case QAccessible::Chart: return "img"_L1;
    case QAccessible::Link: return "link"_L1;
    case QAccessible::ProgressBar: return "progressbar"_L1;
    case QAccessible::ToolTip: return "tooltip"_L1;
    case QAccessible::Heading: return "heading"_L1;
    default: return {};
    }
}

static QString plain(QString text)
{
    for (qsizetype i = 0; i < text.size(); ++i)          // "&Save" is a key's hint, "&&" an ampersand
        if (text[i] == u'&') text.remove(i, 1);
    return text.simplified();
}

static QString nameOf(QAccessibleInterface *one)
{
    for (const auto what : {QAccessible::Name, QAccessible::Description, QAccessible::Help})
        if (const QString text = plain(one->text(what)); !text.isEmpty())
            return text;
    return {};
}

static QString valueOf(QAccessibleInterface *one)
{
    if (one->state().passwordEdit)
        return {};
    if (QAccessibleValueInterface *value = one->valueInterface())
        return value->currentValue().toString();
    return one->text(QAccessible::Value).left(2000);
}

void ShineVoice::walk(QAccessibleInterface *one, int parent, QJsonArray &into, int depth, int &left)
{
    if (!one || !one->isValid() || depth > 40 || left <= 0)
        return;
    const QAccessible::State state = one->state();
    const QRect rect = one->rect();
    if (state.invisible || state.offscreen || (depth && rect.isEmpty()))
        return;
    const QAccessible::Role role = one->role();
    if (role == QAccessible::ScrollBar || role == QAccessible::Separator)
        return;
    const QLatin1StringView kind = word(role);
    const QString name = nameOf(one);
    int here = parent;
    if (!kind.isEmpty() || role == QAccessible::StaticText || (depth && !name.isEmpty() && one->childCount() == 0)) {
        here = int(QAccessible::uniqueId(one));
        --left;
        QJsonObject o{{"id"_L1, here}, {"up"_L1, parent}, {"name"_L1, name}, {"at"_L1, QJsonArray{rect.x(), rect.y(), rect.width(), rect.height()}}};
        if (!kind.isEmpty()) o["role"_L1] = kind;
        if (const QString value = valueOf(one); !value.isEmpty() && value != name) o["value"_L1] = value;
        if (state.checkable || kind == "checkbox"_L1 || kind == "radio"_L1 || kind == "switch"_L1) o["checked"_L1] = bool(state.checked);
        if (state.selectable) o["selected"_L1] = bool(state.selected);
        if (state.expandable || state.hasPopup) o["open"_L1] = bool(state.expanded);
        if (state.disabled) o["off"_L1] = true;
        if (state.readOnly && kind == "textbox"_L1) o["fixed"_L1] = true;
        if (state.focused) o["focus"_L1] = true;
        if (state.modal) o["modal"_L1] = true;
        if (QAccessibleValueInterface *value = one->valueInterface()) {
            o["least"_L1] = value->minimumValue().toDouble();
            o["most"_L1] = value->maximumValue().toDouble();
        }
        into.append(o);
    }
    const int count = qMin(one->childCount(), 500);
    for (int i = 0; i < count; ++i)
        walk(one->child(i), here, into, depth + 1, left);
}

void ShineVoice::tell()
{
    if (!isActive() || !desk())
        return;
    QJsonArray all;
    int left = 1500;
    for (ShineWindow *w : desk()->stack()) {
        if (!w->shown || !w->isTop() || w->blocked())
            continue;                                   // behind a dialog nothing can be used
        QAccessibleInterface *root = w->window()->accessibleRoot();
        if (!root)
            continue;
        QJsonArray inside;
        walk(root, 0, inside, 0, left);
        const auto kind = w->window()->type();
        all.append(QJsonObject{{"window"_L1, w->id}, {"screen"_L1, w->on()->id}, {"title"_L1, w->window()->title()},
                               {"dialog"_L1, kind == Qt::Dialog || kind == Qt::Tool || kind == Qt::Sheet}, {"parts"_L1, inside}});
    }
    const QByteArray now = QJsonDocument(all).toJson(QJsonDocument::Compact);
    if (now == told)
        return;
    told = now;
    page().call<void>("describe", js(QString::fromUtf8(now)));
}

void ShineVoice::later()
{
    if (!ready) {
        ready = true;
        timer.setSingleShot(true);
        QObject::connect(&timer, &QTimer::timeout, &timer, [this] { tell(); });
    }
    if (!timer.isActive())
        timer.start(200);
}

void ShineVoice::say(QAccessibleInterface *one)
{
    if (!one || !one->isValid())
        return;
    const QAccessible::State state = one->state();
    QJsonObject o{{"id"_L1, int(QAccessible::uniqueId(one))}, {"role"_L1, word(one->role())}, {"name"_L1, nameOf(one)}, {"value"_L1, valueOf(one)}};
    if (state.checkable) o["checked"_L1] = bool(state.checked);
    if (state.disabled) o["off"_L1] = true;
    page().call<void>("focused", js(QString::fromUtf8(QJsonDocument(o).toJson(QJsonDocument::Compact))));
}

void ShineVoice::notifyAccessibilityUpdate(QAccessibleEvent *event)
{
    if (!isActive() || !desk())
        return;
    switch (event->type()) {
    case QAccessible::Focus:
        say(event->accessibleInterface());
        break;
    case QAccessible::Announcement:
        page().call<void>("said", js(static_cast<QAccessibleAnnouncementEvent *>(event)->message()));
        return;
    case QAccessible::Alert:
        if (QAccessibleInterface *one = event->accessibleInterface())
            page().call<void>("said", js(nameOf(one)));
        break;
    case QAccessible::ValueChanged: case QAccessible::StateChanged:
        if (QAccessibleInterface *one = event->accessibleInterface(); one && one->isValid() && one->state().focused)
            say(one);
        break;
    default:
        break;
    }
    later();
}

void ShineVoice::hear(const val &r)
{
    const std::string what = r["what"].as<std::string>();
    if (what == "on") {
        setActive(true);
        later();
        return;
    }
    QAccessibleInterface *one = QAccessible::accessibleInterface(QAccessible::Id(int(number(r, "id"))));
    if (!one || !one->isValid())
        return later();
    QAccessibleActionInterface *acts = one->actionInterface();
    const auto doing = [&](const QString &name) { if (!acts || !acts->actionNames().contains(name)) return false; acts->doAction(name); return true; };
    if (what == "press") {
        const bool field = one->role() == QAccessible::EditableText;
        if (field || !(doing(QAccessibleActionInterface::pressAction()) || doing(QAccessibleActionInterface::toggleAction()) || doing(QAccessibleActionInterface::showMenuAction())))
            doing(QAccessibleActionInterface::setFocusAction());
    }
    later();
}

QT_END_NAMESPACE
