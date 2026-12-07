"""Screens for presenting: names people recognise, and help to reach a TV or projector on Windows.

Video never travels over Bluetooth. A wireless TV or projector joins through Windows' "Cast"
(Miracast over Wi-Fi, Win+K) or a cable, and Windows may then mirror ("Duplicate") the laptop screen.
A mirrored TV is not a separate screen for any program, so we detect that and offer "Extend".
"""
import os
import sys

from PySide6.QtWidgets import QApplication

QDC_ONLY_ACTIVE_PATHS = 0x2
SDC_TOPOLOGY_EXTEND = 0x4
SDC_APPLY = 0x80


INTERNAL_TECHNOLOGIES = {0x80000000, 11, 13}  # built-in panel, embedded DisplayPort, embedded UDI
MIRACAST = 15


def screen_label(index, screen):
    """'Screen 2 · LG TV · 1920 × 1080' style text, with the screen's real (unscaled) resolution."""
    from app.core import msg
    size = screen.geometry().size() * screen.devicePixelRatio()
    return f"{msg('Screen {0}', index + 1)} · {screen_name(screen)} · {round(size.width())} × {round(size.height())}"


def screen_name(screen):
    """What people call the screen: 'This computer' for the built-in one, otherwise the monitor's name."""
    from app.core import msg
    info = windows_screen_info(screen)
    if info is not None:
        names = [str(msg("This computer")) if internal else friendly for friendly, internal, _ in info if friendly or internal]
        if names:
            name = " + ".join(dict.fromkeys(names))
            if any(wireless for _, _, wireless in info):
                name = str(msg("{0} (wireless)", name))
            return name
    return qt_screen_name(screen)


def qt_screen_name(screen):
    """Qt's own idea of the name. Mirrored displays arrive joined with '|' (e.g. '|LG TV')."""
    from app.core import msg
    raw = screen.name() or ""
    if "|" in raw or "|" in screen.model():
        name = " + ".join(part.strip() for part in raw.split("|") if part.strip())
    else:
        name = " ".join(part for part in (screen.manufacturer().strip(), screen.model().strip()) if part)
        if not name or name.lower() in ("default", "generic pnp monitor"):
            name = raw
    name = name.strip().lstrip("\\.")  # Windows device names look like \\.\DISPLAY2
    return name or str(msg("Display"))


def _display_targets():
    """{GDI device name: [(friendly name, built in?, wireless?), ...]} for every active display path."""
    import ctypes
    from ctypes import wintypes

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class PATH(ctypes.Structure):  # DISPLAYCONFIG_PATH_INFO
        _fields_ = [("sourceAdapter", LUID), ("sourceId", ctypes.c_uint32), ("sourceMode", ctypes.c_uint32),
                    ("sourceStatus", ctypes.c_uint32), ("targetAdapter", LUID), ("targetId", ctypes.c_uint32),
                    ("targetMode", ctypes.c_uint32), ("technology", ctypes.c_uint32), ("rotation", ctypes.c_uint32),
                    ("scaling", ctypes.c_uint32), ("refreshNum", ctypes.c_uint32), ("refreshDen", ctypes.c_uint32),
                    ("scanLine", ctypes.c_uint32), ("available", wintypes.BOOL), ("targetStatus", ctypes.c_uint32),
                    ("flags", ctypes.c_uint32)]

    class MODE(ctypes.Structure):  # DISPLAYCONFIG_MODE_INFO
        _fields_ = [("infoType", ctypes.c_uint32), ("id", ctypes.c_uint32), ("adapter", LUID),
                    ("data", ctypes.c_byte * 48)]

    class HEADER(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint32), ("size", ctypes.c_uint32), ("adapter", LUID), ("id", ctypes.c_uint32)]

    class SOURCE_NAME(ctypes.Structure):
        _fields_ = [("header", HEADER), ("gdiName", wintypes.WCHAR * 32)]

    class TARGET_NAME(ctypes.Structure):
        _fields_ = [("header", HEADER), ("flags", ctypes.c_uint32), ("technology", ctypes.c_uint32),
                    ("maker", ctypes.c_uint16), ("product", ctypes.c_uint16), ("connector", ctypes.c_uint32),
                    ("friendly", wintypes.WCHAR * 64), ("path", wintypes.WCHAR * 128)]

    user32 = ctypes.windll.user32
    count_paths, count_modes = ctypes.c_uint32(0), ctypes.c_uint32(0)
    if user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(count_paths), ctypes.byref(count_modes)):
        return {}
    paths, modes = (PATH * count_paths.value)(), (MODE * count_modes.value)()
    if user32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(count_paths), paths,
                                 ctypes.byref(count_modes), modes, None):
        return {}
    result = {}
    for path in paths[:count_paths.value]:
        source = SOURCE_NAME()
        source.header.type, source.header.size = 1, ctypes.sizeof(SOURCE_NAME)
        source.header.adapter, source.header.id = path.sourceAdapter, path.sourceId
        target = TARGET_NAME()
        target.header.type, target.header.size = 2, ctypes.sizeof(TARGET_NAME)
        target.header.adapter, target.header.id = path.targetAdapter, path.targetId
        if user32.DisplayConfigGetDeviceInfo(ctypes.byref(source)) or user32.DisplayConfigGetDeviceInfo(ctypes.byref(target)):
            continue
        technology = target.technology
        result.setdefault(source.gdiName.lower(), []).append(
            (target.friendly.strip(), technology in INTERNAL_TECHNOLOGIES, technology == MIRACAST))
    return result


