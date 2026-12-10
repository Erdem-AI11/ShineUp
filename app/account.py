"""Shine Up accounts (optional): sign in, a profile, settings that follow you, presentations
backed up to the cloud and shared with a code.

Everything talks to Shine Up's Supabase project over HTTPS (Auth, the REST API, Storage and the
`share` function). The key below is the project's publishable key: it is public by design and
row level security lets each account reach only its own rows and files.

The session (access and refresh token) is kept in the user data folder, encrypted for this
Windows user with DPAPI. Passwords are never stored: they go once to the sign-in server.

All calls here are blocking: the window runs them on a worker thread (see run_async).
"""
import base64
import hashlib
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
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse, parse_qs
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QThread, Signal

from app.core import USER_DATA_DIR

# Off until the sign-in emails go out through Shine Up's own mail server (custom SMTP in Supabase):
# the account button stays hidden and nothing is synced.
ACCOUNTS_ENABLED = False

PROJECT_URL = "https://fiykzrspqpibppsijkvk.supabase.co"
PUBLIC_KEY = "sb_publishable_wIQdfLv8dTfVJxAgIZrRGw_QO9HQ2hA"
SESSION_FILE = USER_DATA_DIR / "account.bin"
CALLBACK_PORT = 53682            # http://127.0.0.1:53682/callback receives Google / Microsoft sign-in
MAX_CLOUD_FILE = 50 * 1024 * 1024
# Settings that follow the account to another computer (screens, windows and recent files stay put).
SYNCED_SETTINGS = ("theme_mode", "language", "ui_scale", "startup_page", "reopen_last_project",
                   "animations_enabled", "shortcuts_enabled", "confirm_before_delete", "confirm_close_tab",
                   "default_slide_color", "remote_keys")


class AccountError(Exception):
    """A message for the person (already plain English, translated by the window)."""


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


def load_session():
    try:
        session = json.loads(_dpapi(SESSION_FILE.read_bytes(), False).decode("utf-8"))
        return session if isinstance(session, dict) and session.get("refresh_token") else None
    except (OSError, ValueError):
        return None


def save_session(session):
    SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = SESSION_FILE.with_suffix(".tmp")
    temp.write_bytes(_dpapi(json.dumps(session).encode("utf-8"), True))
    os.replace(temp, SESSION_FILE)


def forget_session():
    try:
        SESSION_FILE.unlink()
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
        "invalid_credentials": "Wrong email or password.",
        "email_not_confirmed": "Confirm your email first: open the link we sent you.",
        "user_already_exists": "An account with this email already exists. Sign in instead.",
        "weak_password": "Choose a stronger password (at least 8 characters).",
        "over_email_send_rate_limit": "Too many emails were sent. Try again in a little while.",
        "over_request_rate_limit": "Too many tries. Wait a minute and try again.",
        "otp_expired": "The code is wrong or has expired. Ask for a new one.",
        "validation_failed": "Check the email address.",
        "email_address_invalid": "Check the email address.",
        "signup_disabled": "New accounts cannot be made right now.",
        "provider_disabled": "This way of signing in is not switched on yet.",
    }
    if code in known:
        return known[code]
    lowered = text.lower()
    if "invalid login" in lowered:
        return known["invalid_credentials"]
    if "already registered" in lowered:
        return known["user_already_exists"]
    if "password should be" in lowered:
        return known["weak_password"]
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
        raise AccountError(_message(error.read().decode("utf-8", "replace"), error.code)) from None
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


