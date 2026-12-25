"""What stays of a contest: who answered what. Kept as small files on this computer only, one per contest,
and written out as an Excel file when asked. The server forgets everything when the show ends.

    {"name": the presentation, "when": "2026-12-24T21:14:05",
     "questions": [{"question", "options": [...], "correct": index, "counts": [...]}],
     "players": [{"name", "score", "answers": [chosen index or None, one per question],     best first
                  "shares": [how much of it was right, 0 to 1]}],
     with several right answers "correct" and the answer are lists; "typed": the answer is words, "options" what counts
     "teams": [{"team": index in TEAMS, "score"}]}   best first, and "team" in each player; only when in teams
"""
import json
import uuid
from datetime import datetime
from pathlib import Path

from app.contest import TEAMS, fold, rights_of, right_words, share_of
from app.core import msg, write_text_atomic
from app.poll_items import LETTERS


def results_folder():
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)) / "ShineUp" / "contests"


def keep(results, name):
    """Writes a contest's results down; returns them with their file."""
    now = datetime.now()
    results = {"name": str(name or ""), "when": now.isoformat(timespec="seconds"), **results}
    folder = results_folder()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}.json"
    write_text_atomic(path, json.dumps(results, ensure_ascii=False))
    return {**results, "path": path}


def kept():
    """Every contest kept here, the newest first. A file that cannot be read is passed over."""
    found = []
    for path in sorted(results_folder().glob("*.json"), reverse=True):
        try:
            results = json.loads(path.read_text(encoding="utf-8"))
            count = len(results["questions"])
            datetime.fromisoformat(results["when"])
            for one in results["questions"]:
                if not isinstance(one["question"], str) or not one["options"] or not all(isinstance(o, str) for o in one["options"]):
                    raise ValueError
                if not one.get("typed") and (len(one["counts"]) != len(one["options"]) or not rights_of(one)
                                             or not all(0 <= n < len(one["options"]) for n in rights_of(one))):
                    raise ValueError
            teams = results.get("teams") or []
            if any(not 0 <= one["team"] < len(TEAMS) or not isinstance(one["score"], int) for one in teams):
                raise ValueError
            if any(p.get("team") is not None and not 0 <= p["team"] < len(TEAMS) for p in results["players"]):
                raise ValueError
            for p in results["players"]:
                if len(p.get("shares") or p["answers"]) != count:
                    raise ValueError
                for given, one in zip(p["answers"], results["questions"]):
                    some = given if isinstance(given, list) else [] if given is None else [given]
                    if not all(isinstance(g, str) if one.get("typed") else isinstance(g, int) and 0 <= g < len(one["options"]) for g in some):
                        raise ValueError
            if not count or any(len(p["answers"]) != count or not isinstance(p["name"], str) or not isinstance(p["score"], int)
                                for p in results["players"]):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            continue
        found.append({**results, "path": path})
    return found


def title_of(results):
    return f"{datetime.fromisoformat(results['when']):%d.%m.%Y %H:%M}   {results['name']}".rstrip()


def shares(results, player):
    """How much of each answer was right, 0 to 1; None where there was none."""
    said = player.get("shares") or [share_of(one, given) for given, one in zip(player["answers"], results["questions"])]
    return [None if given is None else share for given, share in zip(player["answers"], said)]


def hits(results, player):
    return sum(1 for share in shares(results, player) if share is not None and share >= 1)


def right_share(results, n):
    """(right answers, all answers) of the n-th question."""
    given = [share for share in (shares(results, player)[n] for player in results["players"]) if share is not None]
    return sum(share >= 1 for share in given), len(given)


def common_mistake(results, n):
    """(words, how many): the wrong answer most of them gave, or None."""
    one, wrong = results["questions"][n], {}
    if not one.get("typed"):
        wrong = {i: [one["options"][i], count] for i, count in enumerate(one["counts"]) if i not in rights_of(one) and count}
    else:
        for player in results["players"]:
            given, share = player["answers"][n], shares(results, player)[n]
            if share == 0:
                wrong.setdefault(fold(given), [given, 0])[1] += 1
    return tuple(max(wrong.values(), key=lambda pair: pair[1])) if wrong else None


def said(one, given):
    """An answer as it is written down: its letters, or the words that were typed."""
    if one.get("typed"):
        return str(given)
    return ", ".join(LETTERS[n] for n in (given if isinstance(given, list) else [given]))


def team_players(results, team):
    return [player for player in results["players"] if player.get("team") == team]


def team_share(results, team):
    """(right answers, all questions) of a team's players together."""
    members = team_players(results, team)
    return sum(hits(results, one) for one in members), len(members) * len(results["questions"])