def _monitor_devices():
    """[(GDI device name, left, top)] for each monitor Windows exposes to programs."""
    import ctypes
    from ctypes import wintypes

    class MONITORINFOEX(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD), ("szDevice", wintypes.WCHAR * 32)]

    found = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                       ctypes.POINTER(wintypes.RECT), ctypes.c_void_p)

    def visit(handle, _dc, _rect, _data):
        info = MONITORINFOEX()
        info.cbSize = ctypes.sizeof(MONITORINFOEX)
        if ctypes.windll.user32.GetMonitorInfoW(ctypes.c_void_p(handle), ctypes.byref(info)):
            found.append((info.szDevice.lower(), info.rcMonitor.left, info.rcMonitor.top))
        return 1

    ctypes.windll.user32.EnumDisplayMonitors(None, None, callback_type(visit), 0)
    return found


def windows_screen_info(screen):
    """Fresh names from Windows for one QScreen (Qt keeps stale names after Duplicate/Extend switches)."""
    if sys.platform != "win32":
        return None
    try:
        targets = _display_targets()
        device = (screen.name() or "").lower()
        if device not in targets:
            # Qt keeps each screen's native top-left corner; match the monitor that starts there.
            corner = screen.geometry().topLeft()
            device = next((name for name, left, top in _monitor_devices()
                           if (left, top) == (corner.x(), corner.y())), "")
        return targets.get(device)
    except Exception:
        return None


def active_display_count():
    """Displays Windows is driving right now (mirrored ones count separately), or None if unknown."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        paths, modes = wintypes.UINT(0), wintypes.UINT(0)
        result = ctypes.windll.user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(paths),
                                                                   ctypes.byref(modes))
        return paths.value if result == 0 else None
    except Exception:
        return None


def displays_mirrored():
    """True when a second display shows a copy of this one ('Duplicate')."""
    count = active_display_count()
    return count is not None and count > len(QApplication.screens())


def extend_displays():
    """Switch Windows from 'Duplicate' to 'Extend' so the TV becomes its own screen."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return ctypes.windll.user32.SetDisplayConfig(0, None, 0, None, SDC_TOPOLOGY_EXTEND | SDC_APPLY) == 0
    except Exception:
        return False


def open_cast_panel():
    """Open Windows' 'Cast' panel (Win+K), which lists wireless TVs and projectors nearby."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        keybd_event = ctypes.windll.user32.keybd_event
        win, key_k, release = 0x5B, 0x4B, 0x2
        keybd_event(win, 0, 0, 0)
        keybd_event(key_k, 0, 0, 0)
        keybd_event(key_k, 0, release, 0)
        keybd_event(win, 0, release, 0)
        return True
    except Exception:
        return open_display_settings()


def open_display_settings():
    if sys.platform != "win32":
        return False
    try:
        os.startfile("ms-settings:display")
        return True
    except OSError:
        return False
