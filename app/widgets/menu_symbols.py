"""The symbols of the app's menus, in one place: which entry has which, and how the simpler ones are drawn.

A menu made by `styled_menu` looks its entries up here each time it opens, so an entry gets its symbol
from its words alone. Entries that show a tick, and words that are not listed, stay without one."""
from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

from app.core import msg

SYMBOLS = {
    # the presentation
    "Edit together": "people", "Join with a code and edit": "people",
    "Slide master": "master", "Show settings": "screen", "Match layouts": "layout", "Slide versions": "history", "Version history": "history",
    "Compare slides": "compare", "All text": "lines", "Find and replace": "search", "Inspect presentation": "inspect", "Contest results": "chart-bar",
    "Password": "lock",
    "Voice recording": "mic", "Import presentation": "import", "Import PowerPoint, Google Slides or PDF": "import",
    "Recover draft": "restore", "Presentation history": "history", "New presentation": "slide-plus",
    "New project": "slide-plus", "Open presentation": "folder", "Save project": "save", "Save current": "save",
    "Presentation music": "music", "Slide music": "music", "Print": "printer", "Export to PowerPoint": "screen", "Export as Shine Up file": "slide-plus",
    "Export to Google Slides": "cloud", "Export to PDF": "page", "Export video (MP4)": "film",
    "This slide as image (PNG)": "image", "Rename": "edit", "Move to new window": "window",
    "Edit": "edit", "Present": "play", "Start presentation": "play", "Pin": "pin", "Unpin": "pin-off",
    "Delete": "delete", "Delete permanently": "delete", "Restore project": "restore",
    # the slide
    "Add answer choices": "choices", "Add question": "question", "Slide settings": "settings",
    "Presentation theme": "palette", "Slide size": "size", "New slide": "slide-plus", "Duplicate": "duplicate",
    "Duplicate slide": "duplicate", "Slides from another presentation": "slide-plus", "Duplicate with Morph": "transition", "Separate the pair": "link-off", "Delete slide": "delete", "Pin as reference": "pin", "Preview": "play",
    # its layouts
    "Blank": "layout-blank", "Title slide": "layout-title", "Section header": "layout-section",
    "Title and content": "layout-content", "Two columns": "layout-two_columns", "Chart": "layout-chart",
    "Quote": "layout-quote", "Big number": "layout-stat", "Closing slide": "layout-closing",
    # objects
    "Column chart": "chart", "Bar chart": "chart-bar", "Line chart": "chart-line", "Pie chart": "chart-pie",
    "Donut chart": "chart-donut", "Left": "align-left", "Center horizontally": "align-center",
    "Right": "align-right", "Top": "align-top", "Center vertically": "align-middle", "Bottom": "align-bottom",
    "Distribute horizontally": "space-x", "Distribute vertically": "space-y",
    # the window
    "Home": "home", "All presentations": "grid", "Toggle full screen": "fullscreen", "Help": "question",
    "Send feedback": "speech", "Check for updates": "rotate", "About Shine Up": "info",
    # the show
    "Next slide": "next", "Previous slide": "previous", "Go to slide": "grid", "Black screen": "screen-black",
    "White screen": "screen-white", "Open toolbox": "edit", "Close toolbox": "edit", "Countdown": "clock",
    "Sound": "sound", "Sound output": "sound", "Control with your phone": "phone",
    "Turn off the phone remote": "phone", "Exit presentation": "leave",
    "Live captions": "captions", "Turn off captions": "captions", "Caption settings": "settings",
    "Connect to a wireless display": "cast", "Display settings": "settings", "Extend screens": "window",
}


def dress(menu, colour):
    """Give the entries of `menu` their symbols in `colour`; ones that brought their own keep it."""
    from app.widgets.slide_menu import menu_icon
    kinds = {str(msg(words)): kind for words, kind in SYMBOLS.items()}
    for action in menu.actions():
        if action.isSeparator() or action.isCheckable() or (not action.icon().isNull() and not action.property("menuSymbol")):
            continue
        kind = kinds.get(action.text().split("\t")[0])
        if kind and action.property("menuSymbol") != f"{kind} {colour}":
            action.setIcon(menu_icon(kind, colour))
            action.setProperty("menuSymbol", f"{kind} {colour}")


def lines(p, *strokes):
    """Each stroke is a run of x, y pairs on the 24 x 24 grid."""
    for stroke in strokes:
        p.drawPolyline([QPointF(x, y) for x, y in zip(stroke[::2], stroke[1::2])])