def team_place(results, one):
    """The same points are the same place."""
    return 1 + sum(other["score"] > one["score"] for other in results["teams"])


def write_excel(results, path):
    """Two sheets: the players with their answers, and the questions; a third for teams."""
    from xlsxwriter import Workbook
    book = Workbook(str(path))
    head = book.add_format({"bold": True, "bottom": 1, "text_wrap": True, "valign": "top"})
    middle = book.add_format({"align": "center"})
    right = book.add_format({"align": "center", "bg_color": "#CDEBD9", "font_color": "#0B5A35"})
    wrong = book.add_format({"align": "center", "bg_color": "#F8D9D7", "font_color": "#9B2620"})
    partly = book.add_format({"align": "center", "bg_color": "#FBE9C6", "font_color": "#7A5200"})
    percent = book.add_format({"num_format": "0%"})
    questions, players, teams = results["questions"], results["players"], results.get("teams") or []
    first = 5 if teams else 4                      # the column of the first question

    # Text is written as text: a nickname that begins with "=" is not a formula.
    sheet = book.add_worksheet(str(msg("Players"))[:31])
    for column, words in enumerate(("", msg("Name"), msg("Correct"), msg("Points"))):
        sheet.write_string(0, column, str(words), head)
    if teams:
        sheet.write_string(0, 4, str(msg("Team")), head)
    for n, one in enumerate(questions):
        sheet.write_string(0, first + n, f"{n + 1}. {one['question']}", head)
    for row, player in enumerate(players, 1):
        sheet.write_number(row, 0, row)
        sheet.write_string(row, 1, player["name"])
        sheet.write_number(row, 2, hits(results, player))
        sheet.write_number(row, 3, player["score"])
        if teams and player.get("team") is not None:
            sheet.write_string(row, 4, str(msg(TEAMS[player["team"]][0])))
        for n, (given, one, share) in enumerate(zip(player["answers"], questions, shares(results, player))):
            if given is not None:
                sheet.write_string(row, first + n, said(one, given), right if share >= 1 else partly if share else wrong)
    sheet.set_column(0, 0, 5)
    sheet.set_column(1, 1, 22)
    sheet.set_column(2, 3, 12)
    if teams:
        sheet.set_column(4, 4, 12)
    sheet.set_column(first, first - 1 + len(questions), 18, middle)
    sheet.freeze_panes(1, 2)

    sheet = book.add_worksheet(str(msg("Questions"))[:31])
    most = max((len(one["options"]) for one in questions if not one.get("typed")), default=0)
    titles = ["", msg("Question"), msg("Right answer"), msg("Correct"), "%", *LETTERS[:most], msg("No answer")]
    for column, words in enumerate(titles):
        sheet.write_string(0, column, str(words), head)
    for row, one in enumerate(questions, 1):
        good, total = right_share(results, row - 1)
        sheet.write_number(row, 0, row)
        sheet.write_string(row, 1, one["question"])
        sheet.write_string(row, 2, right_words(one) if one.get("typed") else f"{said(one, one['correct'])}  {right_words(one)}")
        sheet.write_number(row, 3, good)
        sheet.write_number(row, 4, good / total if total else 0, percent)
        for n, count in enumerate([] if one.get("typed") else one["counts"]):
            sheet.write_number(row, 5 + n, count, right if n in rights_of(one) else middle)
        sheet.write_number(row, 5 + most, max(0, len(players) - total))
    sheet.set_column(0, 0, 5)
    sheet.set_column(1, 1, 48)
    sheet.set_column(2, 2, 28)
    sheet.set_column(3, 5 + most, 12)
    sheet.freeze_panes(1, 0)

    if teams:
        sheet = book.add_worksheet(str(msg("Teams"))[:31])
        for column, words in enumerate(("", msg("Team"), msg("Players"), "%", msg("Points"))):
            sheet.write_string(0, column, str(words), head)
        for row, one in enumerate(teams, 1):
            good, total = team_share(results, one["team"])
            sheet.write_number(row, 0, team_place(results, one))
            sheet.write_string(row, 1, str(msg(TEAMS[one["team"]][0])))
            sheet.write_number(row, 2, len(team_players(results, one["team"])))
            sheet.write_number(row, 3, good / total if total else 0, percent)
            sheet.write_number(row, 4, one["score"])
        sheet.set_column(0, 0, 5)
        sheet.set_column(1, 1, 22)
        sheet.set_column(2, 4, 12)
        sheet.freeze_panes(1, 0)
    book.close()
