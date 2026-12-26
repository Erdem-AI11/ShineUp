"""The market's catalogue: the features to be sold, and the presentations on its shelf.

A presentation is one designed and saved in Shine Up. Each has a folder in assets/market, named in market.json's "items":
    item.json          {"category": "education", "name": {"tr": ..., "en": ...}, "about": {"tr": ..., "en": ...}}
                       and "usd": 2.99 when it is paid
    presentation.zip   the saved presentation's folder (app.account.pack_folder makes it)
    cover.png          a paid one's picture, in place of presentation.zip
This code is public, so a paid presentation itself must never be put there.
"""
import io
import json
import re
import sys
import unicodedata
import zipfile
from functools import lru_cache

from app.core import APP_DIR

# Shown only when Shine Up runs from its source until the market opens for everyone.
MARKET_ENABLED = not getattr(sys, "frozen", False)

MARKET_DIR = APP_DIR / "assets" / "market"
# What Shine Up will sell. Nothing that is free today belongs here, and whether someone has bought
# one must be decided by the server: this code is public, so a lock in it alone could be removed.
FEATURES = (
    {"id": "cloud", "name": "Cloud backup",
     "about": "Your presentations are kept safe in the cloud and follow you to any computer you sign in on. Up to 1 GB."},
    {"id": "share", "name": "Share with a code",
     "about": "Give a short code, and whoever types it opens a copy of your presentation."},
    {"id": "polls", "name": "Poll reports",
     "about": "The answers of every live poll, saved as a table and charts when the show ends."},
    {"id": "themes", "name": "Special themes",
     "about": "New colours, fonts and backgrounds made to go together, for your whole presentation."},
    {"id": "reports", "name": "Student reports",
     "about": "After a contest, a page for every student: each answer, the right one and how the class did."},
    {"id": "narration", "name": "Voice recording",
     "about": "Talk through your slides once and get a video that can be watched later."},
    {"id": "brand", "name": "Brand theme",
     "about": "Your own logo, colours and fonts on every slide at once."},
    {"id": "camera", "name": "Camera on the slide",
     "about": "Your camera, live on the slide: where you want it, as a rectangle or a circle, up to 4K."},
    {"id": "captions", "name": "Live captions",
     "about": "What you say, written on the slide for the whole show. Without Pro, 10 minutes in each show."},
    {"id": "contests", "name": "Large contests",
     "about": "Up to 200 players in one contest. Without Pro, up to 30."},
    {"id": "models", "name": "3D models",
     "about": "As many as you like in one presentation. Without Pro, up to 4."},
    {"id": "transitions", "name": "Epic transitions",
     "about": "Cube, page turn, shatter, light burst, gallery, zoom and map between your slides."},
    {"id": "remote", "name": "Phone remote",
     "about": "Move through your show from your phone: next, back, notes and music."},
)
CATEGORY_NAMES = {"education": "Education", "business": "Business", "games": "Games", "personal": "Personal"}


class MarketItem:
    """One presentation on the shelf."""

    def __init__(self, folder):
        facts = json.loads((folder / "item.json").read_text(encoding="utf-8"))
        self.id, self.folder = folder.name, folder
        self.category, self.names, self.abouts = facts["category"], facts["name"], facts["about"]
        self.usd = float(facts.get("usd") or 0)
        self.slides = []
        if not self.usd:
            with zipfile.ZipFile(folder / "presentation.zip") as archive:
                self.slides = ["slides/" + name for name in json.loads(archive.read("project.json"))["slides"]]
            if not self.slides:
                raise ValueError(f"{folder.name}: no slides")

    def name(self, language):
        return worded(self.names, language)

    def about(self, language):
        return worded(self.abouts, language)

    def packed(self):
        return (self.folder / "presentation.zip").read_bytes()

    def pictures(self):
        """Its slides as PNG data, one by one; a paid one only has its cover."""
        if self.usd:
            yield (self.folder / "cover.png").read_bytes()
            return
        with zipfile.ZipFile(io.BytesIO(self.packed())) as archive:
            for name in self.slides:
                yield archive.read(name)


@lru_cache(maxsize=1)
def catalogue():
    """The presentations; one that cannot be read is left out."""
    try:
        market = json.loads((MARKET_DIR / "market.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = []
    for name in market.get("items", []):
        try:
            items.append(MarketItem(MARKET_DIR / name))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue
    return items


def worded(values, language):
    """The Turkish text in Turkish, the English one in every other language."""
    return values.get("tr" if language == "tr" else "en") or next(iter(values.values()))


def price_text(usd, language):
    return f"${usd:.2f}" if language == "en" else f"{usd:.2f} $".replace(".", ",")


def plain(text):
    """Lower-case letters without accents, so "gunes" finds "Güneş"."""
    text = unicodedata.normalize("NFKD", str(text).replace("ı", "i").replace("İ", "i")).lower()
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def matches(item, words):
    text = plain(" ".join([*item.names.values(), *item.abouts.values()]))
    return all(word in text for word in re.split(r"\s+", plain(words).strip()))
