"""Create with code: commands on the left, and the slides they make beside them, in the size chosen.

A file dropped here is read as text; what the words can do is in app/slide_script.py. A page of HTML becomes one slide that
shows the page itself: it runs, closed off (app/widgets/web_view.py), only once Start is pressed."""
import json
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPixmap, QTextCursor
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QPlainTextEdit, QScrollArea, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from app import core, design, web_slides
from app.code_colours import SUFFIXES, clean, parts, read_code
from app.code_items import FACE, LOOKS, _unit_font
from app.core import IMAGE_EXTENSIONS, msg, set_caption
from app.slide_script import MAX_TEXT, Script, build_page, example, guarded, snippet, word_for
from app.slide_size import put_size, slide_size
from app.widgets.code_edit import Colours, code_key
from app.widgets.home_list import Washed, Words
from app.widgets.presentations_page import Title
from app.widgets.size_choice import size_menu, size_name

BUTTONS = (("slide", "Slide"), ("title", "Title"), ("text", "Text"), ("list", "List"), ("image", "Image"), ("icon", "Icon"), ("shape", "Shape"),
           ("chart", "Chart"), ("table", "Table"), ("code", "Code"), ("column", "Column"), ("theme", "Theme"), ("background", "Background"),
           ("notes", "Notes"))


