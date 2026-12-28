"""Presentation themes and slide layouts (the ready-made presentations are in app/templates.py).

A theme is a palette plus a pair of fonts. Layouts build editor pages (960 x 540 canvas) whose
items carry a `role`, so switching theme later recolours each item by what it is for.
"""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF

from app.charts import sample_chart, theme_chart_colors
from app.core import APP_DIR, msg
from app.font_fallback import qfont

TEMPLATE_PHOTOS = APP_DIR / "assets" / "templates"



class Themes(dict):
    """The themes by name. A brand of one's own (Shine Up Pro) is found by its id too, but not listed."""

    def __missing__(self, name):
        from app import pro
        kit = pro.part("brand_kit")
        found = kit.theme_of(name) if kit else None
        if found is None:
            raise KeyError(name)
        return found

    def __contains__(self, name):
        return self.get(name) is not None

    def get(self, name, default=None):
        try:
            return self[name]
        except KeyError:
            return default


THEMES = Themes({
    "minimal":   dict(name="Minimal",   background="#FFFFFF", title="#1F2328", body="#4A515B", accent="#3B5BDB",
                      soft="#EEF1FB", title_font="Segoe UI", title_weight=600, body_font="Segoe UI"),
    "midnight":  dict(name="Midnight",  background="#0F1420", title="#F2F4F8", body="#B4BDCE", accent="#7AA2FF",
                      soft="#1A2234", title_font="Segoe UI", title_weight=600, body_font="Segoe UI"),
    "shine":     dict(name="Shine",     background="#141517", title="#F4F5F6", body="#B9BEC5", accent="#FF5A2E",
                      soft="#22252A", title_font="Georgia", title_weight=400, body_font="Segoe UI"),
    "paper":     dict(name="Paper",     background="#F7F3EA", title="#2B2A26", body="#5E5A52", accent="#B5523B",
                      soft="#EDE5D3", title_font="Georgia", title_weight=700, body_font="Segoe UI"),
    "ocean":     dict(name="Ocean",     background="#0D3040", title="#EEF7F6", body="#A9C9CC", accent="#5CC8B8",
                      soft="#14404F", title_font="Segoe UI", title_weight=600, body_font="Segoe UI"),
    "sunrise":   dict(name="Sunrise",   background="#FFF6EF", title="#3A2418", body="#6E5446", accent="#E8692F",
                      soft="#FCE4D3", title_font="Bahnschrift", title_weight=600, body_font="Segoe UI"),
    "forest":    dict(name="Forest",    background="#14221B", title="#EDF3EE", body="#AFC3B5", accent="#8CC084",
                      soft="#1E3227", title_font="Cambria", title_weight=700, body_font="Segoe UI"),
    "mono":      dict(name="Mono",      background="#111111", title="#FAFAFA", body="#B5B5B5", accent="#F5C518",
                      soft="#1F1F1F", title_font="Bahnschrift", title_weight=700, body_font="Segoe UI"),
    "frost":     dict(name="Frost",     background="#F4F8FB", title="#16324A", body="#4C6478", accent="#1E7FB8",
                      soft="#DCE9F2", title_font="Segoe UI", title_weight=700, body_font="Segoe UI"),
    "mint":      dict(name="Mint",      background="#F1FAF5", title="#123B2C", body="#456658", accent="#0E8A5F",
                      soft="#D3EDE0", title_font="Bahnschrift", title_weight=600, body_font="Segoe UI"),
    "rose":      dict(name="Rose",      background="#FFF5F6", title="#4A1524", body="#7A4E5A", accent="#C62F55",
                      soft="#FADDE3", title_font="Georgia", title_weight=700, body_font="Segoe UI"),
    "lavender":  dict(name="Lavender",  background="#F7F5FD", title="#2B2150", body="#5C5478", accent="#6B4BD1",
                      soft="#E6DFFA", title_font="Segoe UI", title_weight=700, body_font="Segoe UI"),
    "sand":      dict(name="Sand",      background="#EADFCB", title="#2F2413", body="#5E4F36", accent="#8A4B12",
                      soft="#DCCDB1", title_font="Constantia", title_weight=700, body_font="Segoe UI"),
    "lemon":     dict(name="Lemon",     background="#FFFBE0", title="#2E2A05", body="#5C5626", accent="#8A6A00",
                      soft="#F7EEA8", title_font="Bahnschrift", title_weight=700, body_font="Segoe UI"),
    "slate":     dict(name="Slate",     background="#2B323B", title="#F3F5F7", body="#BAC3CD", accent="#FFB454",
                      soft="#3A434E", title_font="Segoe UI", title_weight=700, body_font="Segoe UI"),
    "wine":      dict(name="Wine",      background="#3A0F1D", title="#FBEFF1", body="#DDB9C1", accent="#F2A65A",
                      soft="#53192B", title_font="Georgia", title_weight=400, body_font="Segoe UI"),
    "emerald":   dict(name="Emerald",   background="#04553F", title="#FFFFFF", body="#BFE3D6", accent="#FFD166",
                      soft="#0B6B51", title_font="Cambria", title_weight=700, body_font="Segoe UI"),
    "graphite":  dict(name="Graphite",  background="#E7E9EC", title="#16181B", body="#4A5057", accent="#C2371A",
                      soft="#D3D7DC", title_font="Bahnschrift", title_weight=700, body_font="Segoe UI"),
    # The ready-made presentations' own (app/templates.py).
    "cobalt":    dict(name="Cobalt",    background="#1C3AE0", title="#FFFFFF", body="#D6DDFF", accent="#FFD23F",
                      soft="#3B57EC", title_font="Segoe UI", title_weight=900, body_font="Segoe UI"),
    "chalk":     dict(name="Chalk",     background="#EEF6F4", title="#0D3B3A", body="#41605E", accent="#E4572E",
                      soft="#CFE4E0", title_font="Constantia", title_weight=700, body_font="Segoe UI"),
    "arcade":    dict(name="Arcade",    background="#24124D", title="#FFFFFF", body="#D3C9F3", accent="#FFC531",
                      soft="#3C2575", title_font="Bahnschrift", title_weight=700, body_font="Segoe UI"),
    "ledger":    dict(name="Ledger",    background="#FFFFFF", title="#12212B", body="#51626D", accent="#0B6E75",
                      soft="#E3EDEE", title_font="Segoe UI", title_weight=700, body_font="Segoe UI"),
    "marquee":   dict(name="Marquee",   background="#FFD60A", title="#141414", body="#40380A", accent="#D7263D",
                      soft="#F3C500", title_font="Impact", title_weight=400, body_font="Segoe UI"),
    "granite":   dict(name="Granite",   background="#C5ACA7", title="#2A1C19", body="#533F3A", accent="#7A2E1F",
                      soft="#D8C5C1", title_font="Georgia", title_weight=400, body_font="Segoe UI"),
    "harbor":    dict(name="Harbor",    background="#EAF0F7", title="#14264A", body="#4B5B78", accent="#D9480F",
                      soft="#CBD8E8", title_font="Bahnschrift", title_weight=700, body_font="Segoe UI"),
    "linen":     dict(name="Linen",     background="#FBF9F4", title="#22312B", body="#56635C", accent="#2F6B4F",
                      soft="#E3E4D8", title_font="Segoe UI", title_weight=800, body_font="Segoe UI"),
    "archive":   dict(name="Archive",   background="#FCFCFA", title="#1C1B2A", body="#52515F", accent="#8C1C2F",
                      soft="#DDDCD6", title_font="Cambria", title_weight=700, body_font="Segoe UI"),
    "ember":     dict(name="Ember",     background="#0B0B0D", title="#FFFFFF", body="#B9BAC0", accent="#FF6B35",
                      soft="#232327", title_font="Segoe UI", title_weight=700, body_font="Segoe UI"),
    "lagoon":    dict(name="Lagoon",    background="#FFFDF7", title="#0B3A44", body="#4A6A70", accent="#0A7C86",
                      soft="#D6ECEA", title_font="Georgia", title_weight=700, body_font="Segoe UI"),
    "plum":      dict(name="Plum",      background="#FAF6FA", title="#33132F", body="#6A4F67", accent="#7B2D72",
                      soft="#EBDDEA", title_font="Constantia", title_weight=700, body_font="Segoe UI"),
})

