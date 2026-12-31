#include "theme.h"
#include <QtGui/qfont.h>
#include <QtGui/qpalette.h>
QT_BEGIN_NAMESPACE

QFont interfaceFont() { return QFont(qt(page()["font"]), 9); }

static QPalette paint(QColor paper, QColor base, QColor ink, QColor button, QColor line, QColor accent, QColor faint, QColor tip)
{
    QPalette p(ink, button, button.lighter(120), line.darker(130), line, ink, Qt::white, base, paper);
    p.setColor(QPalette::Midlight, button.lighter(108));
    p.setColor(QPalette::AlternateBase, paper);
    p.setColor(QPalette::Highlight, accent);
    p.setColor(QPalette::Accent, accent);
    p.setColor(QPalette::HighlightedText, Qt::white);
    p.setColor(QPalette::Link, accent);
    p.setColor(QPalette::LinkVisited, accent.darker(130));
    p.setColor(QPalette::ToolTipBase, tip);
    p.setColor(QPalette::ToolTipText, ink);
    p.setColor(QPalette::PlaceholderText, faint);
    for (auto role : {QPalette::WindowText, QPalette::Text, QPalette::ButtonText})
        p.setColor(QPalette::Disabled, role, faint);
    p.setColor(QPalette::Disabled, QPalette::Highlight, line);
    return p;
}

ShineThemeFace::ShineThemeFace(ShineTheme *theme) : look(theme), face(interfaceFont()), fixed(QStringLiteral("Consolas"), 9)
{
    light = paint(QColor(0xf3f3f3), Qt::white, QColor(0x1a1a1a), QColor(0xf6f6f6), QColor(0xb8b8b8), QColor(0x0067c0), QColor(0x8a8a8a), Qt::white);
    dark = paint(QColor(0x202020), QColor(0x2b2b2b), QColor(0xf2f2f2), QColor(0x333333), QColor(0x555555), QColor(0x4a9be8), QColor(0x909090), QColor(0x2b2b2b));
    fixed.setStyleHint(QFont::Monospace);
}

const QPalette *ShineThemeFace::palette(Palette type) const
{
    return type != SystemPalette ? nullptr : look->scheme() == Qt::ColorScheme::Dark ? &dark : &light;
}

const QFont *ShineThemeFace::font(Font type) const { return type == FixedFont ? &fixed : type == SystemFont ? &face : nullptr; }

QVariant ShineThemeFace::themeHint(ThemeHint hint) const
{
    switch (hint) {
    case StyleNames: return QStringList{QStringLiteral("Fusion")};
    case ContextMenuOnMouseRelease: return true;
    case MouseDoubleClickInterval: return 500;
    default: return QPlatformTheme::themeHint(hint);
    }
}

void ShineTheme::sees(bool dark)
{
    const auto before = scheme();
    browser = dark ? Qt::ColorScheme::Dark : Qt::ColorScheme::Light;
    if (before != scheme() && QGuiApplicationPrivate::platformTheme())
        QWindowSystemInterface::handleThemeChange();
}

void ShineTheme::wants(Qt::ColorScheme wanted)
{
    const auto before = scheme();
    asked = wanted;
    if (before != scheme())
        QWindowSystemInterface::handleThemeChange();
}

QT_END_NAMESPACE