class Commands(QPlainTextEdit):
    """The writing itself, its lines numbered."""
    indents = False

    def __init__(self, find):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setAcceptDrops(False)                       # the page takes what is dropped, wherever that is
        self.document().setDocumentMargin(8)
        font = _unit_font()
        font.setPixelSize(15)
        self.setFont(font)
        self.look, self.numbers = LOOKS["dark"], QWidget(self)
        self.numbers.paintEvent = self.paint_numbers
        self.colours = Colours(self.document(), find, {})
        self.blockCountChanged.connect(lambda _count: self.make_room())
        self.updateRequest.connect(self.moved)
        self.cursorPositionChanged.connect(self.numbers.update)

    def dress(self, c):
        self.look = {**LOOKS["light" if c["light"] else "dark"], "wrong": "#c8102e" if c["light"] else "#ff6b6b"}
        self.colours.inks = self.look
        self.setStyleSheet(f"QPlainTextEdit {{background:{c['panel']};color:{self.look['ink']};border:0;border-radius:{design.CORNER}px;"
                           f"font-family:'{FACE}';font-size:15px;"
                           f"selection-background-color:{'#ffd2c4' if c['light'] else '#6b2f1f'};selection-color:{self.look['ink']};}}" + design.SCROLL)
        self.colours.rehighlight()
        self.make_room()

    def room(self):
        return round(QFontMetricsF(self.font()).horizontalAdvance("0") * max(2, len(str(self.blockCount())))) + 26

    def make_room(self):
        self.setViewportMargins(self.room(), 0, 0, 0)
        self.numbers.setGeometry(0, 0, self.room(), self.height())
        self.numbers.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.make_room()

    def moved(self, _area, _down):
        self.numbers.update()

    def paint_numbers(self, _event):
        p, block, here = QPainter(self.numbers), self.firstVisibleBlock(), self.textCursor().blockNumber()
        p.setFont(self.font())
        while block.isValid():
            box = self.blockBoundingGeometry(block).translated(self.contentOffset())
            if box.top() > self.height():
                break
            p.setPen(QColor(self.look["ink" if block.blockNumber() == here else "number_ink"]))
            p.drawText(QRectF(0, box.top(), self.room() - 12, self.fontMetrics().height()), Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
            block = block.next()
        p.end()

    def insertFromMimeData(self, source):
        if source.hasText():
            self.textCursor().insertText(clean(source.text())[:web_slides.MOST])

    def keyPressEvent(self, event):
        if not code_key(self, event):
            super().keyPressEvent(event)

    def event(self, event):
        if event.type() == event.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.keyPressEvent(event)
            return True
        return super().event(event)

    def replace(self, text):
        """Another text in place of this one, as one step that undo takes back."""
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        cursor.insertText(text)
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        self.setTextCursor(cursor)

    def put_line(self, text):
        """`text` as lines of its own at the cursor."""
        cursor = self.textCursor()
        cursor.beginEditBlock()
        if cursor.block().text().strip():
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            cursor.insertText("\n")
        else:
            cursor.select(QTextCursor.SelectionType.LineUnderCursor)
            text = text.lstrip("\n") if not cursor.block().previous().text().strip() else text
        after = cursor.block().next()
        if text.endswith("\n") and after.isValid():
            text = text[:-1]
        cursor.insertText(text)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.setFocus()


class Slides(QWidget):
    """The slides in their own shape, as many beside each other as the size leaves room for."""
    chosen = Signal(int)
    GAP, FOOT = 18, 24

    def __init__(self, render):
        super().__init__()
        self.render_page, self.pages, self.keys, self.current = render, [], [], -1
        self.pictures = OrderedDict()
        self.size_, self.box, self.across = (960, 540), QSize(10, 10), 1
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_pages(self, pages, size):
        self.pages, self.size_ = pages, slide_size({"size": size})
        self.keys = [repr(page) for page in pages]
        self.arrange()

    def arrange(self):
        view = self.parentWidget()
        if view is None:
            return
        wide, tall = self.size_
        room, high = max(80, view.width() - 6), max(80, view.height() * .86 - self.FOOT)
        width = round(min(room, high * wide / tall))
        self.across = max(1, int((room + self.GAP) // (width + self.GAP)))
        self.box = QSize(width, round(width * tall / wide))
        rows = -(-len(self.pages) // self.across)
        self.setFixedHeight(max(1, rows * (self.box.height() + self.FOOT + self.GAP)))
        self.update()

    def spot(self, number):
        room = self.parentWidget().width() - 6
        left = (room - self.across * self.box.width() - (self.across - 1) * self.GAP) / 2
        return QRectF(3 + left + number % self.across * (self.box.width() + self.GAP),
                      3 + number // self.across * (self.box.height() + self.FOOT + self.GAP), self.box.width(), self.box.height())

    def picture(self, number):
        ratio = self.devicePixelRatioF()
        key = self.keys[number], self.box.width(), ratio
        made = self.pictures.get(key)
        if made is None:
            made = QPixmap.fromImage(self.render_page(self.pages[number], round(self.box.width() * ratio), round(self.box.height() * ratio)))
            made.setDevicePixelRatio(ratio)
            self.pictures[key] = made
            while len(self.pictures) > 40:
                self.pictures.popitem(last=False)
        self.pictures.move_to_end(key)
        return made

    def paintEvent(self, event):
        p, c, area = QPainter(self), design.tokens(self), QRectF(event.rect())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(design.face(design.NOTE, True))
        for number in range(len(self.pages)):
            box = self.spot(number)
            if not box.adjusted(-4, -4, 4, self.FOOT).intersects(area):
                continue
            p.drawPixmap(box.topLeft(), self.picture(number))
            here = number == self.current
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c["mark"] if here else c["rule"]), 2 if here else 1))
            p.drawRect(box.adjusted(-1, -1, 1, 1) if here else box.adjusted(-.5, -.5, .5, .5))
            p.setPen(QColor(c["ink"] if here else c["muted"]))
            p.drawText(QRectF(box.left(), box.bottom() + 4, box.width(), 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(number + 1))
        p.end()

    def mousePressEvent(self, event):
        number = next((n for n in range(len(self.pages)) if self.spot(n).contains(event.position())), -1)
        if number >= 0:
            self.chosen.emit(number)


class SizeButton(design.WorkButton):
    """The slide's size: its shape in small, its name and an arrow."""

    def sizeHint(self):
        return super().sizeHint() + QSize(42, 0)

    size_ = (960, 540)

    def paintEvent(self, _event):
        c, p = design.tokens(self), QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(c["mark"]), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["field_over" if self.underMouse() or self.isDown() else "field"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), design.CORNER, design.CORNER)
        wide, tall = self.size_
        scale = 14 / max(wide, tall)
        shape = QRectF(0, 0, wide * scale, tall * scale)
        shape.moveCenter(QPointF(19, self.height() / 2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(c["ink"]), 1.3))
        p.drawRect(shape)
        p.setFont(design.face(design.SMALL, True))
        p.drawText(QRectF(34, 0, self.width() - 56, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())
        x, y = self.width() - 15, self.height() / 2
        p.setPen(QPen(QColor(c["muted"]), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])
        p.end()


class Flow(QWidget):
    """The command buttons, on as many lines as they need."""
    SPACE = 6

    def __init__(self, buttons):
        super().__init__()
        self.buttons = buttons
        for button in buttons:
            button.setParent(self)

    def arrange(self):
        x = y = 0
        for button in self.buttons:
            wide = button.sizeHint().width()
            if x and x + wide > self.width():
                x, y = 0, y + design.CONTROL + self.SPACE
            button.setGeometry(x, y, wide, design.CONTROL)
            x += wide + self.SPACE
        self.setFixedHeight(y + design.CONTROL)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()


class CodePage(Washed):
    EDGE = 28
    made = Signal(object, str)                       # the pages, and the presentation's name
    presented = Signal(object)                       # one page, to be seen on the full screen
    changed = Signal(object)                         # the page of HTML that was taken from a slide to be changed

    def __init__(self, render, foot):
        super().__init__()
        self.setObjectName("codePage")
        self.setAcceptDrops(True)
        self.nav_name, self.foot = "Home", foot
        self.size_choice, self.folder, self.script, self.loaded = None, None, Script(""), False
        self.title = Title()
        set_caption(self.title, "setText", msg("Create with code"))
        self.size_button = SizeButton()
        self.size_button.clicked.connect(self.choose_size)
        self.open_button, self.make_button = design.WorkButton(), design.WorkButton("main")
        set_caption(self.open_button, "setText", msg("Open file"))
        set_caption(self.make_button, "setText", msg("Create presentation"))
        self.make_button.setToolTip("Ctrl+Enter")
        self.open_button.clicked.connect(lambda _=False: self.choose_file())
        self.make_button.clicked.connect(lambda _=False: self.create())
        head = QHBoxLayout()
        head.setSpacing(design.GAP)
        head.addWidget(self.title)
        head.addStretch(1)
        for button in (self.size_button, self.open_button, self.make_button):
            head.addWidget(button)
        keys = []
        for command, name in BUTTONS:
            key = design.WorkButton()
            set_caption(key, "setText", msg(name))
            key.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            key.clicked.connect(lambda _=False, command=command: self.write(command))
            keys.append(key)
        self.keys, self.web, self.editing = Flow(keys), None, None
        self.editor = Commands(self.read)
        self.editor.textChanged.connect(self.typed)
        self.editor.cursorPositionChanged.connect(self.follow)
        self.editor.installEventFilter(self)
        self.problem = Words(design.SMALL)
        self.problem.setFixedHeight(24)
        self.problem.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        left = QVBoxLayout()
        left.setSpacing(10)
        left.addWidget(self.keys)
        left.addWidget(self.editor, 1)
        left.addWidget(self.problem)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea {background:transparent;}")
        self.scroll.verticalScrollBar().setStyleSheet(design.SCROLL)
        self.slides = Slides(render)
        self.slides.chosen.connect(self.go_to)
        self.scroll.setWidget(self.slides)
        self.scroll.viewport().setAutoFillBackground(False)
        self.slides.setAutoFillBackground(False)
        self.scroll.viewport().installEventFilter(self)
        halves = QHBoxLayout()
        halves.setSpacing(24)
        halves.addLayout(left, 1)
        self.right = QStackedWidget()
        self.right.addWidget(self.scroll)
        halves.addWidget(self.right, 1)
        self.whole = QVBoxLayout(self)
        self.whole.setSpacing(12)
        self.whole.addLayout(head)
        self.whole.addLayout(halves, 1)
        self.drawing, self.saving = QTimer(self), QTimer(self)
        for timer, wait, call in ((self.drawing, 120, self.draw), (self.saving, 800, self.keep)):
            timer.setSingleShot(True)
            timer.setInterval(wait)
            timer.timeout.connect(call)
        self.show_size()

    # ----- the page -----------------------------------------------------------------------------------------
    def showEvent(self, event):
        if not event.spontaneous():
            self.whole.setContentsMargins(self.EDGE, 22, self.EDGE - 8, self.foot())
            if not self.loaded:
                self.load()
            self.say()
            QTimer.singleShot(0, self.editor.setFocus)
        super().showEvent(event)

    def say(self):
        """The theme and the language of now."""
        self.editor.dress(design.tokens(self))
        self.show_size()
        self.keys.arrange()
        if self.loaded:
            self.script = None
            self.editor.colours.text = None
            self.editor.colours.rehighlight()
            self.draw()

    def eventFilter(self, watched, event):
        if watched is self.scroll.viewport() and event.type() == event.Type.Resize:
            self.slides.arrange()
        elif watched is self.editor and event.type() == event.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) \
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.create()
            return True
        return False

    # ----- the text -----------------------------------------------------------------------------------------
    def is_web(self):
        return web_slides.is_html(self.editor.toPlainText())

    def read(self, text):
        if web_slides.is_html(text):
            self.script = Script("")
            self.script.text = text[:MAX_TEXT]
            return parts(text, "html") if len(text) <= MAX_TEXT else []
        self.script = Script(text, self.folder)
        return self.script.marks

    def current_script(self):
        text = self.editor.toPlainText()
        if self.script is None or self.script.text != text[:MAX_TEXT]:
            self.read(text)
        return self.script

    def typed(self):
        self.drawing.start()
        self.saving.start()

    def draw_web(self):
        if self.web is None:
            from app.widgets.web_panel import WebPanel
            self.web = WebPanel()
            self.web.said.connect(self.problem.setText)
            self.web.present.connect(self.show_full)
            self.right.addWidget(self.web)
        self.keys.hide()
        self.right.setCurrentWidget(self.web)
        html = self.editor.toPlainText()
        if html != self.web.html:
            self.problem.setText(str(msg("Files beside this page will not be shown.")) if web_slides.wants_files(html) else "")
            self.problem.setToolTip(self.problem.words)
        self.web.show_page(html, self.size_choice)
        self.make_button.setEnabled(True)

    def web_page(self):
        """The page of HTML as a slide of its own."""
        html, size = self.editor.toPlainText()[:web_slides.MOST], slide_size({"size": self.size_choice})
        if self.web is not None and self.web.on:
            web_slides.trust(html)                       # it runs here already, as it is written now
        page = {"background": QColor("#000000"), "items": [web_slides.new_item(html, self.web.picture() if self.web else None, size)]}
        return put_size(page, self.size_choice)

    def show_full(self):
        web_slides.trust(self.editor.toPlainText()[:web_slides.MOST])      # asked for here, as with Start
        self.web.stop()
        self.presented.emit(self.web_page())

    def edit_web(self, html, size, about):
        """The code of a page that is on a slide already; `about` goes back with it."""
        self.keep_now()
        self.editing = about
        self.size_choice = size
        self.loaded = True
        self.editor.setPlainText(html)
        self.editor.colours.text = None
        self.editor.colours.rehighlight()
        self.name_button()
        self.show_size()
        self.draw()

    def name_button(self):
        set_caption(self.make_button, "setText", msg("Save") if self.editing else msg("Create presentation"))
        self.size_button.setVisible(not self.editing)
        self.open_button.setVisible(not self.editing)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.editing and not event.spontaneous():       # left without saving: the text from before is there again
            self.editing, self.loaded = None, False
            self.name_button()

    def draw(self):
        if self.is_web():
            self.draw_web()
            return
        if self.web is not None and self.right.currentWidget() is self.web:
            self.right.setCurrentWidget(self.scroll)
            self.keys.show()
            self.keys.arrange()
        script = self.current_script()
        self.slides.show_pages([build_page(slide, self.size_choice) for slide in script.slides], self.size_choice)
        self.make_button.setEnabled(bool(script.slides))
        if script.wrong:
            line, words = script.wrong[0]
            self.problem.setText(str(msg("Line {0}: {1}", line + 1, words)))
            self.problem.setToolTip(self.problem.words)
        else:
            self.problem.setText("")
            self.problem.setToolTip("")
        self.follow()

    def follow(self):
        """The slide the cursor is in has the frame, and comes into view."""
        if self.script is None or self.drawing.isActive() or self.is_web():
            return
        number = self.script.slide_at(self.editor.textCursor().blockNumber()) if self.script.slides else -1
        if number < len(self.slides.pages):
            if number != self.slides.current:
                self.slides.current = number
                self.slides.update()
            if number >= 0:
                box = self.slides.spot(number)
                bar = self.scroll.verticalScrollBar()
                if box.top() < bar.value() or box.bottom() + self.slides.FOOT > bar.value() + self.scroll.viewport().height():
                    bar.setValue(round(box.top()) - 3)

    def go_to(self, number):
        script = self.current_script()
        if number < len(script.slides):
            first = script.slides[number].line
            last = script.slides[number + 1].line - 1 if number + 1 < len(script.slides) else self.editor.blockCount() - 1
            document = self.editor.document()
            while last > first and not document.findBlockByNumber(last).text().strip():
                last -= 1
            cursor = QTextCursor(document.findBlockByNumber(last))
            cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
            self.editor.setTextCursor(cursor)
            self.editor.setFocus()

    def write(self, command):
        if command == "image":
            names = " ".join(f"*{suffix}" for suffix in sorted(IMAGE_EXTENSIONS))
            path, _ = QFileDialog.getOpenFileName(self, str(msg("Image")), "", f"{msg('Image')} ({names})")
            if path:
                self.add_picture(path)
        elif command == "theme":
            self.choose_theme()
        else:
            self.editor.put_line(snippet(command))

    def add_picture(self, path):
        self.editor.put_line(f"{word_for('image')} {Path(path)}\n")

    def choose_theme(self):
        from app.core import presentation_menu
        from app.themes import THEMES
        menu = presentation_menu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        for theme in THEMES.values():
            name = str(msg(theme["name"]))
            menu.addAction(name).triggered.connect(lambda _=False, name=name: self.editor.put_line(f"{word_for('theme')} {name}\n"))
        key = self.keys.buttons[[command for command, _name in BUTTONS].index("theme")]
        menu.exec(key.mapToGlobal(key.rect().bottomLeft()))

    # ----- files --------------------------------------------------------------------------------------------
    def choose_file(self):
        names = " ".join(f"*{suffix}" for suffix in SUFFIXES)
        path, _ = QFileDialog.getOpenFileName(self, str(msg("Open file")), "", f"{msg('Text and code')} ({names})")
        if path:
            self.take_file(path)

    def take_file(self, path):
        """A text of commands takes the place of the one here; program code becomes a code box on the slide."""
        path = Path(path)
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            self.add_picture(path)
            return
        page = path.suffix.lower() in (".html", ".htm")
        text = read_code(path, *([web_slides.MOST] if page else [])) if path.suffix.lower() in SUFFIXES else None
        if text is None:
            self.problem.setText(str(msg("“{0}” is too large or is not a text file.", path.name)))
            return
        if not text.strip():
            return
        if page and web_slides.is_html(text):
            self.editor.replace(text)
            return
        folder = path.parent if not str(path).startswith(("\\\\", "//")) else None
        read = Script(text, folder)
        rows = sum(bool(row.strip()) for row in text.split("\n"))
        language = SUFFIXES[path.suffix.lower()]
        if language == "text" or read.slides and len(read.wrong) * 4 < rows:
            self.folder = folder
            self.editor.replace(text)
        else:
            self.editor.put_line(f"{word_for('code')} {language}\n{guarded(text)}\n{word_for('end')}\n")

    def files_of(self, event):
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()] if event.mimeData().hasUrls() else []
        return [path for path in paths if Path(path).suffix.lower() in {*SUFFIXES, *IMAGE_EXTENSIONS}]

    def dragEnterEvent(self, event):
        if self.files_of(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = self.files_of(event)
        for path in paths[:20]:
            self.take_file(path)
        if paths:
            event.acceptProposedAction()

    # ----- the size -----------------------------------------------------------------------------------------
    def choose_size(self):
        menu = size_menu(self, self.size_choice, self.set_size)
        menu.exec(self.size_button.mapToGlobal(self.size_button.rect().bottomLeft()))

    def set_size(self, size):
        self.size_choice = size
        self.show_size()
        self.draw()
        self.saving.start()

    def show_size(self):
        self.size_button.size_ = slide_size({"size": self.size_choice})
        self.size_button.setText(size_name(self.size_choice))
        self.size_button.setAccessibleName(f"{msg('Slide size')}: {self.size_button.text()}")
        self.size_button.updateGeometry()

    # ----- kept between visits --------------------------------------------------------------------------------
    @staticmethod
    def store():
        return Path(core.USER_DATA_DIR) / "slide_code.json"

    def load(self):
        self.loaded = True
        try:
            kept = json.loads(self.store().read_text(encoding="utf-8"))
            text, size, folder = str(kept.get("text", "")), kept.get("size"), kept.get("folder")
        except (OSError, ValueError, AttributeError):
            text, size, folder = "", None, None
        self.size_choice = size if slide_size({"size": size}) != (960, 540) else None
        self.folder = folder if isinstance(folder, str) and not folder.startswith(("\\\\", "//")) else None
        self.editor.setPlainText(text if text.strip() else example())
        self.saving.stop()

    def keep_now(self):
        if self.saving.isActive():
            self.saving.stop()
            self.keep()

    def keep(self):
        if self.editing:
            return
        try:
            core.write_text_atomic(self.store(), json.dumps({"text": self.editor.toPlainText()[:web_slides.MOST], "size": self.size_choice,
                                                             "folder": str(self.folder) if self.folder else None}, ensure_ascii=False))
        except OSError:
            pass

    def create(self):
        if self.is_web():
            self.keep()
            page, self.editing, about = self.web_page(), None, self.editing
            if about:
                self.loaded = False
                self.name_button()
                self.changed.emit({**about, "item": page["items"][0], "seen": self.web is not None and not self.web.picture().isNull()})
            else:
                self.made.emit([page], page["items"][0]["web"]["title"])
            return
        script = self.current_script()
        if script.slides:
            self.keep()
            name = next((slide.title for slide in script.slides if slide.title), "")
            self.made.emit([build_page(slide, self.size_choice) for slide in script.slides], name.strip()[:60])