# Which theme colour and font each role uses. Photo roles keep their colours over pictures.
# "paper" is writing (or a shape) in the page's own colour, on a block of another one.
ROLE_COLOR = {"title": "title", "body": "body", "accent": "accent", "soft": "soft", "paper": "background"}
ROLE_FONT = {"title": "title_font", "accent": "title_font", "body": "body_font", "paper": "body_font"}
FIXED_ROLES = {"overlay", "photo_title", "photo_body", "fixed"}
TITLE_ROLES = {"title", "accent", "photo_title"}

LAYOUTS = ("blank", "title", "section", "content", "two_columns", "chart", "quote", "stat", "closing")
LAYOUT_NAMES = {"blank": "Blank", "title": "Title slide", "section": "Section header", "content": "Title and content",
                "two_columns": "Two columns", "chart": "Chart", "quote": "Quote", "stat": "Big number", "closing": "Closing slide"}


def theme(theme_id):
    return THEMES.get(theme_id) or THEMES["minimal"]


def derived_theme(background):
    """A theme for slides that were not made from one, based on their background."""
    color = QColor(background)
    dark = color.lightnessF() < 0.5
    base = dict(THEMES["midnight" if dark else "minimal"])
    base.update(background=color.name().upper(), accent="#FF5A2E" if dark else "#EA3D14",
                soft=color.lighter(130).name() if dark else color.darker(106).name())
    return base