def frame(p, x=3, y=5, w=18, h=14):
    p.drawRect(QRectF(x, y, w, h))


def solid(p, colour, *boxes):
    for box in boxes:
        p.fillRect(QRectF(*box), colour)


def draw_symbol(p, kind, colour):
    """Draw `kind` with the painter's pen; False when there is no such symbol here."""
    if kind == "master":
        frame(p, 3, 3.5, 18, 10)
        frame(p, 3, 17.5, 5, 3)
        frame(p, 9.5, 17.5, 5, 3)
        frame(p, 16, 17.5, 5, 3)
    elif kind in ("screen", "screen-black", "screen-white"):
        frame(p, 3, 4, 18, 11.5)
        lines(p, (12, 15.5, 12, 18), (8, 20.5, 12, 18, 16, 20.5))
        if kind == "screen-black":
            solid(p, colour, (3, 4, 18, 11.5))
    elif kind == "captions":
        frame(p, 3, 5, 18, 14)
        lines(p, (6.5, 12, 11, 12), (13.5, 12, 17.5, 12), (6.5, 15.5, 9, 15.5), (11.5, 15.5, 17.5, 15.5))
    elif kind == "layout":
        frame(p, 3, 4, 18, 16)
        lines(p, (3, 9, 21, 9), (10, 9, 10, 20))
    elif kind == "cut":
        p.drawEllipse(QPointF(7, 18), 2.8, 2.8)
        p.drawEllipse(QPointF(17, 18), 2.8, 2.8)
        lines(p, (8.6, 15.7, 16.5, 3.5), (15.4, 15.7, 7.5, 3.5))
    elif kind == "history":
        p.drawArc(QRectF(4, 4, 16, 16), 215 * 16, 290 * 16)
        lines(p, (3.2, 13.2, 5.4, 16.6, 8.8, 14.6), (12, 7.8, 12, 12.2, 15, 14))
    elif kind == "restore":
        lines(p, (8.5, 4, 4, 8.5, 8.5, 13), (4, 8.5, 14.5, 8.5))
        p.drawArc(QRectF(9, 8.5, 11, 11), -90 * 16, 180 * 16)
        lines(p, (14.5, 19.5, 8, 19.5))
    elif kind == "split":
        frame(p, 4, 3, 16, 6.5)
        frame(p, 4, 14.5, 16, 6.5)
        lines(p, (2, 12, 6, 12), (10, 12, 14, 12), (18, 12, 22, 12))
    elif kind == "compare":
        frame(p, 3, 5, 7, 14)
        frame(p, 14, 5, 7, 14)
        lines(p, (12, 2.5, 12, 21.5))
    elif kind == "lines":
        lines(p, (4, 5.5, 20, 5.5), (4, 10, 20, 10), (4, 14.5, 20, 14.5), (4, 19, 13, 19))
    elif kind == "search":
        p.drawEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
        lines(p, (15.4, 15.4, 20.5, 20.5))
    elif kind == "inspect":
        lines(p, (19, 10, 19, 3.5, 5, 3.5, 5, 20.5, 11, 20.5), (8.5, 8, 15.5, 8), (8.5, 12, 12, 12),
              (13.5, 17.5, 16, 20, 21, 14.5))
    elif kind == "import":
        lines(p, (12, 3.5, 12, 14.5), (7.5, 10.2, 12, 14.7, 16.5, 10.2), (4, 15, 4, 20, 20, 20, 20, 15))
    elif kind == "folder":
        lines(p, (3, 19, 3, 5, 9.5, 5, 11.5, 7.5, 21, 7.5, 21, 19, 3, 19))
    elif kind == "save":
        lines(p, (4, 4, 16.5, 4, 20, 7.5, 20, 20, 4, 20, 4, 4), (8, 4, 8, 8.5, 15, 8.5, 15, 4), (7.5, 20, 7.5, 13, 16.5, 13, 16.5, 20))
    elif kind == "music":
        lines(p, (9, 17.5, 9, 5, 19, 3.5, 19, 15.5))
        p.drawEllipse(QPointF(6.6, 17.6), 2.4, 2.4)
        p.drawEllipse(QPointF(16.6, 15.8), 2.4, 2.4)
    elif kind == "cloud":
        shape = QPainterPath(QPointF(7, 18.5))
        shape.cubicTo(1.5, 18.5, 1.5, 11, 7, 11)
        shape.cubicTo(7.5, 4, 16.5, 4, 17, 10.5)
        shape.cubicTo(22.5, 10.5, 22.5, 18.5, 17, 18.5)
        shape.closeSubpath()
        p.drawPath(shape)
    elif kind == "page":
        lines(p, (14, 3.5, 5.5, 3.5, 5.5, 20.5, 18.5, 20.5, 18.5, 8, 14, 3.5, 14, 8, 18.5, 8), (9, 12.5, 15, 12.5), (9, 16, 15, 16))
    elif kind == "printer":
        lines(p, (7, 8.5, 7, 3.5, 17, 3.5, 17, 8.5), (7, 16.5, 3.5, 16.5, 3.5, 8.5, 20.5, 8.5, 20.5, 16.5, 17, 16.5))
        frame(p, 7, 13.5, 10, 7)
    elif kind == "film":
        frame(p, 3, 5, 18, 14)
        lines(p, (10, 9, 15, 12, 10, 15, 10, 9))
    elif kind == "window":
        lines(p, (11, 5, 4, 5, 4, 20, 19, 20, 19, 13), (14.5, 3.5, 20.5, 3.5, 20.5, 9.5), (20.5, 3.5, 12, 12))
    elif kind in ("pin", "pin-off"):
        lines(p, (8, 3.5, 16, 3.5), (9.5, 3.5, 9.5, 10, 6.5, 14, 17.5, 14, 14.5, 10, 14.5, 3.5), (12, 14, 12, 21))
        if kind == "pin-off":
            lines(p, (3.5, 4, 20.5, 20))
    elif kind == "choices":
        frame(p, 3.5, 4.5, 5, 5)
        frame(p, 3.5, 14.5, 5, 5)
        lines(p, (12, 7, 20.5, 7), (12, 17, 20.5, 17))
    elif kind in ("question", "info"):
        p.drawEllipse(QPointF(12, 12), 8.7, 8.7)
        if kind == "info":
            lines(p, (12, 11, 12, 16.5))
            solid(p, colour, (11, 7, 2, 2))
        else:
            bend = QPainterPath(QPointF(9.4, 9.6))
            bend.cubicTo(9.6, 6.2, 14.6, 6.4, 14.5, 9.6)
            bend.cubicTo(14.4, 11.6, 12, 11.7, 12, 13.8)
            p.drawPath(bend)
            solid(p, colour, (11, 15.8, 2, 2))
    elif kind == "palette":
        p.drawEllipse(QPointF(12, 12), 8.7, 8.7)
        for x, y in ((8, 10), (12, 7.5), (16, 10)):
            p.drawEllipse(QPointF(x, y), .9, .9)
        p.drawEllipse(QPointF(14, 16), 2.2, 2.2)
    elif kind == "size":
        frame(p, 3, 9, 13, 11)
        lines(p, (15, 3.5, 20.5, 3.5, 20.5, 9), (20.5, 3.5, 14.8, 9))
    elif kind == "chart-bar":
        lines(p, (3.5, 3, 3.5, 21))
        for y, wide in ((4.5, 15), (10, 9), (15.5, 12)):
            p.drawRect(QRectF(3.5, y, wide, 4))
    elif kind == "chart-line":
        lines(p, (3.5, 3.5, 3.5, 20.5, 21, 20.5), (6.5, 15.5, 11, 10.5, 14.5, 13, 20, 6))
    elif kind in ("chart-pie", "chart-donut"):
        p.drawEllipse(QPointF(12, 12), 8.7, 8.7)
        if kind == "chart-donut":
            p.drawEllipse(QPointF(12, 12), 3.6, 3.6)
            lines(p, (12, 3.3, 12, 8.4), (15.6, 12, 20.7, 12))
        else:
            lines(p, (12, 3.3, 12, 12, 20.7, 12))
    elif kind.startswith(("align-", "space-")):
        if kind in ("align-top", "align-middle", "align-bottom", "space-y"):
            p.translate(24, 0)
            p.rotate(90)
            if kind != "align-middle":
                kind = {"align-top": "align-left", "align-bottom": "align-right"}.get(kind, kind)
        if kind.startswith("space-"):
            lines(p, (3.5, 3.5, 3.5, 20.5), (20.5, 3.5, 20.5, 20.5))
            frame(p, 9, 7, 6, 10)
        else:
            at = {"align-left": 3.5, "align-right": 20.5}.get(kind, 12)
            lines(p, (at, 3, at, 21))
            for y, wide in ((5.5, 13), (14, 8)):
                p.drawRect(QRectF(at if at < 12 else at - wide if at > 12 else at - wide / 2, y, wide, 4.5))
    elif kind == "home":
        lines(p, (3, 11.5, 12, 3.5, 21, 11.5), (5.5, 9.5, 5.5, 20.5, 18.5, 20.5, 18.5, 9.5), (10, 20.5, 10, 14.5, 14, 14.5, 14, 20.5))
    elif kind == "grid":
        for x in (3.5, 13.5):
            for y in (4.5, 13.5):
                p.drawRect(QRectF(x, y, 7, 6))
    elif kind == "fullscreen":
        lines(p, (4, 9, 4, 4, 9, 4), (15, 4, 20, 4, 20, 9), (20, 15, 20, 20, 15, 20), (9, 20, 4, 20, 4, 15))
    elif kind == "speech":
        lines(p, (3.5, 4.5, 20.5, 4.5, 20.5, 16.5, 11, 16.5, 7, 20.5, 7, 16.5, 3.5, 16.5, 3.5, 4.5))
    elif kind == "next":
        lines(p, (4, 12, 20, 12), (13.5, 5.5, 20, 12, 13.5, 18.5))
    elif kind == "previous":
        lines(p, (20, 12, 4, 12), (10.5, 5.5, 4, 12, 10.5, 18.5))
    elif kind == "sound":
        lines(p, (4, 9.5, 8, 9.5, 13, 5, 13, 19, 8, 14.5, 4, 14.5, 4, 9.5))
        p.drawArc(QRectF(11, 8, 8, 8), -50 * 16, 100 * 16)
        p.drawArc(QRectF(9, 5, 13, 14), -50 * 16, 100 * 16)
    elif kind == "phone":
        frame(p, 7, 3, 10, 18)
        lines(p, (11, 18, 13, 18))
    elif kind == "cast":
        lines(p, (3, 8, 3, 4.5, 21, 4.5, 21, 19.5, 14, 19.5))
        for reach in (4, 8):
            p.drawArc(QRectF(3 - reach, 19.5 - reach, 2 * reach, 2 * reach), 0, 90 * 16)
        solid(p, colour, (2.4, 18.3, 2, 2))
    elif kind == "people":
        p.drawEllipse(QPointF(9, 8), 3.4, 3.4)
        p.drawArc(QRectF(2.6, 14, 12.8, 13), 0, 180 * 16)
        lines(p, (2.6, 20.5, 15.4, 20.5))
        p.drawArc(QRectF(12.8, 4.9, 6.2, 6.2), -120 * 16, 235 * 16)
        p.drawArc(QRectF(9, 14.2, 12.4, 12.6), 0, 78 * 16)
        lines(p, (18.4, 20.5, 21.4, 20.5))
    elif kind == "geometry":
        lines(p, (4, 3.5, 4, 20, 20.5, 20, 4, 3.5), (8.5, 13.5, 8.5, 16, 11, 16, 8.5, 13.5))
    elif kind == "leave":
        lines(p, (11, 4, 4, 4, 4, 20, 11, 20), (9.5, 12, 20.5, 12), (16, 7.5, 20.5, 12, 16, 16.5))
    elif kind.startswith("layout-"):
        frame(p)
        inside = {"title": ((6.5, 10, 17.5, 10), (6.5, 14, 13, 14)),
                  "section": ((6.5, 12, 17.5, 12),),
                  "content": ((6.5, 8.5, 13, 8.5), (6.5, 12, 17.5, 12), (6.5, 15.5, 17.5, 15.5)),
                  "two_columns": ((6.5, 9, 10.5, 9), (6.5, 12, 10.5, 12), (6.5, 15, 10.5, 15),
                                  (13.5, 9, 17.5, 9), (13.5, 12, 17.5, 12), (13.5, 15, 17.5, 15)),
                  "chart": ((7.5, 16, 7.5, 12), (12, 16, 12, 8.5), (16.5, 16, 16.5, 10.5)),
                  "quote": ((9.5, 9, 8, 14), (14.5, 9, 13, 14)),
                  "stat": ((10, 9.5, 12, 8, 12, 16),),
                  "closing": ((7.5, 12, 10.5, 15, 16.5, 9),)}
        lines(p, *inside.get(kind[7:], ()))
    else:
        return False
    return True
