"""Editing a presentation with a friend on the same network: the editor's side of app/together.py."""
import sys
import time
from collections import Counter
from copy import deepcopy

from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QApplication

from app import together
from app.core import MEDIA_DIR, msg

SHARED_DIR = MEDIA_DIR.parent / "together"       # pictures and videos that came from a friend
OPEN = not getattr(sys, "frozen", False)        # not in the installed app yet: untried between two real computers
HAND_OFF = 60           # seconds without a change after which an object someone left selected is free again


def available():
    return OPEN


def networks():
    """[(address, the network's name)] of this computer, the likeliest first; a Hamachi network is one of them."""
    from PySide6.QtNetwork import QNetworkInterface
    from app.phone_remote import local_addresses
    names = {entry.ip().toString(): one.humanReadableName() for one in QNetworkInterface.allInterfaces()
             for entry in one.addressEntries()}
    return [(address, names.get(address, address)) for address in local_addresses()]


class TabView:
    """The presentation of one tab, wherever it is kept: on the canvas while its tab is in front, in the tab's
    stored state while it is not."""

    def __init__(self, window, key):
        self.window, self.key = window, key
        self.names = {}                     # {(slide, object): who has it in hand}
        self.named = None                   # the stored slide whose copy for the canvas is up to date
        self.hand = None, 0.0               # what was last in hand here, and since when
        self.stale = set()                  # slides whose small pictures are to be drawn again
        self.drawing = QTimer(window, singleShot=True, interval=350)
        self.drawing.timeout.connect(self.draw_small)

    def live(self):
        return self.window._active_workspace_tab_data == self.key

    def state(self):
        window = self.window
        return window._scratch_tab_states.get(self.key) or window._project_tab_states.get(self.key) or {}

    def ready(self):
        window = self.window
        if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
            return False                    # a window or menu works on a slide it was given: it finishes first
        if self.live():
            return not (window._tab_switching or getattr(window, "master_editing", False) or window.all_text_open())
        return bool(self.state().get("design_pages"))

    # ----- reading ---------------------------------------------------------------------------------------
    def pages(self):
        window = self.window
        if self.live():
            pages, here, canvas = window.design_pages, window.design_index, window.slide_canvas
            together.name_pages(pages)
            for number, page in enumerate(pages):
                if number != here:
                    together.name_items(page["items"])
            items = [item for item in canvas.items if id(item) not in canvas.empty_timers]
            together.name_items(items)
            now = {**pages[here], "items": items, "background": canvas.background,
                   "background_image": canvas.background_image, "background_style": canvas.background_style}
            return [*pages[:here], now, *pages[here + 1:]]
        state = self.state()
        pages = state["design_pages"]
        together.name_pages(pages)
        for page in pages:
            together.name_items(page["items"])
        here = min(state.get("design_index", 0), len(pages) - 1)
        if self.named is not pages[here]:
            self.lay_out(state)
        return pages

    def lay_out(self, state):
        """The stored canvas of the open slide follows that slide."""
        pages = state["design_pages"]
        page = pages[min(state.get("design_index", 0), len(pages) - 1)]
        self.named = page
        state.update(canvas_items=[dict(item) for item in page["items"]], canvas_background=QColor(page["background"]),
                     canvas_background_image=page.get("background_image") or "",
                     canvas_background_style=deepcopy(page.get("background_style")))
        if state.get("canvas_selected", -1) >= len(page["items"]):
            state["canvas_selected"] = -1

    def start(self):
        """Ids for everything, the undo steps made so far included."""
        window, canvas = self.window, self.window.slide_canvas
        pages = self.pages()
        for page in pages:
            here = page["uid"] == window.design_pages[window.design_index].get("uid")
            together.name_history(page["items"], [canvas.undo_stack, canvas.redo_stack] if here
                                  else [page.get("undo") or [], page.get("redo") or []])

    # ----- writing ---------------------------------------------------------------------------------------
    def take(self, ops, shared):
        if ops:
            self.take_live(ops, shared) if self.live() else self.take_stored(ops, shared)

    def take_stored(self, ops, shared):
        self.pages()
        state = self.state()
        pages = state["design_pages"] = list(state["design_pages"])
        open_page = pages[min(state.get("design_index", 0), len(pages) - 1)]
        chosen = state.get("canvas_selected", -1)
        chosen = open_page["items"][chosen].get("uid") if 0 <= chosen < len(open_page["items"]) else None

        def stacks(page):
            own = [page.get("undo") or [], page.get("redo") or []]
            return own + ([state.get("canvas_undo") or [], state.get("canvas_redo") or []] if page is open_page else [])
        before = [page["uid"] for page in pages]
        looks, moved = together.apply_to_pages(pages, ops, shared, stacks)
        at = next((i for i, page in enumerate(pages) if page is open_page), None)
        if at is None:
            at = min(state.get("design_index", 0), len(pages) - 1)
            state.update(canvas_undo=list(pages[at].get("undo") or []), canvas_redo=list(pages[at].get("redo") or []))
        state["design_index"] = at
        state["canvas_selected"] = next((i for i, item in enumerate(pages[at]["items"])
                                         if chosen and item.get("uid") == chosen), -1)
        icons = dict(zip(before, state.get("strip_icons") or ()))
        state["strip_icons"] = [None if page["uid"] in looks else icons.get(page["uid"]) for page in pages]
        self.lay_out(state)

    def take_live(self, ops, shared):
        window, canvas = self.window, self.window.slide_canvas
        self.pages()                                    # ids for what was just made
        pages = window.design_pages
        page = pages[window.design_index]
        kept = page["items"]                            # as last written: the editor compares with it
        size = page.get("size")
        chosen = canvas.items[canvas.selected] if 0 <= canvas.selected < len(canvas.items) else None
        group = [canvas.items[i] for i in canvas.selection_group if i < len(canvas.items)]
        page.update(items=list(canvas.items), background=canvas.background, background_image=canvas.background_image,
                    background_style=canvas.background_style)
        icons = {}
        if window.slide_strip.count() == len(pages):
            icons = {one["uid"]: window.slide_strip.item(i).icon() for i, one in enumerate(pages)}
        looks, moved = together.apply_to_pages(
            pages, ops, shared, lambda one: [canvas.undo_stack, canvas.redo_stack] if one is page
            else [one.get("undo") or [], one.get("redo") or []])
        if all(one is not page for one in pages):       # the other person took this slide away
            window.show_design_page(min(window.design_index, len(pages) - 1))
            window.rebuild_slide_strip([icons.get(one["uid"]) for one in pages])
            return
        window.design_index = next(i for i, one in enumerate(pages) if one is page)
        canvas.items = page["items"]
        canvas.background = QColor(page["background"])
        canvas.background_image = page.get("background_image") or ""
        canvas.background_style = page.get("background_style")
        page["items"] = kept
        where = {id(item): i for i, item in enumerate(canvas.items)}
        canvas._selected = where.get(id(chosen), -1)
        canvas.selection_group = [where[id(item)] for item in group if id(item) in where]
        canvas.hovered = -1
        if canvas.edited_item is not None and id(canvas.edited_item) not in where:
            canvas.finish_inline_edit()
        if chosen is not None and canvas._selected < 0:
            canvas.release_selection()
        if moved:
            window.capture_design_page()
            if page.get("size") != size:
                window.show_design_page(window.design_index)
            window.rebuild_slide_strip([None if one["uid"] in looks else icons.get(one["uid"])
                                        for one in window.design_pages])
        else:
            self.stale |= looks
            self.drawing.start() if not self.drawing.isActive() else None
        window.refresh_comments()
        canvas.update()

    def draw_small(self):
        """The small pictures beside the slide, a few at a time, and the list of layers."""
        window = self.window
        if not self.live():
            self.stale.clear()
            return
        if window.slide_strip.count() != len(window.design_pages) or getattr(window, "master_editing", False):
            return
        for _ in range(3):
            if not self.stale:
                break
            uid = self.stale.pop()
            number = next((i for i, page in enumerate(window.design_pages) if page.get("uid") == uid), -1)
            if number == window.design_index:
                window.queue_thumbnail()
                window.refresh_layer_list()
            elif number >= 0:
                picture = window.render_design_page(window.design_pages[number], 256, 144)
                window.slide_strip.item(number).setIcon(QIcon(QPixmap.fromImage(picture)))
        if self.stale:
            self.drawing.start()

    def file_came(self, path):
        window = self.window
        for name in ("slide_canvas", "page_renderer", "live_renderer"):
            cache = getattr(getattr(window, name, None), "image_cache", None)
            if cache is not None and path in cache:
                cache.held -= cache.weight(cache[path])
                del cache[path]
        if self.live():
            window.slide_canvas.update()
            for page in window.design_pages:
                if any(item.get("path") == path for item in page["items"]):
                    self.stale.add(page.get("uid"))
            self.stale.add(window.design_pages[window.design_index].get("uid"))
            self.drawing.start()
        else:
            self.state()["strip_icons"] = ()

    # ----- who has what in hand -----------------------------------------------------------------------------
    def in_editor(self):
        return self.live() and self.window.pages.currentWidget() is self.window.create_page

    def place(self):
        return self.window.design_index + 1 if self.in_editor() else 0

    def holding(self):
        window, canvas = self.window, self.window.slide_canvas
        if self.live():
            self.mark()
        if not self.in_editor():
            return set()
        numbers = canvas.selection_group or [canvas.selected]
        items = [canvas.items[i] for i in numbers if 0 <= i < len(canvas.items)]
        if canvas.edited_item is not None:
            items.append(canvas.edited_item)
        page = window.design_pages[window.design_index].get("uid")
        found = {(page, item["uid"]) for item in items if item.get("uid") and not item.get("from_master")}
        now = [found, [(item.get("text"), item.get("x"), item.get("y"), item.get("w"), item.get("h")) for item in items]]
        if now != self.hand[0]:
            self.hand = now, time.monotonic()
        if time.monotonic() - self.hand[1] > HAND_OFF and not (canvas.dragging or canvas.resizing):
            return set()
        return found

    def hold(self, names, first):
        self.names = names
        if self.live():
            if not first and self.holding() & names.keys():
                self.window.slide_canvas.release_selection()      # both took it at once: the one who shares keeps it
            self.mark()

    def mark(self):
        """The canvas shows what the other person has, and leaves it alone."""
        window, canvas = self.window, self.window.slide_canvas
        page = window.design_pages[window.design_index].get("uid")
        mine = {canvas.items[i].get("uid") for i in canvas.selection_group or [canvas.selected]
                if 0 <= i < len(canvas.items)}
        held = {uid: name for (on, uid), name in self.names.items() if on == page and uid not in mine}
        if held != canvas.held_by_others:
            canvas.held_by_others = held
            canvas.update()