def _text(t, role, value, x, y, w, h, size, align="left", bold=None, italic=False, line=0.0, color=None):
    family = t[ROLE_FONT.get(role, "body_font")] if role not in FIXED_ROLES else t["title_font" if role == "photo_title" else "body_font"]
    return {"type": "text", "role": role, "text": str(value), "x": x, "y": y, "w": w, "h": h, "font": size,
            "font_family": family, "font_weight": t["title_weight"] if (bold is None and role in TITLE_ROLES) or bold else 400,
            "bold": False,
            "italic": italic, "underline": False, "strikeout": False, "alignment": align, "opacity": 100,
            "letter_spacing": 0.0, "line_spacing": line, "color": QColor(color or t[ROLE_COLOR.get(role, "body")])}


def _block(t, role, x, y, w, h, text="", size=26, opacity=100, color=None, shape="rectangle"):
    return {"type": "shape", "role": role, "shape": shape, "x": x, "y": y, "w": w, "h": h, "thickness": 0,
            "dash": "Solid", "opacity": opacity, "font": size, "font_family": t["body_font"], "font_weight": 600, "bold": False,
            "text": str(text), "color": QColor(color or t[ROLE_COLOR.get(role, "accent")])}


def page(t, theme_id, layout, items):
    return {"background": QColor(t["background"]), "background_image": "",
            "items": items, "theme": theme_id, "layout": layout, "transition": "fade", "skipped": False}


def build_layout(theme_id, layout, texts=None, t=None):
    """One editor page in `layout`; `texts` overrides the placeholder wording."""
    t = t or theme(theme_id)
    s = dict(placeholder_texts(layout))
    s.update(texts or {})
    items = []
    if layout == "title":
        items = [_block(t, "accent", 72, 196, 56, 6),
                 _text(t, "title", s["title"], 72, 214, 816, 118, 60, line=-4),
                 _text(t, "body", s["subtitle"], 72, 340, 816, 44, 24)]
    elif layout == "section":
        items = [_text(t, "accent", s["number"], 72, 120, 400, 140, 110),
                 _text(t, "title", s["title"], 72, 272, 816, 80, 46),
                 _text(t, "body", s["subtitle"], 72, 354, 816, 44, 22)]
    elif layout == "content":
        bullets = "\n".join("•   " + line for line in s["bullets"])
        items = [_text(t, "title", s["title"], 72, 52, 816, 64, 40),
                 _block(t, "accent", 72, 126, 48, 5),
                 _text(t, "body", bullets, 72, 160, 816, 320, 26, line=12)]
    elif layout == "two_columns":
        items = [_text(t, "title", s["title"], 72, 52, 816, 64, 40), _block(t, "accent", 72, 126, 48, 5)]
        for column, (head, body) in enumerate(zip(s["heads"], s["bodies"])):
            x = 72 + column * 420
            items += [_block(t, "soft", x, 158, 396, 306),
                      _text(t, "accent", head, x + 28, 186, 340, 44, 26),
                      _text(t, "body", body, x + 28, 238, 340, 200, 20, line=8)]
    elif layout == "chart":
        chart = sample_chart(s.get("kind", "column"), t)
        chart.update(x=72, y=150, w=816, h=340, font=17)
        items = [_text(t, "title", s["title"], 72, 52, 816, 64, 40), _block(t, "accent", 72, 126, 48, 5), chart]
    elif layout == "quote":
        items = [_text(t, "accent", "“", 64, 40, 200, 170, 160),
                 _text(t, "title", s["quote"], 72, 196, 816, 170, 38, bold=False, italic=True, line=6),
                 _text(t, "body", s["author"], 72, 386, 816, 40, 22)]
    elif layout == "stat":
        items = [_text(t, "accent", s["value"], 72, 112, 816, 176, 132),
                 _text(t, "title", s["label"], 72, 300, 816, 60, 34),
                 _text(t, "body", s["note"], 72, 366, 816, 60, 22)]
    elif layout == "closing":
        items = [_block(t, "accent", 452, 196, 56, 6),
                 _text(t, "title", s["title"], 72, 214, 816, 104, 64, align="center"),
                 _text(t, "body", s["subtitle"], 72, 326, 816, 44, 24, align="center")]
    return page(t, theme_id, layout, items)


