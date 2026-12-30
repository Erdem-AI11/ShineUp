"""A key code opens Shine Up Pro on a computer without an account; one that was not made with the signing key, was changed,
has ended or was called back does not.  Run: python tests/test_pro_key.py, or pytest."""
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apart  # noqa: E402,F401
import hashlib  # noqa: E402

from app import core, ed25519 as curve, pro_key  # noqa: E402

core.SETTINGS_FILE = Path(tempfile.mkdtemp()) / "settings.json"
SEED = bytes(range(32))                         # a key of the test's own


def halves(seed):
    long = hashlib.sha512(seed).digest()
    return int.from_bytes(long[:32], "little") & (1 << 254) - 8 | 1 << 254, long[32:]


def sign(seed, message):
    number, prefix = halves(seed)
    public = curve.pack(curve.times(number, curve.BASE))
    once = curve.digest(prefix, message)
    first = curve.pack(curve.times(once, curve.BASE))
    return public, first + ((once + curve.digest(first, public, message) * number) % curve.ORDER).to_bytes(32, "little")


def code(number=7, until=None, seed=SEED, purpose=pro_key.PURPOSE):
    body = pro_key.pack(number, until)
    return pro_key.write(body + sign(seed, purpose + body)[1])


OURS = pro_key.PUBLIC_KEYS
pro_key.PUBLIC_KEYS = (sign(SEED, b"")[0].hex(),)


def test_the_signature_is_the_one_everybody_uses():
    """RFC 8032, tests 1 and 2."""
    for seed, public, message, signature in (
            ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
             "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
             "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
            ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
             "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
             "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")):
        seed, public, message, signature = map(bytes.fromhex, (seed, public, message, signature))
        assert sign(seed, message) == (public, signature) and curve.verify(public, message, signature)
        assert not curve.verify(public, message + b"!", signature)
        raised = int.from_bytes(signature[32:], "little") + curve.ORDER          # the same number written another way
        assert not curve.verify(public, message, signature[:32] + raised.to_bytes(32, "little"))


def test_only_a_whole_real_code_opens():
    good = code()
    assert pro_key.read(good) == {"number": 7, "until": None} and pro_key.problem(good) is None
    for pasted in (f"  {good}\n", good.lower(), "\n".join(good[n:n + 20] for n in range(0, len(good), 20)), f'"{good}"',
                   "-".join(good[n:n + 7] for n in range(0, len(good), 7))):
        assert pro_key.read(pasted) == pro_key.read(good), pasted
    for spot in range(len(good)):
        assert pro_key.read(good[:spot] + ("B" if good[spot] != "B" else "C") + good[spot + 1:]) in (None, pro_key.read(good))
    for bad in (good[:-8], good + "A" * 8, good[7:], "SHINEUP", "x", "ğüş", "SHINEUP" + "1" * 112, "A" * 5000,
                code(seed=bytes(32)), code(purpose=b"")):
        assert pro_key.problem(bad), bad
    assert pro_key.problem("  ") == "Paste your key code first."


def test_an_end_and_one_called_back():
    today = date.today()
    assert pro_key.problem(code(until=today)) is None                              # its last day still counts
    assert "expired" in pro_key.problem(code(until=today - timedelta(1)))
    pro_key.REVOKED = (7,)
    try:
        assert "no longer" in pro_key.problem(code(7)) and pro_key.problem(code(8)) is None
    finally:
        pro_key.REVOKED = ()


def test_it_stays_on_this_computer_until_it_is_removed():
    assert pro_key.current() is None and pro_key.accept("nonsense") and not pro_key.key_file().exists()
    good = code(until=date.today() + timedelta(30))
    assert pro_key.accept(good) is None and pro_key.current()["until"] == date.today() + timedelta(30)
    pro_key._kept.clear()                                                          # Shine Up was closed and opened
    assert pro_key.current()["number"] == 7
    if sys.platform == "win32":
        assert good.encode() not in pro_key.key_file().read_bytes()
    assert pro_key.accept("nonsense") and pro_key.current()                        # a wrong one leaves the good one
    pro_key.forget()
    assert pro_key.current() is None and not pro_key.key_file().exists()
    pro_key.key_file().write_bytes(b"damaged")
    pro_key._kept.clear()
    assert pro_key.current() is None
    pro_key.forget()


def test_the_app_holds_only_the_public_half():
    assert OURS and all(curve.unpack(bytes.fromhex(key)) for key in OURS)
    root = Path(pro_key.__file__).parent
    assert not any("make_secret" in path.read_text(encoding="utf-8") for path in root.rglob("*.py"))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
