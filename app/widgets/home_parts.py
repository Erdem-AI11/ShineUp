"""The few colours and the short dates the home screen's parts share."""
from datetime import datetime, timedelta

from app.core import msg

ACCENT_DARK, ACCENT_LIGHT = "#a58bc9", "#6f4f88"


def palette(widget):
    """The few colours the home screen uses, for the window's current theme."""
    light = getattr(widget.window(), "_theme_is_light", False)
    if light:
        return dict(light=True, ink="#16191d", muted="#4f5660", faint="#8b9098", hover="#eceef1",
                    press="#e2e5e9", edge="#dcdfe3", key="#f3f4f6", accent=ACCENT_LIGHT)
    return dict(light=False, ink="#f2f3f5", muted="#a9afb8", faint="#6f747c", hover="#24262a",
                press="#2c2e33", edge="#33363b", key="#1d1f22", accent=ACCENT_DARK)


def short_time(stamp, now=None):
    """'Today 14:02', 'Yesterday 22:27', or a date: how people say when they last touched something."""
    when = datetime.fromtimestamp(float(stamp))
    now = now or datetime.now()
    clock = when.strftime("%H:%M")
    if when.date() == now.date():
        return str(msg("Today {0}", clock))
    if when.date() == (now - timedelta(days=1)).date():
        return str(msg("Yesterday {0}", clock))
    return when.strftime("%d.%m.%Y")
