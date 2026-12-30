"""Shine Up accounts (optional): sign in, a profile, settings that follow you, presentations
backed up to the cloud and shared with a code.

Everything talks to Shine Up's Supabase project over HTTPS (Auth, the REST API, Storage and the
`share` function). The key below is the project's publishable key: it is public by design and
row level security lets each account reach only its own rows and files.

The session (access and refresh token) is kept in the user data folder, encrypted for this
Windows user with DPAPI. There are no passwords: people come in with Google, Microsoft or a code by email.

All calls here are blocking: the window runs them on a worker thread (see run_async).
"""
import base64
import hashlib
import html
import io
import json
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
import zipfile
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse, parse_qs
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, Qt, Signal
from shiboken6 import isValid

from app import core
from app.core import msg

ACCOUNTS_ENABLED = True          # off, the account button and its settings are gone and nothing is synced
# A code by email, sent through Shine Up's own mailbox (custom SMTP in Supabase). Google and
# Microsoft show when the sign-in server has them on.
EMAIL_SIGN_IN = True
OFFLINE_DAYS = 7                 # how long Pro stays open without the server saying so again

PROJECT_URL = "https://fiykzrspqpibppsijkvk.supabase.co"
PUBLIC_KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA"
CALLBACK_PORT = 53682            # http://127.0.0.1:53682/callback receives Google / Microsoft sign-in
MAX_CLOUD_FILE = 50 * 1024 * 1024
# Settings that follow the account to another computer (screens, windows and recent files stay put).
SYNCED_SETTINGS = ("theme_mode", "language", "startup_page", "reopen_last_project",
                   "animations_enabled", "shortcuts_enabled", "confirm_before_delete", "confirm_close_tab",
                   "default_slide_color", "remote_keys", "whats_new_open", "snap_objects",
                   "new_deck_size", "new_text_font", "new_text_size", "show_hints", "end_page", "contest_sounds",
                   "new_slide_transition", "hint_seconds", "tap_turns", "tap_left_back", "show_board_button",
                   "show_caption_button", "tabs_in_dock", "notify_mentions", "video_quality", "video_seconds",
                   "video_motion", "video_music")


class AccountError(Exception):
    """A message for the person (already plain English, translated by the window). `status` is the
    server's answer, or 0 when there was none."""

    def __init__(self, text, status=0):
        super().__init__(text)
        self.status = status


class PlanError(AccountError):
    """The account's plan does not allow it."""


class NotPro(PlanError):
    def __init__(self):
        super().__init__("Cloud backup comes with Shine Up Pro.")


class CloudFull(PlanError):
    def __init__(self):
        super().__init__("There is no room left in your cloud space. Remove a presentation from the cloud, then try again.")


