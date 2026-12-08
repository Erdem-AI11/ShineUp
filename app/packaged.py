"""Whether Shine Up runs from its Microsoft Store (MSIX) package.

The Store installs, updates and registers a packaged app itself: its file types come from the
package manifest and new versions arrive through the Store. So a packaged Shine Up leaves the
registry alone and does not download installers of its own.
"""
import os
import sys
from functools import lru_cache

APPMODEL_ERROR_NO_PACKAGE = 15700
ERROR_INSUFFICIENT_BUFFER = 122
STORE_UPDATES_URL = "ms-windows-store://downloadsandupdates"


@lru_cache(maxsize=1)
def store_package():
    """True inside the MSIX package. SHINEUP_STORE=1 or 0 overrides the check (for tests)."""
    forced = os.environ.get("SHINEUP_STORE")
    if forced in ("0", "1"):
        return forced == "1"
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        length = ctypes.c_uint32(0)
        # With no buffer the call reports the length it needs, or that there is no package.
        result = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(length), None)
        return result == ERROR_INSUFFICIENT_BUFFER
    except (AttributeError, OSError):
        return False   # Windows before 8 has no packages
