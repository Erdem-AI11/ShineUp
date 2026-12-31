#pragma once
#include "desk.h"
#include <QtGui/qfont.h>
#include <QtGui/qpalette.h>
#include <qpa/qplatformtheme.h>
QT_BEGIN_NAMESPACE
QFont interfaceFont();
// Light or dark as the browser says, unless the app asks for one of them.
class ShineTheme
{
public:
    void sees(bool dark);
    void wants(Qt::ColorScheme scheme);
    Qt::ColorScheme scheme() const { return asked != Qt::ColorScheme::Unknown ? asked : browser; }
private:
    Qt::ColorScheme browser = Qt::ColorScheme::Light, asked = Qt::ColorScheme::Unknown;
};
class ShineThemeFace : public QPlatformTheme          // Qt owns and deletes this one
{
public:
    explicit ShineThemeFace(ShineTheme *theme);
    Qt::ColorScheme colorScheme() const override { return look->scheme(); }
    void requestColorScheme(Qt::ColorScheme scheme) override { look->wants(scheme); }
    const QPalette *palette(Palette type) const override;
    const QFont *font(Font type) const override;
    QVariant themeHint(ThemeHint hint) const override;
private:
    ShineTheme *look;
    QPalette light, dark;
    QFont face, fixed;
};
QT_END_NAMESPACE
