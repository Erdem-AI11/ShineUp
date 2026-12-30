"""Comments in the editor: their page in the panel, their marks on the slide, and going from one to the next."""
import getpass
from pathlib import Path

from app import comments, together
from app.core import msg


class EditorCommentsMixin:
    comment_chosen = None
    _comment_spot = None            # where the right click was, for the comment written next
    _comments_gone = None           # (the slide's id, what was deleted there last)

    def build_comment_panel(self):
        from app.widgets.comment_panel import CommentPanel
        panel = self.comment_panel = CommentPanel()
        panel.written.connect(self.write_comment)
        panel.answered.connect(lambda number, text: self.change_comments(
            lambda page: comments.add(page, self.comment_author(), text, to=number)))
        panel.changed.connect(lambda number, text: self.change_comments(
            lambda page: comments.change(page, number, text=comments.tidy_text(text))))
        panel.settled.connect(self.settle_comment)
        panel.deleted.connect(self.delete_comment)
        panel.restored.connect(self.restore_comment)
        panel.picked.connect(self.choose_comment)
        panel.onward.connect(self.next_commented_slide)
        panel.named.connect(self.name_commenter)
        return panel

    # ----- who writes ----------------------------------------------------------------------------------
    def comment_author(self):
        from app.account import account
        if account().signed_in:
            return self._account_profile.get("display_name") or account().email.split("@")[0]
        return self.settings.get("comment_name") or getpass.getuser()

    def comment_people(self):
        """Who can be named: everybody in this presentation's comments, and who edits it with us now."""
        found = comments.people(self.design_pages)
        session = self.together.get(str(getattr(self, "_active_workspace_tab_data", "")))
        for name, _at in session.people if session is not None else ():
            if name and name.casefold() not in map(str.casefold, found):
                found.append(name)
        return found

    def tell_mentions(self):
        """Somebody named this person in a comment: the bell says so, once."""
        if not self.settings.get("notify_mentions", True):
            return
        told = self.__dict__.setdefault("_mentions_told", set())
        me = self.comment_author()
        fresh = [one for page in self.design_pages if page.get("comments") for root, answers in comments.threads(page) if not root.get("done")
                 for one in (root, *answers) if one["id"] not in told]
        if not fresh:
            return
        told.update(one["id"] for one in fresh)
        fresh = [one for one in fresh if comments.names_me(one, me, comments.people(self.design_pages))]
        if fresh:
            from app import vault
            one, folder = max(fresh, key=lambda one: one.get("at") or 0), self.active_project_path
            hidden = folder is not None and vault.is_protected(folder)      # its words stay behind the password
            self.notify("people", msg("{0} mentioned you", one.get("author") or "?"), "" if hidden else one["text"][:140], "comment",
                        {"comment": one["id"], "folder": str(folder or "")}, key=f"mention:{one['id']}")

    def go_to_comment(self, number, folder=""):
        """The slide with this comment, here or in the presentation it was seen in."""
        for again in (False, True):
            for row, page in enumerate(getattr(self, "design_pages", None) or ()):
                one = next((one for one in comments.entries(page) if one["id"] == number), None)
                if one is not None and self.pages.currentWidget() is self.create_page:
                    self.slide_strip.setCurrentRow(row)
                    self.choose_comment(one.get("to") or number, focus=False)
                    return True
            if again or not folder or not (Path(folder) / "project.json").is_file():
                return False
            self.open_project(Path(folder))
        return False

    def name_commenter(self, name):
        from app.account import account
        if name and not account().signed_in and name != self.comment_author():
            self.settings["comment_name"] = name
            self.save_settings()
        self.refresh_comments()

    # ----- changing ------------------------------------------------------------------------------------
    def comment_page(self):
        return self.design_pages[min(self.design_index, len(self.design_pages) - 1)]

    def change_comments(self, change):
        made = change(self.comment_page())
        self._comments_gone = None
        self.refresh_comments()
        self.save_recovery_copy()
        return made

    def commented_item(self):
        """The object a new comment would be about."""
        canvas = self.slide_canvas
        if canvas.selection_group or not 0 <= canvas.selected < len(canvas.items):
            return None
        item = canvas.items[canvas.selected]
        return None if item.get("from_master") else item

    def write_comment(self, text):
        canvas, item = self.slide_canvas, self.commented_item()
        x, y = self._comment_spot or (12, 12)
        if item is not None:
            # The object keeps a name of its own from now on, in the undo steps made so far too.
            together.name_items(canvas.items)
            together.name_history(canvas.items, [canvas.undo_stack, canvas.redo_stack])
            x, y = item["x"] + item["w"], item["y"]
        self._comment_spot = None
        made = self.change_comments(lambda page: comments.add(page, self.comment_author(), text, x, y, item["uid"] if item is not None else None))
        if made:
            self.choose_comment(made["id"], focus=False)

    def settle_comment(self, number, done):
        if done:
            self.comment_chosen = None
        self.change_comments(lambda page: comments.change(page, number, done=True if done else None))

    def delete_comment(self, number):
        page = self.comment_page()
        together.name_pages(self.design_pages)
        taken = comments.remove(page, number)
        self._comments_gone = (page["uid"], taken) if taken else None
        self.refresh_comments()
        self.save_recovery_copy()

    def restore_comment(self):
        gone, page = self._comments_gone, self.comment_page()
        if gone and gone[0] == page.get("uid"):
            self.change_comments(lambda one: comments.bring_back(one, gone[1]))

    # ----- showing -------------------------------------------------------------------------------------
    def refresh_comments(self, *_):
        if not hasattr(self, "comment_panel") or not hasattr(self, "slide_canvas") or not getattr(self, "design_pages", None):
            return
        from app.account import account
        canvas, hidden = self.slide_canvas, getattr(self, "master_editing", False)
        page = {} if hidden else self.comment_page()
        found = comments.threads(page)
        if self.comment_chosen not in {root["id"] for root, _ in found}:
            self.comment_chosen = None
        marks = [(root["id"], root.get("item"), root.get("x", 12), root.get("y", 12), 1 + len(answers), bool(root.get("done")))
                 for root, answers in found if not root.get("done") or root["id"] == self.comment_chosen]
        if marks != list(canvas.comment_marks) or canvas.comment_chosen != self.comment_chosen:
            canvas.comment_marks, canvas.comment_chosen = marks, self.comment_chosen
            canvas.update()
        others = sum(comments.open_count(one) for n, one in enumerate(self.design_pages) if n != self.design_index)
        self.comment_panel.setEnabled(not hidden)
        self.comment_panel.put(page, self.comment_chosen, self.comment_author(), self.commented_item() is not None, others,
                               bool(self._comments_gone and self._comments_gone[0] == page.get("uid")), account().signed_in,
                               self.comment_people())
        self.tell_mentions()
        self.slide_strip.viewport().update()

    def comments_on(self, row):
        return comments.open_count(self.design_pages[row]) if row < len(self.design_pages) else 0

    def choose_comment(self, number, focus=True):
        """Opens one comment, from its mark on the slide or in the panel."""
        self.slide_canvas.finish_inline_edit()
        self.comment_chosen = number
        if number is not None:
            self.show_inspector_page(2)
        self.refresh_comments()
        self.comment_panel.show_chosen(focus)

    def new_comment(self, spot=None):
        """The field to write in, for the chosen object or for this slide."""
        if self.pages.currentWidget() is not self.create_page or getattr(self, "master_editing", False):
            return
        self.slide_canvas.finish_inline_edit()
        self._comment_spot, self.comment_chosen = spot, None
        self.show_inspector_page(2)
        self.comment_panel.field.setFocus()

    def next_commented_slide(self):
        total = len(self.design_pages)
        for step in range(1, total):
            number = (self.design_index + step) % total
            if comments.open_count(self.design_pages[number]):
                self.slide_strip.setCurrentRow(number)
                self.choose_comment(comments.threads(self.comment_page())[0][0]["id"], focus=False)
                return