class TogetherMixin:
    @property
    def together(self):
        """{tab: its shared editing}"""
        return self.__dict__.setdefault("_together", {})

    def together_name(self, then):
        """The name the other person sees. Signed out: None, and `then` goes on once they have signed in."""
        from app.account import account
        if not account().signed_in:
            self.open_account(then)
            return None
        return self._account_profile.get("display_name") or account().email.split("@")[0]

    def share_together(self):
        """Edit the open presentation with a friend: a code for them, or who is here when it is shared already."""
        from app.widgets.together_window import ShareWindow
        key = self._active_workspace_tab_data
        if self.pages.currentWidget() is not self.create_page or not self.design_pages \
                or not (key in self._scratch_tab_states or key in self._project_tab_states):
            return None
        session = self.together.get(key)
        if session is None:
            name = self.together_name(self.share_together)
            if name is None:
                return None
            self.slide_canvas.finish_inline_edit()
            view = TabView(self, key)
            view.start()
            session = together.Host(view, name, self.workspace_tabs.tabText(self.workspace_tabs.currentIndex()),
                                    SHARED_DIR, self)
            if not session.open([address for address, _name in networks()]):
                session.deleteLater()
                return None
            self.follow_together(key, session)
        window = ShareWindow(self, session)
        window.show()
        return window

    def join_together(self):
        from app.widgets.together_window import JoinWindow
        name = self.together_name(self.join_together)
        if name is None:
            return None
        window = JoinWindow(self, name)
        window.show()
        return window

    def start_joining(self, code, name):
        view = TabView(self, None)
        session = together.Guest(view, name, code, SHARED_DIR, self)
        session.arrived.connect(lambda title, pages: self.together_arrived(session, title, pages))
        return session

    def together_arrived(self, session, title, pages):
        first = pages[0]
        key = self.create_scratch_tab(dict(
            design_pages=pages, canvas_items=[dict(item) for item in first["items"]],
            canvas_background=QColor(first["background"]), canvas_background_image=first.get("background_image", ""),
            canvas_background_style=first.get("background_style"), slides=[]), title=title or None)
        if title:
            self._named_drafts.add(key)
        self.saved_signatures[key] = None               # nothing of it is saved here yet
        session.view.key = key
        self.follow_together(key, session)

    def follow_together(self, key, session):
        self.together[key] = session
        session.changed.connect(lambda: self.together_changed(session))
        if not self.__dict__.get("_together_watch"):
            self._together_watch = True
            self.workspace_tabs.countChanged.connect(lambda: QTimer.singleShot(0, self, self.end_closed_together))
        session.seen = session.status
        self.show_together()

    def together_changed(self, session):
        """Someone came, left or ended it: said once, and shown on the tab."""
        key = next((one for one, other in self.together.items() if other is session), None)
        if key is None:
            return
        before, session.seen = getattr(session, "seen", ""), session.status
        known, now = getattr(session, "known", None), Counter(name for name, _at in session.people)
        hosting = isinstance(session, together.Host)
        # A guest hears of those who come after; the first time it is told who is there, that is everybody.
        if session.status in ("together", "waiting") and (hosting or session.told_people):
            session.known = now
            if hosting or known is not None:
                for name in (now - (known or Counter())).elements():
                    self.notify("people", msg("{0} is editing with you", name))
                for name in ((known or Counter()) - now).elements():
                    self.notify("people", msg("{0} left the shared presentation", name))
        if session.status != before:
            if session.status == "ended":
                del self.together[key]
                if self._active_workspace_tab_data == key:
                    self.slide_canvas.held_by_others = {}
                    self.slide_canvas.update()
                if session.why in ("bye", "lost"):
                    self.notify("people", msg("Editing together ended"), msg("The presentation stays open here."))
        self.show_together()

    def show_together(self):
        self.workspace_tabs.shared = {key: one.status == "together" for key, one in self.together.items()}
        self.workspace_tabs.shared_changed()

    def together_moved(self, old, new):
        """The first save gives a presentation's tab another name inside the app."""
        session = self.together.pop(old, None)
        if session is not None:
            self.together[new] = session
            session.view.key = new
            self.show_together()

    def end_closed_together(self):
        open_tabs = {self.workspace_tabs.tabData(i) for i in range(self.workspace_tabs.count())}
        for key, session in list(self.together.items()):
            if key not in open_tabs:
                session.end()

    def end_together(self):
        for session in list(self.together.values()):
            session.end()