# ----- the account ------------------------------------------------------------------------------
class Account:
    """The signed-in person, or nobody. Thread-safe enough for one worker at a time."""

    def __init__(self):
        self.session = load_session()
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
        self.session = {key: session[key] for key in ("access_token", "refresh_token", "expires_at", "user") if key in session}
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
                    if "connection" not in str(error).lower():
                        self.session = None
                        forget_session()
                        raise AccountError("You were signed out. Sign in again.") from None
                    raise
                self._keep(fresh)
            return self.session["access_token"]

    # signing in
    def sign_up(self, email, password, name):
        result = _call("POST", "/auth/v1/signup", {"email": email.strip(), "password": password,
                                                   "data": {"display_name": name.strip()[:60]}})
        if isinstance(result, dict) and result.get("access_token"):
            self._keep(result)
            return True
        return False      # the account waits for its email to be confirmed

    def sign_in(self, email, password):
        self._keep(_call("POST", "/auth/v1/token?grant_type=password", {"email": email.strip(), "password": password}))

    def send_code(self, email):
        _call("POST", "/auth/v1/otp", {"email": email.strip(), "create_user": True})

    def verify_code(self, email, code):
        self._keep(_call("POST", "/auth/v1/verify", {"type": "email", "email": email.strip(),
                                                     "token": "".join(code.split())}))

    def reset_password(self, email):
        _call("POST", "/auth/v1/recover", {"email": email.strip()})

    def change_password(self, password):
        _call("PUT", "/auth/v1/user", {"password": password}, token=self.token())

    def sign_in_with(self, provider, timeout=240, opened=None):
        """Google ("google") or Microsoft ("azure") in the browser, back to a one-time local page."""
        if not provider_enabled(provider):
            raise AccountError("This way of signing in is not switched on yet.")
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        received = {}

        class Back(BaseHTTPRequestHandler):
            def do_GET(self):
                query = parse_qs(urlparse(self.path).query)
                received.update({key: values[0] for key, values in query.items()})
                page = ("<html><head><meta charset='utf-8'><title>Shine Up</title></head>"
                        "<body style='font-family:Segoe UI,sans-serif;background:#16161b;color:#eee;"
                        "display:flex;align-items:center;justify-content:center;height:100vh;margin:0'>"
                        "<div style='text-align:center'><h2>Shine Up</h2><p>"
                        + ("You are signed in. You can close this tab and go back to Shine Up."
                           if "code" in received else "Signing in did not finish. Go back to Shine Up and try again.")
                        + "</p></div></body></html>").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)

            def log_message(self, *args):
                pass

        try:
            server = HTTPServer(("127.0.0.1", CALLBACK_PORT), Back)
        except OSError:
            raise AccountError("Another sign-in is still open. Finish or close it, then try again.") from None
        server.timeout = 1
        redirect = f"http://127.0.0.1:{CALLBACK_PORT}/callback"
        scopes = {"azure": "email openid profile"}.get(provider)
        query = {"provider": provider, "redirect_to": redirect, "code_challenge": challenge,
                 "code_challenge_method": "s256"}
        if scopes:
            query["scopes"] = scopes
        webbrowser.open(f"{PROJECT_URL}/auth/v1/authorize?{urlencode(query)}")
        if opened:
            opened()
        deadline = time.time() + timeout
        try:
            while not received and time.time() < deadline and not getattr(self, "cancel_browser", False):
                server.handle_request()
        finally:
            server.server_close()
            self.cancel_browser = False
        if "code" not in received:
            raise AccountError("Signing in did not finish. Try again." if received or time.time() < deadline
                               else "Signing in took too long. Try again.")
        self._keep(_call("POST", "/auth/v1/token?grant_type=pkce",
                         {"auth_code": received["code"], "code_verifier": verifier}))

    def sign_out(self):
        session, self.session = self.session, None
        forget_session()
        if session:
            try:
                _call("POST", "/auth/v1/logout", token=session["access_token"], timeout=8)
            except AccountError:
                pass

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
        manifest = {}
        try:
            manifest = json.loads((folder / "project.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        data = pack_folder(folder)
        if len(data) > MAX_CLOUD_FILE:
            raise AccountError("This presentation is too large for the cloud (50 MB at most).")
        slug = self.slug(folder)
        _call("POST", f"/storage/v1/object/projects/{self.user_id}/{slug}.zip", raw=data, token=self.token(),
              headers={"Content-Type": "application/zip", "x-upsert": "true"}, timeout=300)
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
        for row in self.cloud_projects():
            try:
                _call("DELETE", f"/storage/v1/object/projects/{self.user_id}/{row['slug']}.zip", token=token)
            except AccountError:
                pass
        _call("POST", "/rest/v1/rpc/delete_my_account", {}, token=token)
        self.session = None
        forget_session()


# ----- packing presentations --------------------------------------------------------------------
def pack_folder(folder):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(Path(folder).rglob("*")):
            if path.is_file() and not path.name.endswith((".tmp", ".lock")):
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
class _Job(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, work, parent=None):
        super().__init__(parent)
        self.work = work

    def run(self):
        try:
            self.finished_ok.emit(self.work())
        except AccountError as error:
            self.failed.emit(str(error))
        except Exception as error:      # keep the window alive whatever happens
            self.failed.emit(f"Something went wrong: {error}")


def run_async(parent, work, done=None, failed=None):
    job = _Job(work, parent)
    if done:
        job.finished_ok.connect(done)
    if failed:
        job.failed.connect(failed)
    job.finished.connect(job.deleteLater)
    job.start()
    return job


_ACCOUNT = []


def account():
    if not _ACCOUNT:
        _ACCOUNT.append(Account())
    return _ACCOUNT[0]


class AccountSignals(QObject):
    changed = Signal()


signals = AccountSignals()