# ----- keeping the session --------------------------------------------------------------------
def _dpapi(data, protect):
    if sys.platform != "win32":
        return data
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = Blob()
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not call(ctypes.byref(source), None, None, None, None, 0x01, ctypes.byref(result)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        kernel32.LocalFree(result.pbData)


def session_file():
    """Beside the settings, so whatever keeps its own settings keeps its own sign-in too."""
    return core.SETTINGS_FILE.with_name("account.bin")


def load_session():
    try:
        session = json.loads(_dpapi(session_file().read_bytes(), False).decode("utf-8"))
        return session if isinstance(session, dict) and session.get("refresh_token") else None
    except (OSError, ValueError):
        return None


def save_session(session):
    target = session_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    temp.write_bytes(_dpapi(json.dumps(session).encode("utf-8"), True))
    os.replace(temp, target)


def forget_session():
    try:
        session_file().unlink()
    except OSError:
        pass


# ----- HTTP -------------------------------------------------------------------------------------
def _message(error_body, status):
    try:
        data = json.loads(error_body)
    except ValueError:
        data = {}
    text = str(data.get("msg") or data.get("error_description") or data.get("message") or data.get("error") or "")
    code = str(data.get("error_code") or data.get("code") or "")
    known = {
        "over_email_send_rate_limit": "Too many emails were sent. Try again in a little while.",
        "over_request_rate_limit": "Too many tries. Wait a minute and try again.",
        "otp_expired": "The code is wrong or has expired. Ask for a new one.",
        "validation_failed": "Check the email address.",
        "email_address_invalid": "Check the email address.",
        "email_address_not_authorized": "This way of signing in is not switched on yet.",
        "signup_disabled": "New accounts cannot be made right now.",
        "provider_disabled": "This way of signing in is not switched on yet.",
    }
    lowered = text.lower()
    if "only request this after" in lowered:
        return "A code was just sent. Wait a minute before asking for another."
    if code in known:
        return known[code]
    if "expired" in lowered or "invalid" in lowered and "token" in lowered:
        return known["otp_expired"]
    if "rate limit" in lowered:
        return known["over_email_send_rate_limit"]
    if "payload too large" in lowered or status == 413:
        return "This presentation is too large for the cloud (50 MB at most)."
    return text or f"The server answered {status}."


def _call(method, path, body=None, token=None, headers=None, raw=None, timeout=30):
    url = path if path.startswith("http") else PROJECT_URL + path
    sent = {"apikey": PUBLIC_KEY, "User-Agent": "ShineUp-Account"}
    if token:
        sent["Authorization"] = f"Bearer {token}"
    data = raw
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        sent["Content-Type"] = "application/json"
    sent.update(headers or {})
    request = Request(url, data=data, method=method, headers=sent)
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = response.read()
            kind = response.headers.get("Content-Type", "")
    except HTTPError as error:
        raise AccountError(_message(error.read().decode("utf-8", "replace"), error.code), error.code) from None
    except (URLError, socket.timeout, ConnectionError):
        raise AccountError("No connection to the internet.") from None
    if "json" in kind and payload:
        return json.loads(payload.decode("utf-8"))
    return payload


def sign_in_options():
    """{provider: switched on} as the sign-in server reports it."""
    settings = _call("GET", "/auth/v1/settings", timeout=10)
    return dict((settings or {}).get("external", {}))


def provider_enabled(provider):
    """Whether the sign-in server has Google / Microsoft switched on (asked before opening the browser)."""
    settings = _call("GET", "/auth/v1/settings", timeout=10)
    return bool((settings or {}).get("external", {}).get(provider))


# ----- back from the browser ---------------------------------------------------------------------
class _CallbackServer(ThreadingHTTPServer):
    """Waits on this computer only for the browser to come back from Google or Microsoft with a
    one-time code. The code is worth nothing without the verifier this sign-in keeps to itself."""
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False      # on Windows "reuse" would let another program share the port

    def __init__(self):
        self.code = ""
        self.arrived = threading.Event()
        try:
            super().__init__(("127.0.0.1", CALLBACK_PORT), _Callback)
        except OSError:
            raise AccountError("Another sign-in is still open. Finish or close it, then try again.") from None
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": .1}, daemon=True).start()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        pass      # the browser hung up: nothing to do about it

    def close(self):
        self.shutdown()
        self.server_close()


class _Callback(BaseHTTPRequestHandler):
    timeout = 10      # browsers open spare connections and send nothing on them

    def do_GET(self):
        address = urlparse(self.path)
        if address.path != "/callback":
            self.send_error(404)
            return
        code = (parse_qs(address.query).get("code") or [""])[0]
        if code:
            title, text = msg("You are signed in"), msg("You can close this tab and go back to Shine Up.")
        else:
            title, text = msg("Signing in did not finish"), msg("Go back to Shine Up and try again.")
        page = CALLBACK_PAGE.replace("{title}", html.escape(str(title))).replace(
            "{text}", html.escape(str(text))).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(page)
        self.wfile.flush()
        if not self.server.arrived.is_set():
            self.server.code = code
            self.server.arrived.set()

    def log_message(self, *args):
        pass


CALLBACK_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Shine Up</title>
<meta name="color-scheme" content="light dark"><style>
body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;font-family:"Segoe UI",sans-serif;
background:#f7f8f9;color:#1f2328}
main{background:#fff;border:1px solid #d9dce0;border-radius:3px;padding:32px 40px;text-align:center;max-width:420px}
b{color:#ea3d14;font-size:14px}h1{font-size:20px;font-weight:600;margin:12px 0 8px}p{margin:0;color:#656b74}
@media (prefers-color-scheme:dark){body{background:#191a1d;color:#e6e8eb}main{background:#1f2024;border-color:#303236}
b{color:#ef7c60}p{color:#9298a1}}</style></head>
<body><main><b>Shine Up</b><h1>{title}</h1><p>{text}</p></main>
<script>history.replaceState(null,"","/")</script></body></html>"""


# ----- the account ------------------------------------------------------------------------------
class Account:
    """The signed-in person, or nobody. Thread-safe enough for one worker at a time."""

    def __init__(self):
        self.session = load_session() if ACCOUNTS_ENABLED else None
        self.lock = threading.Lock()

    # who
    @property
    def signed_in(self):
        return bool(self.session)

    @property
    def user(self):
        return (self.session or {}).get("user") or {}

    @property
    def user_id(self):
        return self.user.get("id", "")

    @property
    def email(self):
        return self.user.get("email", "")

    def _keep(self, session):
        if not session or not session.get("access_token"):
            raise AccountError("Signing in did not finish. Try again.")
        session["expires_at"] = int(session.get("expires_at") or time.time() + int(session.get("expires_in", 3600)))
        told = self.session.get("plan") if self.session and self.user_id == (session.get("user") or {}).get("id") else None
        self.session = {key: session[key] for key in ("access_token", "refresh_token", "expires_at", "user") if key in session}
        if told:
            self.session["plan"] = told
        save_session(self.session)
        return self.session

    def token(self):
        """A fresh access token, refreshing it when it is about to run out."""
        with self.lock:
            if not self.session:
                raise AccountError("Sign in first.")
            if self.session.get("expires_at", 0) - time.time() < 120:
                try:
                    fresh = _call("POST", "/auth/v1/token?grant_type=refresh_token",
                                  {"refresh_token": self.session["refresh_token"]})
                except AccountError as error:
                    if error.status in (400, 401, 403):     # refused; a busy server or no internet is not a sign-out
                        self.session = None
                        forget_session()
                        raise AccountError("You were signed out. Sign in again.") from None
                    raise
                self._keep(fresh)
            return self.session["access_token"]

    # signing in
    def send_code(self, email):
        _call("POST", "/auth/v1/otp", {"email": email.strip(), "create_user": True})

    def verify_code(self, email, code):
        self._keep(_call("POST", "/auth/v1/verify", {"type": "email", "email": email.strip(),
                                                     "token": "".join(code.split())}))

    def sign_in_with(self, provider, cancelled=None, timeout=300):
        """Google ("google") or Microsoft ("azure") in the browser, back to a one-time local page.
        Set `cancelled` (a threading.Event) to give up; every try has its own."""
        cancelled = cancelled or threading.Event()
        if not provider_enabled(provider):
            raise AccountError("This way of signing in is not switched on yet.")
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        back = _CallbackServer()
        try:
            query = {"provider": provider, "redirect_to": f"http://127.0.0.1:{CALLBACK_PORT}/callback",
                     "code_challenge": challenge, "code_challenge_method": "s256",
                     "prompt": "select_account"}      # a shared school computer: always ask whose account
            if provider == "azure":
                query["scopes"] = "email openid profile"
            webbrowser.open(f"{PROJECT_URL}/auth/v1/authorize?{urlencode(query)}")
            deadline = time.time() + timeout
            while not back.arrived.wait(.2):
                if cancelled.is_set():
                    raise AccountError("Signing in was cancelled.")
                if time.time() > deadline:
                    raise AccountError("Signing in took too long. Try again.")
        finally:
            back.close()
        if not back.code:
            raise AccountError("Signing in did not finish. Try again.")
        session = _call("POST", "/auth/v1/token?grant_type=pkce", {"auth_code": back.code, "code_verifier": verifier})
        if cancelled.is_set():
            raise AccountError("Signing in was cancelled.")
        self._keep(session)

    def sign_out(self, wait=0):
        """Signed out here at once; the server is told in the background, for `wait` seconds before going on."""
        session, self.session = self.session, None
        forget_session()

        def tell():
            try:
                _call("POST", "/auth/v1/logout?scope=local", token=session["access_token"], timeout=8)
            except AccountError:
                pass
        if session:
            told = threading.Thread(target=tell, daemon=True)
            told.start()
            told.join(wait)

    def sign_out_everywhere(self):
        """On every computer. The others notice when they next need the server, within the hour."""
        _call("POST", "/auth/v1/logout?scope=global", token=self.token())
        self.session = None
        forget_session()

    # everything the server holds about this person
    def my_data(self):
        """For "Download my data": what the account stores, without the presentations' own files."""
        token, mine = self.token(), quote(self.user_id)
        user = _call("GET", "/auth/v1/user", token=token)

        def rows(table, owner):
            return _call("GET", f"/rest/v1/{table}?{owner}=eq.{mine}&select=*", token=token)
        return {"account": {key: user.get(key) for key in ("id", "email", "phone", "created_at", "confirmed_at", "last_sign_in_at",
                                                           "app_metadata", "user_metadata", "identities")},
                "profile": rows("profiles", "id"), "settings": rows("user_settings", "user_id"), "plan": self.plan(),
                "presentations_in_the_cloud": self.cloud_projects(), "share_codes": rows("shared_projects", "owner")}

    # profile
    def profile(self):
        rows = _call("GET", f"/rest/v1/profiles?id=eq.{self.user_id}&select=display_name,avatar", token=self.token())
        return rows[0] if rows else {"display_name": self.email.split("@")[0], "avatar": None}

    def save_profile(self, name=None, avatar=None):
        change = {"id": self.user_id, "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        if name is not None:
            change["display_name"] = name.strip()[:60]
        if avatar is not None:
            change["avatar"] = avatar or None
        _call("POST", "/rest/v1/profiles?on_conflict=id", change, token=self.token(),
              headers={"Prefer": "resolution=merge-duplicates,return=minimal"})

    # plan
    def plan(self):
        """{"plan": "free" or "pro", "until": date or None, "used": bytes, "limit": bytes}, or None when the
        server has no plans. What it said is kept with the session, for days without internet."""
        asked = self.user_id
        try:
            answer = _call("POST", "/rest/v1/rpc/my_plan", {}, token=self.token())
        except AccountError as error:
            if error.status == 404:
                return None
            raise
        plan = answer if isinstance(answer, dict) and "plan" in answer else None
        with self.lock:
            if plan and self.session and self.user_id == asked:      # not signed out or changed meanwhile
                self.session["plan"] = {"said": plan, "at": int(time.time())}
                save_session(self.session)
        return plan

    def kept_plan(self):
        """What the server last said, while it still counts: for OFFLINE_DAYS and not past Pro's own end."""
        try:
            kept = (self.session or {})["plan"]
            plan, age = kept["said"], time.time() - kept["at"]
            if not -86400 < age < OFFLINE_DAYS * 86400:              # too old, or the clock was turned back
                return None
            until = plan.get("until")
            if until and datetime.fromisoformat(until).timestamp() < time.time():
                return None
            return plan
        except (KeyError, TypeError, ValueError, AttributeError):
            return None

    # settings
    def pull_settings(self):
        rows = _call("GET", f"/rest/v1/user_settings?user_id=eq.{self.user_id}&select=data,updated_at", token=self.token())
        return rows[0]["data"] if rows else None

    def push_settings(self, settings):
        data = {key: settings[key] for key in SYNCED_SETTINGS if key in settings}
        _call("POST", "/rest/v1/user_settings?on_conflict=user_id",
              {"user_id": self.user_id, "data": data,
               "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
              token=self.token(), headers={"Prefer": "resolution=merge-duplicates,return=minimal"})

    # presentations in the cloud
    @staticmethod
    def slug(folder):
        return hashlib.sha1(Path(folder).name.encode("utf-8")).hexdigest()[:20]

    def cloud_projects(self):
        return _call("GET", f"/rest/v1/cloud_projects?user_id=eq.{self.user_id}"
                            "&select=slug,name,size,slides,edited_at,updated_at&order=edited_at.desc", token=self.token())

    def back_up(self, folder):
        """Upload one presentation folder as a zip (replacing the older copy)."""
        folder = Path(folder)
        plan = self.plan()
        if plan and not plan["limit"]:
            raise NotPro()
        manifest = {}
        try:
            manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        data = pack_folder(folder)
        if len(data) > MAX_CLOUD_FILE:
            raise AccountError("This presentation is too large for the cloud (50 MB at most).")
        slug = self.slug(folder)
        if plan:
            older = sum(row.get("size") or 0 for row in self.cloud_projects() if row.get("slug") == slug)
            if plan["used"] - older + len(data) > plan["limit"]:
                raise CloudFull()
        try:
            _call("POST", f"/storage/v1/object/projects/{self.user_id}/{slug}.zip", raw=data, token=self.token(),
                  headers={"Content-Type": "application/zip", "x-upsert": "true"}, timeout=300)
        except AccountError as error:
            if "row-level security" in str(error):      # filled up from another computer meanwhile
                raise CloudFull() from None
            raise
        edited = manifest.get("edited_at") or (folder / "project.json").stat().st_mtime
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(float(edited))) if isinstance(edited, (int, float)) else str(edited)
        _call("POST", "/rest/v1/cloud_projects?on_conflict=user_id,slug",
              {"user_id": self.user_id, "slug": slug, "name": folder.name[:200], "size": len(data),
               "slides": len(manifest.get("slides") or manifest.get("pages") or []), "edited_at": stamp,
               "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
              token=self.token(), headers={"Prefer": "resolution=merge-duplicates,return=minimal"})
        return slug

    def download(self, slug, projects_dir, name):
        data = _call("GET", f"/storage/v1/object/authenticated/projects/{self.user_id}/{slug}.zip",
                     token=self.token(), timeout=300)
        return unpack_into(data, projects_dir, name)

    def remove_from_cloud(self, slug):
        _call("DELETE", f"/storage/v1/object/projects/{self.user_id}/{slug}.zip", token=self.token())
        _call("DELETE", f"/rest/v1/shared_projects?owner=eq.{self.user_id}&slug=eq.{quote(slug)}", token=self.token())
        _call("DELETE", f"/rest/v1/cloud_projects?user_id=eq.{self.user_id}&slug=eq.{quote(slug)}", token=self.token())

    # sharing
    def share(self, slug):
        return _call("POST", "/functions/v1/share", {"slug": slug}, token=self.token())["code"]

    @staticmethod
    def open_shared(code, projects_dir):
        info = _call("GET", "/functions/v1/share?" + urlencode({"code": code.strip(), "info": 1}))
        data = _call("GET", info["url"], timeout=300)
        return unpack_into(data, projects_dir, info.get("name") or "Shared presentation")

    def delete_account(self):
        token = self.token()
        # Every file first, listed or not: if one cannot be removed the account stays, to try again.
        while True:
            files = _call("POST", "/storage/v1/object/list/projects",
                          {"prefix": self.user_id, "limit": 100, "offset": 0}, token=token) or []
            names = [f"{self.user_id}/{entry['name']}" for entry in files if entry.get("name")]
            if not names:
                break
            if not _call("DELETE", "/storage/v1/object/projects", {"prefixes": names}, token=token, timeout=120):
                raise AccountError("The presentations in the cloud could not be removed. Try again.")
        _call("POST", "/rest/v1/rpc/delete_my_account", {}, token=token)
        self.session = None
        forget_session()


# ----- packing presentations --------------------------------------------------------------------
def pack_folder(folder):
    from app import vault
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        if vault.is_protected(folder):             # only what is encrypted leaves this computer, also while it is open
            for name, data in vault.locked_files(folder):
                archive.writestr(name, data)
        for path in () if vault.is_protected(folder) else sorted(Path(folder).rglob("*")):
            if path.is_file() and not path.name.endswith((".tmp", ".lock")) and path.relative_to(folder).parts[0] != "versions":
                archive.write(path, path.relative_to(folder).as_posix())
    return buffer.getvalue()


def unpack_into(data, projects_dir, name):
    """Unpack a presentation zip as a new folder in projects_dir (never over an existing one)."""
    projects_dir = Path(projects_dir)
    clean = "".join(ch for ch in str(name) if ch not in '<>:"/\\|?*' and ord(ch) >= 32).strip(" .") or "Presentation"
    target, number = projects_dir / clean, 2
    while target.exists():
        target, number = projects_dir / f"{clean} ({number})", number + 1
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if "project.json" not in archive.namelist():
            raise AccountError("This is not a Shine Up presentation.")
        total = sum(info.file_size for info in archive.infolist())
        if total > 2 * 1024 ** 3:
            raise AccountError("This is not a Shine Up presentation.")
        target.mkdir(parents=True)
        root = target.resolve()
        for info in archive.infolist():
            destination = (target / info.filename).resolve()
            if root not in destination.parents and destination != root:
                continue     # no paths outside the folder
            if info.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(destination, "wb") as out:
                out.write(source.read())
    return target


# ----- running calls off the window's thread ---------------------------------------------------------
class _Job(QObject):
    """One call on a plain thread. Closing the window it was for, or Shine Up itself, never waits for
    it or trips over it: an answer nobody is there to hear is dropped."""
    _answered = Signal(bool, object)

    def __init__(self, parent, work, done, failed):
        super().__init__()
        self.window, self.work, self.callbacks = parent, work, (failed, done)
        self._answered.connect(self._hand_over, Qt.ConnectionType.QueuedConnection)

    def run(self):
        try:
            answer = (True, self.work())
        except AccountError as error:
            answer = (False, str(error))
        except Exception as error:      # keep the window alive whatever happens
            answer = (False, f"Something went wrong: {error}")
        try:
            self._answered.emit(*answer)
        except RuntimeError:            # Shine Up is closing
            pass

    def _hand_over(self, good, result):
        _JOBS.discard(self)
        callback = self.callbacks[good]
        if callback and isValid(self.window):
            callback(result)


_JOBS = set()


def run_async(parent, work, done=None, failed=None):
    """Run `work()` on a thread, then done(result) or failed(text) on the window's, if it is still there."""
    job = _Job(parent, work, done, failed)
    _JOBS.add(job)
    threading.Thread(target=job.run, daemon=True).start()
    return job


_ACCOUNT = []


def account():
    if not _ACCOUNT:
        _ACCOUNT.append(Account())
    return _ACCOUNT[0]


class AccountSignals(QObject):
    changed = Signal()


signals = AccountSignals()
