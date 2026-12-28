"""The contest part of the server, kept in memory: the same requests, answers and points as the
public.contest_* functions on Supabase. The tests play against it, and `python tests/contest_server.py`
serves the phone page with it on this computer. How much of an answer is right is reckoned here on its own,
so that the tests notice when the app reckons otherwise."""
import json
import random
import re
import threading
import time
import unicodedata


def fold(words):
    plain = unicodedata.normalize("NFKD", words)
    plain = "".join(c for c in plain if not 0x300 <= ord(c) <= 0x36f).replace("\u0131", "i").replace("\u00df", "ss").lower()
    plain = "".join("." if c == "," else c for c in plain if c not in "'\"\u2018\u2019\u201c\u201d")
    return " ".join(plain.split()).strip(" .!?;:") or words.strip()


def share(c, choice):
    """How much of the answer to the question under way is right, 0 to 1."""
    if c["typed"]:
        return int(fold(choice) in [fold(text) for text in c["options"]])
    if not isinstance(c["correct"], list):
        return int(choice == c["correct"])
    good = len(set(choice) & set(c["correct"]))
    return max(0, good - (len(choice) - good)) / len(c["correct"])


class ContestServer:
    LIMIT = 200

    def __init__(self, now=time.time):
        self.now, self.contests, self.lock, self.down = now, {}, threading.RLock(), False
        self.clouds = {}

    def __call__(self, name, body):
        if self.down:
            raise OSError("no connection")
        with self.lock:
            return json.loads(json.dumps(getattr(self, name)(**{k[2:]: v for k, v in body.items()})))

    # -- the show
    def own(self, code, secret):
        found = self.contests.get(code)
        return found if found and found["secret"] == secret else None

    def view(self, c):
        answers = c["answers"].get(c["q"], {})
        counts = [sum(1 for a in answers.values() if i == a["choice"] or isinstance(a["choice"], list) and i in a["choice"])
                  for i in range(0 if c["typed"] else len(c["options"]))]
        told = c["phase"] in ("answer", "board", "end")
        teams = [{"score": s, "gain": g, "players": sum(1 for p in c["players"].values() if p["team"] == n)}
                 for n, (s, g) in enumerate(zip(c["scores"], c["gains"]))]
        chosen = {p["id"]: answers[t]["choice"] for t, p in c["players"].items() if t in answers} if told else {}
        return {"phase": c["phase"], "q": c["q"], "starts_in": round((c["starts"] - self.now()) * 1000) if c["starts"] else None,
                "answered": len(answers), "counts": counts if told else None, "teams": teams,
                "players": [{k: p[k] for k in ("id", "name", "score", "gain", "streak", "team")} | {"choice": chosen.get(p["id"]),
                             "share": share(c, chosen[p["id"]]) if p["id"] in chosen else None} for p in self.ranked(c)]}

    @staticmethod
    def ranked(c):
        return sorted(c["players"].values(), key=lambda p: (-p["score"], p["spent"], p["id"]))

    def contest_create(self, secret):
        for code, c in self.contests.items():
            if c["secret"] == secret:
                return code
        code = f"{random.randrange(100000):05d}"
        self.contests[code] = {"secret": secret, "phase": "lobby", "q": 0, "question": "", "options": [], "correct": None, "typed": False, "shuffled": False,
                               "seconds": 0, "starts": None, "players": {}, "answers": {}, "next": 1, "removed": set(),
                               "scores": [], "gains": [], "locked": False}
        return code

    def contest_state(self, code, secret):
        c = self.own(code, secret)
        return self.view(c) if c else None

    def contest_ask(self, code, secret, q, question, options, correct=None, seconds=0, lead=4000, typed=False, shuffled=False):
        c = self.own(code, secret)
        if not c:
            return None
        rights = [] if typed else correct if isinstance(correct, list) else [correct]
        assert q >= c["q"] and isinstance(options, list) and (1 if typed else 2) <= len(options) <= 6
        assert all(isinstance(text, str) and 1 <= len(text) <= 120 for text in options)
        assert typed or rights and all(type(n) is int and 0 <= n < len(options) for n in rights) and len(set(rights)) == len(rights)
        if q > c["q"]:
            c.update(phase="question", q=q, question=question, options=options, correct=correct, seconds=seconds, typed=typed, shuffled=shuffled,
                     starts=self.now() + lead / 1000)
            for p in c["players"].values():
                p["gain"] = 0
            c["gains"] = [0] * len(c["scores"])
        return self.view(c)

    def contest_close(self, code, secret, q):
        c = self.own(code, secret)
        if not c:
            return None
        if c["phase"] == "question" and c["q"] == q:
            c["phase"] = "answer"
            for token, p in c["players"].items():
                a, limit = c["answers"].get(q, {}).get(token), c["seconds"] * 1000
                part = share(c, a["choice"]) if a else 0
                right = part == 1
                p["gain"] = int(part * (1000 if not limit else 1000 - 500 * min(a["ms"], limit) / limit) + .5) if a else 0
                p["score"] += p["gain"]
                p["hits"] += right
                p["quiet"] = 0 if a else p["quiet"] + 1
                p["streak"] = p["streak"] + 1 if right else 0
                p["spent"] += a["ms"] if a else max(1, c["seconds"]) * 1000
            for n in range(len(c["scores"])):         # what its players got on average; not who is gone
                got = [p["gain"] for p in c["players"].values() if p["team"] == n and p["quiet"] < 2]
                c["gains"][n] = int(sum(got) / len(got) + .5) if got else 0
                c["scores"][n] += c["gains"][n]
        return self.view(c)

    def contest_show(self, code, secret, phase):
        c = self.own(code, secret)
        if not c:
            return None
        if c["phase"] in ("answer", "board", "end"):
            c["phase"] = phase
        return self.view(c)

    def contest_remove(self, code, secret, player):
        c = self.own(code, secret)
        if not c:
            return None
        c["removed"] |= {p["name"].lower() for p in c["players"].values() if p["id"] == player}
        c["players"] = {t: p for t, p in c["players"].items() if p["id"] != player}
        return self.view(c)

    def contest_teams(self, code, secret, count, shuffle=False, lock=False):
        c = self.own(code, secret)
        if not c:
            return None
        assert count in (0, 2, 3, 4, 5, 6)
        if c["phase"] == "lobby":
            c["locked"] = bool(lock and count)
        if c["phase"] == "lobby" and (shuffle or count != len(c["scores"])):
            c["scores"], c["gains"] = [0] * count, [0] * count
            for n, p in enumerate(random.sample(list(c["players"].values()), len(c["players"]))):
                p["team"] = n % count if count else None
        return self.view(c)

    def contest_move(self, code, secret, player, team):
        c = self.own(code, secret)
        if not c:
            return None
        for p in c["players"].values():
            if p["id"] == player and c["phase"] == "lobby" and 0 <= team < len(c["scores"]):
                p["team"] = team
        return self.view(c)

    def contest_end(self, code, secret):
        return bool(self.own(code, secret) and self.contests.pop(code))

    # -- the phones
    def contest_me(self, code, token):
        c = self.contests.get(code)
        if not c:
            return None
        p, count = c["players"].get(token), len(c["players"])
        if not p:
            return {"phase": c["phase"], "joined": False, "full": count >= self.LIMIT}
        a = c["answers"].get(c["q"], {}).get(token)
        seen = {"joined": True, "phase": c["phase"], "q": c["q"], "name": p["name"], "score": p["score"], "hits": p["hits"],
                "place": self.ranked(c).index(p) + 1, "total": count, "picked": a and a["choice"],
                "wait": 2000 if count > 60 else 1000}
        if p["team"] is not None:
            there = [n for n, s in enumerate(c["scores"]) if s or any(o["team"] == n for o in c["players"].values())]
            mine = c["scores"][p["team"]]
            seen.update(team=p["team"], teams=len(c["scores"]), team_place=1 + sum(c["scores"][n] > mine for n in there),
                        team_total=len(there), team_score=mine, team_gain=c["gains"][p["team"]], locked=c["locked"])
        if c["phase"] == "question":
            seen.update(question=c["question"], options=[] if c["typed"] else c["options"], seconds=c["seconds"],
                        kind="typed" if c["typed"] else "many" if isinstance(c["correct"], list) else "one", shuffled=c["shuffled"],
                        starts_in=round((c["starts"] - self.now()) * 1000))
        if c["phase"] in ("answer", "board", "end"):
            seen.update(gain=p["gain"], streak=p["streak"], right=bool(a and share(c, a["choice"]) == 1),
                        share=share(c, a["choice"]) if a else 0, answer=self.answer(c))
        return seen

    @staticmethod
    def answer(c):
        """The right one in words; of the accepted ones the first."""
        rights = c["correct"] if isinstance(c["correct"], list) else [c["correct"] or 0]
        return " / ".join(c["options"][n] for n in rights if n < len(c["options"])) or None

    def contest_join(self, code, token, name):
        c = self.contests.get(code)
        if not c or c["phase"] == "end":
            return "gone"
        mine = c["players"].get(token)
        if mine and c["phase"] != "lobby":        # the name can be corrected until the first question
            return "ok"
        clean = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]", "", name or "")).strip()
        if not 1 <= len(clean) <= 18:
            return "bad"
        if clean.lower() in c["removed"]:
            return "removed"
        if not mine and len(c["players"]) >= self.LIMIT:
            return "full"
        if any(p["name"].lower() == clean.lower() for p in c["players"].values() if p is not mine):
            return "taken"
        if mine:
            mine["name"] = clean
            return "ok"
        c["players"][token] = {"id": c["next"], "name": clean, "score": 0, "gain": 0, "streak": 0, "spent": 0, "hits": 0, "quiet": 0,
                               "team": self.smallest(c)}
        c["next"] += 1
        return "ok"

    @staticmethod
    def smallest(c):
        """The team a newcomer goes to."""
        sizes = [sum(1 for p in c["players"].values() if p["team"] == n) for n in range(len(c["scores"]))]
        return sizes.index(min(sizes)) if sizes else None

    def contest_team(self, code, token, team):
        c = self.contests.get(code)
        if not c:
            return "gone"
        if token not in c["players"]:
            return "out"
        if c["phase"] != "lobby" or c["locked"]:
            return "late"
        if not 0 <= team < len(c["scores"]):
            return "bad"
        c["players"][token]["team"] = team
        return "ok"

    def contest_answer(self, code, token, q, choice):
        c = self.contests.get(code)
        if not c:
            return "gone"
        if token not in c["players"]:
            return "out"
        took = round((self.now() - (c["starts"] or 0)) * 1000)
        if c["phase"] != "question" or c["q"] != q or took < -300 or c["seconds"] and took > c["seconds"] * 1000 + 1200:
            return "late"
        if c["typed"]:
            choice = re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", "", choice)).strip() if isinstance(choice, str) else ""
            if not 1 <= len(choice) <= 60:
                return "bad"
        else:
            some = choice if isinstance(choice, list) and isinstance(c["correct"], list) else [choice]
            if not some or not all(type(n) is int and 0 <= n < len(c["options"]) for n in some):
                return "bad"
            choice = sorted(set(some)) if isinstance(c["correct"], list) else some[0]
        c["answers"].setdefault(q, {}).setdefault(token, {"choice": choice, "ms": max(0, took)})
        return "ok"

    def poll_info(self, code):
        return None

    # -- live word clouds (tests/clouds.sql)
    def own_cloud(self, code, secret):
        found = self.clouds.get(code)
        return found if found and found["secret"] == secret else None

    def cloud_create(self, secret, question="", most=3):
        assert 20 <= len(secret) <= 200 and len(question) <= 200 and 1 <= most <= 5
        for code, c in self.clouds.items():
            if c["secret"] == secret:
                return code
        code = f"{random.randrange(10 ** 7):07d}"
        self.clouds[code] = {"secret": secret, "question": question, "most": most, "open": True, "words": []}
        return code

    def cloud_state(self, code, secret, seen=-1):
        c = self.own_cloud(code, secret)
        if not c:
            return None
        made = {"open": c["open"], "count": len(c["words"])}
        if made["count"] == seen:
            return made
        often = {}
        for _token, word, _fold in c["words"]:
            often[word] = often.get(word, 0) + 1
        return {**made, "people": len({token for token, _w, _f in c["words"]}),
                "words": sorted(([w, n] for w, n in often.items()), key=lambda pair: -pair[1])[:400]}

    def cloud_open(self, code, secret, open):
        c = self.own_cloud(code, secret)
        if not c:
            return None
        c["open"] = bool(open)
        return self.cloud_state(code, secret)

    def cloud_end(self, code, secret):
        return bool(self.own_cloud(code, secret) and self.clouds.pop(code))

    def cloud_info(self, code, token):
        c = self.clouds.get(code)
        return {"question": c["question"], "open": c["open"], "most": c["most"],
                "mine": [word for who, word, _fold in c["words"] if who == token]} if c else None

    def cloud_send(self, code, token, word):
        c = self.clouds.get(code)
        if not c:
            return "gone"
        if not c["open"]:
            return "closed"
        clean = " ".join(re.sub(r"[\x00-\x1f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]", "", word).split()).strip(' .,;:!?"')
        if not 1 <= len(clean) <= 30:
            return "bad"
        plain = clean.translate(str.maketrans("İIı", "iii")).lower()
        mine = [f for who, _w, f in c["words"] if who == token]
        if plain in mine:
            return "again"
        if len(mine) >= c["most"]:
            return "full"
        c["words"].append((token, clean, plain))
        return "ok"


def serve(port=8791, server=None):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from pathlib import Path
    docs = Path(__file__).resolve().parents[1] / "docs"
    server = server or ContestServer()
    kinds = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".png": "image/png",
             ".webp": "image/webp"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body, kind="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = (docs / self.path.split("?")[0].lstrip("/")).resolve()
            path = path / "index.html" if path.is_dir() else path
            if docs not in path.parents or not path.is_file():
                return self.reply(b"", status=404)
            body = path.read_bytes()
            if path.suffix in (".html", ".js"):   # the page talks to this server in place of the real one
                body = re.sub(rb"https://\w+\.supabase\.co/rest/v1/rpc/", b"/rpc/", body)
                body = re.sub(rb'<meta http-equiv="Content-Security-Policy"[^>]*>', b"", body)
            self.reply(body, kinds.get(path.suffix, "application/octet-stream"))

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            try:
                self.reply(json.dumps(server(self.path.rsplit("/", 1)[1], body)).encode())
            except Exception as error:
                self.reply(json.dumps({"message": repr(error)}).encode(), status=400)

        def log_message(self, *_):
            pass
    web = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    return web, server


if __name__ == "__main__":
    serve()
    print("http://127.0.0.1:8791/v/")
    threading.Event().wait()