def placeholder_texts(layout):
    """Placeholder wording for a layout, in the current interface language."""
    point = [msg("First key point"), msg("Second key point"), msg("Third key point")]
    return {
        "title": dict(title=msg("Presentation title"), subtitle=msg("Your name · Date")),
        "section": dict(number="01", title=msg("Section title"), subtitle=msg("Add a short introduction to this part.")),
        "content": dict(title=msg("Slide title"), bullets=point),
        "chart": dict(title=msg("Results at a glance")),
        "two_columns": dict(title=msg("Slide title"), heads=[msg("Option A"), msg("Option B")],
                            bodies=[msg("Describe this option in one or two sentences.")] * 2),
        "quote": dict(quote=msg("Add a memorable quote here."), author=msg("— Name Surname")),
        "stat": dict(value="87%", label=msg("Highlight one important number"), note=msg("Explain what it means in one sentence.")),
        "closing": dict(title=msg("Thank you"), subtitle=msg("Questions?")),
    }.get(layout, {})


def infer_role(item):
    kind = item.get("type", "text")
    if kind == "text":
        return "title" if item.get("font", 32) >= 40 else "body"
    if kind in ("shape", "line"):
        return "accent"
    return None


def fitting(words, family, weight, size, w, h, line, letters):
    """`size`, or the largest below it at which no word is broken and the lines stay in their box."""
    words = str(words)
    while size > 14:
        font = qfont(family)
        font.setPixelSize(size)
        font.setWeight(QFont.Weight(weight))
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, letters)
        metrics = QFontMetricsF(font)
        widest = max((metrics.horizontalAdvance(word) for word in words.split()), default=0)
        box = metrics.boundingRect(QRectF(0, 0, w - 4, 9999), Qt.TextFlag.TextWordWrap, words)
        lines = max(1, round(box.height() / metrics.height()))
        if widest <= w - 6 and (lines == 1 or lines * (metrics.height() + line) <= h + metrics.descent()):
            break
        size -= 2
    return size


def keep_words_whole(item):
    """A wider title face may not break a word: the size steps down for it, and comes back with a narrower one."""
    if item.get("countdown") or item.get("runs"):
        return
    size, before = item.get("font", 32), item.get("theme_font") or {}
    wanted = before["wanted"] if before.get("set") == size else size
    fits = fitting(item.get("text", ""), item["font_family"], item.get("font_weight", 400), wanted,
                   item.get("w", 0), item.get("h", 0), item.get("line_spacing", 0) or 0, item.get("letter_spacing", 0) or 0)
    item["font"] = fits
    item.pop("theme_font", None)
    if fits != wanted:
        item["theme_font"] = {"wanted": wanted, "set": fits}


def restyle_table(item, old, new):
    """A table still in the old theme's colours takes the new one's; colours picked by hand stay."""
    for key, part in (("fill", "background"), ("header_fill", "accent"), ("border", "soft"), ("color", "title")):
        if item.get(key) and QColor(item[key]) == QColor(old[part]):
            item[key] = QColor(new[part]) if key == "color" else new[part]
    if item.get("font_family") == old["body_font"]:
        item["font_family"] = new["body_font"]


def restyle_page(page_data, theme_id):
    """Recolour one page for `theme_id`; photos and pictures stay as they are."""
    t, before = theme(theme_id), theme(page_data.get("theme"))
    page_data["theme"] = theme_id
    if not page_data.get("background_image"):
        page_data["background"] = QColor(t["background"])
        page_data.pop("background_style", None)     # the theme's colour, not a blend over it
    for item in page_data["items"]:
        if item.get("type") == "chart":
            # Charts take the theme's series colours, text colour and body font.
            item["colors"] = theme_chart_colors(t)
            item["color"] = QColor(t["body"])
            item["font_family"] = t["body_font"]
            continue
        if item.get("type") in ("wheel", "cloud"):
            item.update(colors=theme_chart_colors(t), font_family=t["body_font"])
            continue
        if item.get("type") == "table":
            restyle_table(item, before, t)
            continue
        if item.get("type") == "poll":
            from app.poll_items import dress_poll
            dress_poll(item, t)
            continue
        role = item.get("role") or infer_role(item)
        if role is None or role in FIXED_ROLES:
            if role == "photo_title":
                item["font_family"] = t["title_font"]
                item["font_weight"] = t["title_weight"]
            continue
        if role in ROLE_COLOR:
            item["color"] = QColor(t[ROLE_COLOR[role]])
        if item.get("type", "text") == "text" and role in ROLE_FONT:
            # A body or paper line set large in a ready-made presentation keeps the title face.
            item["font_family"] = t["title_font" if item.get("heading") else ROLE_FONT[role]]
            if "role" in item and role in TITLE_ROLES and item.get("font_weight", 400) > 400:
                item["font_weight"] = t["title_weight"]
            keep_words_whole(item)
        elif item.get("type") == "shape":
            item["font_family"] = t["body_font"]
    if any((item.get("diagram") or {}).get("style") for item in page_data["items"]):
        from app.diagrams import repaint
        repaint(page_data["items"], t)
    return page_data
