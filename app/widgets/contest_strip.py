"""A running contest's teams and names: the menus of the show, and their strip under the slide in Live Control."""
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel

from app.core import msg
from app.design import face, tokens
from app.widgets.countdown_panel import StripKey


def fill_teams(menu, contest):
    from app.contest import TEAM_COUNTS

    def mark(action, on):
        action.setCheckable(True)
        action.setChecked(on)

    for number in TEAM_COUNTS:
        mark(menu.addAction(str(number or msg("Off")), lambda n=number: contest.set_teams(n)), number == contest.team_count)
    if contest.team_count:
        menu.addSeparator()
        menu.addAction(str(msg("Shuffle teams")), contest.shuffle_teams)
        mark(menu.addAction(str(msg("Lock teams")), contest.lock_teams), contest.team_lock)


def fill_names(menu, contest):
    for player in sorted(contest.players, key=lambda one: one["name"].casefold()):
        menu.addAction(player["name"].replace("&", "&&"), lambda one=player["id"]: contest.remove(one))


class ContestStrip(QFrame):
    def __init__(self):
        super().__init__()
        self.contest = None
        self.setObjectName("contestStrip")
        self.setFixedHeight(48)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 7, 0)
        row.setSpacing(6)
        self.name = QLabel()
        self.name.setFont(face(13, True))
        self.teams, self.names = StripKey(msg("Teams")), StripKey(msg("Take out of the contest"))
        row.addWidget(self.name)
        row.addStretch(1)
        for key, fill in ((self.teams, fill_teams), (self.names, fill_names)):
            key.clicked.connect(lambda _=False, key=key, fill=fill: self.open(key, fill))
            row.addWidget(key)
        self.hide()

    def open(self, key, fill):
        from app.widgets.slide_menu import styled_menu
        menu = styled_menu(self)
        fill(menu, self.contest)
        spot = key.mapToGlobal(QPoint(0, 0))
        self.run_menu(menu, QPoint(spot.x(), spot.y() - menu.sizeHint().height() - 4))
        menu.deleteLater()

    @staticmethod
    def run_menu(menu, spot):
        menu.exec(spot)

    def refresh(self, contest):
        self.contest = contest
        lobby = contest is not None and contest.scene == "lobby"
        players = len(contest.players) if contest is not None else 0
        shown = lobby or players > 0
        if self.isHidden() == shown:
            self.setVisible(shown)
        if not shown:
            return
        c = tokens(self)
        self.name.setText(f"{msg('Contest')}  ·  {players}")
        self.teams.setVisible(lobby)
        self.names.setVisible(players > 0)
        look = f"QFrame#contestStrip {{background:transparent;border:0;}}QLabel {{color:{c['ink']};background:transparent;}}"
        if self.styleSheet() != look:
            self.setStyleSheet(look)
