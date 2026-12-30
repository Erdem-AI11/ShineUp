"""Key codes: one pasted on a computer opens Shine Up Pro there, without an account and without the internet.

A code is a number and an end date, signed. This code is public, so it only holds the public half of the key, which can
check a code and never make one; the codes are made elsewhere. A code that got into the wrong hands is named in REVOKED
and stops with the next version."""
import base64
import os
import re
from datetime import date, timedelta
from functools import lru_cache

from app import core, ed25519

PUBLIC_KEYS = ("60cfe6e1470489dad15887fb2c90a2fa3ced16bebb1f12f7ad3e46fa5fa02b97",)
REVOKED = ()                                     # numbers of codes that no longer count
PURPOSE = b"Shine Up Pro key code 1:"            # signed with it, so a signature made for anything else is no code
NUMBERS_FROM = 1767225600                        # a code's number: seconds since 2026 when it was made
DAYS_FROM = date(2026, 1, 1)
HEAD = "SHINEUP"


def pack(number, until):
    return number.to_bytes(4, "big") + ((until - DAYS_FROM).days if until else 0).to_bytes(2, "big")


def write(data):
    return HEAD + base64.b32encode(data).decode().rstrip("=")


@lru_cache(maxsize=8)
def read(code):
    """{"number", "until": the last day or None} of a code that was really made for Shine Up, else None. Spaces, line
    breaks and dashes that came along with it do not matter."""
    letters = re.sub(r"[\s\-\u200b-\u200f\u2060\ufeff\"'“”.]", "", str(code)).upper()
    if not letters.startswith(HEAD) or len(letters) > 200:
        return None
    letters = letters[len(HEAD):]
    try:
        data = base64.b32decode(letters + "=" * (-len(letters) % 8))
    except ValueError:
        return None
    if len(data) != 70:
        return None
    body, signature = data[:6], data[6:]
    if not any(ed25519.verify(bytes.fromhex(key), PURPOSE + body, signature) for key in PUBLIC_KEYS):
        return None
    days = int.from_bytes(body[4:], "big")
    return {"number": int.from_bytes(body[:4], "big"), "until": DAYS_FROM + timedelta(days=days) if days else None}


def problem(code):
    """Why this code does not open Pro here now, in words for msg(), or None when it does."""
    if not str(code).strip():
        return "Paste your key code first."
    facts = read(code)
    if facts is None:
        return "This is not a Shine Up key code. Copy the whole code and paste it again."
    if facts["number"] in REVOKED:
        return "This key code no longer works."
    if facts["until"] and facts["until"] < date.today():
        return "This key code has expired."
    return None


def key_file():
    return core.SETTINGS_FILE.with_name("pro.bin")


_kept = {}


def kept():
    """The code that was accepted on this computer, or "". Read from the disk once."""
    path = key_file()
    if path not in _kept:
        from app.account import _dpapi
        try:
            _kept[path] = _dpapi(path.read_bytes(), False).decode("utf-8")
        except (OSError, ValueError):
            _kept[path] = ""
    return _kept[path]


def current():
    """What the code kept here is, while it opens Pro; else None. Asked again each time, for the day it ends."""
    code = kept()
    return read(code) if code and problem(code) is None else None


def accept(code):
    """Keep this code: None when Pro is open now, else what is wrong with it."""
    wrong = problem(code)
    if wrong is None:
        from app.account import _dpapi
        path = key_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fresh = path.with_suffix(".tmp")
            fresh.write_bytes(_dpapi(str(code).strip().encode("utf-8"), True))
            os.replace(fresh, path)
        except OSError:
            return "The key code could not be saved on this computer."
        _kept[path] = str(code).strip()
    return wrong


def forget():
    path = key_file()
    path.unlink(missing_ok=True)
    _kept[path] = ""
