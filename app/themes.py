"""Presentation themes, slide layouts and ready-made templates.

A theme is a palette plus a pair of fonts. Layouts build editor pages (960 x 540 canvas) whose
items carry a `role`, so switching theme later recolours each item by what it is for.
"""
import base64
from functools import lru_cache

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage

from app.charts import sample_chart, theme_chart_colors
from app.core import APP_DIR, msg

TEMPLATE_PHOTOS = APP_DIR / "assets" / "templates"

THEMES = {
    "minimal":   dict(name="Minimal",   background="#FFFFFF", title="#1F2328", body="#4A515B", accent="#3B5BDB",
                      soft="#EEF1FB", title_font="Segoe UI", title_weight=600, body_font="Segoe UI"),
    "midnight":  dict(name="Midnight",  background="#0F1420", title="#F2F4F8", body="#B4BDCE", accent="#7AA2FF",
                      soft="#1A2234", title_font="Segoe UI", title_weight=600, body_font="Segoe UI"),
    "shine":     dict(name="Shine",     background="#1D1428", title="#F7F1FB", body="#CDBFDA", accent="#C39BEA",
                      soft="#2B2039", title_font="Bahnschrift", title_weight=600, body_font="Segoe UI"),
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
}

# Which theme colour and font each role uses. Photo roles keep their colours over pictures.
ROLE_COLOR = {"title": "title", "body": "body", "accent": "accent", "soft": "soft"}
ROLE_FONT = {"title": "title_font", "accent": "title_font", "body": "body_font"}
FIXED_ROLES = {"overlay", "photo_title", "photo_body"}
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
    base.update(background=color.name().upper(), accent="#C39BEA" if dark else "#7A5A93",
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


@lru_cache(maxsize=8)
def photo_data(name):
    """A template photo cropped to 16:9 and stored the way slide backgrounds are kept (base64)."""
    image = QImage(str(TEMPLATE_PHOTOS / name))
    if image.isNull():
        return ""
    image = image.scaled(1600, 900, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
    image = image.copy((image.width() - 1600) // 2, (image.height() - 900) // 2, 1600, 900)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "JPG", 86)
    return bytes(data.toBase64()).decode("ascii")


def page(t, theme_id, layout, items, photo=""):
    return {"background": QColor(t["background"]), "background_image": photo_data(photo) if photo else "",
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
    elif layout == "agenda":
        items = [_text(t, "title", s["title"], 72, 52, 816, 64, 40), _block(t, "accent", 72, 126, 48, 5)]
        for row, entry in enumerate(s["entries"]):
            items.append(_text(t, "accent", f"{row + 1:02d}", 72, 162 + row * 76, 80, 50, 30))
            items.append(_text(t, "title", entry, 160, 164 + row * 76, 720, 50, 28, bold=False))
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
    elif layout == "quiz":
        items = [_text(t, "accent", s["label"], 72, 44, 600, 36, 20),
                 _text(t, "title", s["question"], 72, 84, 816, 120, 40)]
        for n, answer in enumerate(s["answers"]):
            x, y = 72 + (n % 2) * 420, 228 + (n // 2) * 140
            items.append(_block(t, "soft", x, y, 396, 118, f"{'ABCD'[n]}   {answer}", 26))
    elif layout == "closing":
        items = [_block(t, "accent", 452, 196, 56, 6),
                 _text(t, "title", s["title"], 72, 214, 816, 104, 64, align="center"),
                 _text(t, "body", s["subtitle"], 72, 326, 816, 44, 24, align="center")]
    elif layout == "photo_title":
        items = [_block(t, "overlay", 0, 0, 960, 540, opacity=48, color="#000000"),
                 _block(t, "accent", 72, 300, 56, 6),
                 _text(t, "photo_title", s["title"], 72, 318, 816, 110, 58, color="#FFFFFF"),
                 _text(t, "photo_body", s["subtitle"], 72, 432, 816, 44, 24, color="#E9E9EC")]
    return page(t, theme_id, layout, items, s.get("photo", ""))


def placeholder_texts(layout):
    """Placeholder wording for a layout, in the current interface language."""
    point = [msg("First key point"), msg("Second key point"), msg("Third key point")]
    return {
        "title": dict(title=msg("Presentation title"), subtitle=msg("Your name · Date")),
        "photo_title": dict(title=msg("Presentation title"), subtitle=msg("Your name · Date")),
        "section": dict(number="01", title=msg("Section title"), subtitle=msg("Add a short introduction to this part.")),
        "content": dict(title=msg("Slide title"), bullets=point),
        "chart": dict(title=msg("Results at a glance")),
        "agenda": dict(title=msg("Agenda"), entries=[msg("Introduction"), msg("Main points"), msg("Examples"), msg("Summary")]),
        "two_columns": dict(title=msg("Slide title"), heads=[msg("Option A"), msg("Option B")],
                            bodies=[msg("Describe this option in one or two sentences.")] * 2),
        "quote": dict(quote=msg("Add a memorable quote here."), author=msg("— Name Surname")),
        "stat": dict(value="87%", label=msg("Highlight one important number"), note=msg("Explain what it means in one sentence.")),
        "quiz": dict(label=msg("Question {0}", 1), question=msg("Write your question here"),
                     answers=[msg("Answer {0}", n) for n in "ABCD"]),
        "closing": dict(title=msg("Thank you"), subtitle=msg("Questions?")),
    }.get(layout, {})


TEMPLATES = {
    "pitch": dict(name="Business pitch", description="Problem, solution and results for investors or clients.",
                  theme="midnight", slides=(("title", {}), ("agenda", {}),
                                            ("two_columns", {"heads": ["Problem", "Solution"]}), ("stat", {}),
                                            ("content", {}), ("closing", {}))),
    "lesson": dict(name="Lesson", description="Learning goals, topics and a short quiz for a class.",
                   theme="paper", slides=(("title", {}), ("agenda", {"title": "Learning goals"}), ("section", {}),
                                          ("content", {}), ("quote", {}), ("quiz", {}), ("closing", {}))),
    "quiz": dict(name="Quiz night", description="Questions with four answers, ready for a live game.",
                 theme="shine", slides=(("title", {"title": "Quiz night"}), ("quiz", {}),
                                        ("quiz", {"label": ("Question {0}", 2)}), ("quiz", {"label": ("Question {0}", 3)}),
                                        ("stat", {"value": "?", "label": "And the winner is…"}), ("closing", {}))),
    "report": dict(name="Report", description="Clear sections and key figures for a status update.",
                   theme="minimal", slides=(("title", {}), ("agenda", {}), ("stat", {}), ("chart", {}),
                                            ("two_columns", {}), ("content", {}), ("closing", {}))),
    "event": dict(name="Event", description="A photo cover, the programme and practical details.",
                  theme="sunrise", photo="galaxies.jpg",
                  slides=(("photo_title", {}), ("agenda", {"title": "Programme"}), ("content", {}), ("closing", {}))),
    "portfolio": dict(name="Portfolio", description="A bold photo cover and space to show your work.",
                      theme="mono", photo="alpine-peak.jpg",
                      slides=(("photo_title", {}), ("section", {}), ("two_columns", {}), ("quote", {}), ("closing", {}))),
}


def build_template(template_id):
    """All pages of a template, worded in the current interface language."""
    spec = TEMPLATES[template_id]
    pages = []
    for layout, overrides in spec["slides"]:
        texts = {}
        for key, value in overrides.items():
            if isinstance(value, tuple):
                texts[key] = msg(value[0], *value[1:])
            elif isinstance(value, list):
                texts[key] = [msg(v) for v in value]
            else:
                texts[key] = msg(value) if any(c.isalpha() for c in value) else value
        if layout == "photo_title":
            texts["photo"] = spec.get("photo", "")
        pages.append(build_layout(spec["theme"], layout, texts))
    return pages


def infer_role(item):
    kind = item.get("type", "text")
    if kind == "text":
        return "title" if item.get("font", 32) >= 40 else "body"
    if kind in ("shape", "line"):
        return "accent"
    return None


def restyle_page(page_data, theme_id):
    """Recolour one page for `theme_id`; photos and pictures stay as they are."""
    t = theme(theme_id)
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
        role = item.get("role") or infer_role(item)
        if role is None or role in FIXED_ROLES:
            if role == "photo_title":
                item["font_family"] = t["title_font"]
                item["font_weight"] = t["title_weight"]
            continue
        if role in ROLE_COLOR:
            item["color"] = QColor(t[ROLE_COLOR[role]])
        if item.get("type", "text") == "text" and role in ROLE_FONT:
            item["font_family"] = t[ROLE_FONT[role]]
            if "role" in item and role in TITLE_ROLES and item.get("font_weight", 400) > 400:
                item["font_weight"] = t["title_weight"]
        elif item.get("type") == "shape":
            item["font_family"] = t["body_font"]
    return page_data
