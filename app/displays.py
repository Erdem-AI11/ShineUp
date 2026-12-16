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


# 3840 x 2160 in the list of television formats (CTA-861), at any rate and shape.
UHD_FORMATS = {*range(93, 98), *range(103, 108), 117, 118, 119, 120}


def edid_sizes(edid):
    """The picture sizes a display says it takes, from its own description (EDID): set((w, h))."""
    sizes = set()

    def timing(block):
        if len(block) == 18 and (block[0] or block[1]):
            sizes.add((block[2] | (block[4] & 0xF0) << 4, block[5] | (block[7] & 0xF0) << 4))

    if len(edid) < 128:
        return sizes
    for at in (54, 72, 90, 108):
        timing(edid[at:at + 18])
    for start in range(128, len(edid) - 127, 128):
        block = edid[start:start + 128]
        if block[0] != 2:        # only the television extension holds what is looked for here
            continue
        end = block[2] if 4 <= block[2] <= 127 else 127
        at = 4
        while at < end and block[2] >= 4:
            kind, length = block[at] >> 5, block[at] & 31
            part = block[at + 1:at + 1 + length]
            at += 1 + length
            formats = []
            if kind == 2:                                     # video formats
                formats = [v & 127 if 129 <= v <= 192 else v for v in part]
            elif kind == 7 and part[:1] == b"\x0e":           # formats in 4:2:0 only (4K at 60 Hz on HDMI 2.0)
                formats = [v & 127 if 129 <= v <= 192 else v for v in part[1:]]
            elif kind == 3 and part[:3] == b"\x03\x0c\x00" and len(part) > 7 and part[7] & 0x20:
                place = 8 + (2 if part[7] & 0x80 else 0) + (2 if part[7] & 0x40 else 0) + 1
                if len(part) > place:                         # 4K as HDMI 1.4 writes it
                    own = part[place + 1:place + 1 + (part[place] >> 5)]
                    if any(v in (1, 2, 3) for v in own):
                        sizes.add((3840, 2160))
            if any(v in UHD_FORMATS for v in formats):
                sizes.add((3840, 2160))
        if block[2] >= 4:
            for at in range(end, 110, 18):
                timing(block[at:at + 18])
    return sizes


def read_edid(path):
    """The EDID Windows keeps for a monitor, by its device path (\\\\?\\DISPLAY#LGD1234#5&1...#{...})."""
    import winreg
    parts = str(path).split("#")
    if len(parts) < 3:
        return b""
    key = "SYSTEM\\CurrentControlSet\\Enum\\DISPLAY\\" + parts[1] + "\\" + parts[2] + "\\Device Parameters"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as place:
            return bytes(winreg.QueryValueEx(place, "EDID")[0])
    except OSError:
        return b""


def own_resolution(recommended, edid):
    """A display's real resolution. Many 4K TVs and boards recommend full HD to computers although
    they list 4K as well; taken at their word, slides stayed at full HD on them.

    Computer monitors above full HD are believed: some of those accept 4K only to shrink it."""
    if recommended[0] <= 1920 and (3840, 2160) in edid_sizes(edid):
        upright = recommended[1] > recommended[0]
        return (2160, 3840) if upright else (3840, 2160)
    return recommended


def display_modes():
    """Every active display: (GDI device, friendly name, built in?, (w, h) Windows draws, (w, h) native, wireless?).

    A display fed less than its own resolution, or another shape (a 16:9 smart board sharing a 16:10
    laptop's picture), blows the picture up itself: everything looks soft, and text squashed or stretched."""
    if sys.platform != "win32":
        return []
    try:
        return _display_modes()
    except Exception:
        return []


def _display_modes():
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

    class SOURCE_MODE(ctypes.Structure):
        _fields_ = [("width", ctypes.c_uint32), ("height", ctypes.c_uint32), ("format", ctypes.c_uint32),
                    ("x", ctypes.c_int32), ("y", ctypes.c_int32)]

    class RATIONAL(ctypes.Structure):
        _fields_ = [("num", ctypes.c_uint32), ("den", ctypes.c_uint32)]

    class SIZE2(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_uint32), ("cy", ctypes.c_uint32)]

    class TARGET_MODE(ctypes.Structure):  # DISPLAYCONFIG_VIDEO_SIGNAL_INFO
        _fields_ = [("pixelRate", ctypes.c_uint64), ("hSync", RATIONAL), ("vSync", RATIONAL),
                    ("active", SIZE2), ("total", SIZE2), ("standard", ctypes.c_uint32), ("scanLine", ctypes.c_uint32)]

    class MODE_DATA(ctypes.Union):
        _fields_ = [("target", TARGET_MODE), ("source", SOURCE_MODE), ("raw", ctypes.c_byte * 48)]

    class MODE(ctypes.Structure):  # DISPLAYCONFIG_MODE_INFO
        _fields_ = [("infoType", ctypes.c_uint32), ("id", ctypes.c_uint32), ("adapter", LUID), ("data", MODE_DATA)]

    class HEADER(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint32), ("size", ctypes.c_uint32), ("adapter", LUID), ("id", ctypes.c_uint32)]

    class SOURCE_NAME(ctypes.Structure):
        _fields_ = [("header", HEADER), ("gdiName", wintypes.WCHAR * 32)]

    class TARGET_NAME(ctypes.Structure):
        _fields_ = [("header", HEADER), ("flags", ctypes.c_uint32), ("technology", ctypes.c_uint32),
                    ("maker", ctypes.c_uint16), ("product", ctypes.c_uint16), ("connector", ctypes.c_uint32),
                    ("friendly", wintypes.WCHAR * 64), ("path", wintypes.WCHAR * 128)]

    class PREFERRED(ctypes.Structure):  # DISPLAYCONFIG_TARGET_PREFERRED_MODE
        _fields_ = [("header", HEADER), ("width", ctypes.c_uint32), ("height", ctypes.c_uint32),
                    ("target", TARGET_MODE)]

    user32 = ctypes.windll.user32
    count_paths, count_modes = ctypes.c_uint32(0), ctypes.c_uint32(0)
    if user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(count_paths), ctypes.byref(count_modes)):
        return []
    paths, modes = (PATH * count_paths.value)(), (MODE * count_modes.value)()
    if user32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(count_paths), paths,
                                 ctypes.byref(count_modes), modes, None):
        return []
    found = []
    for path in paths[:count_paths.value]:
        source = SOURCE_NAME()
        source.header.type, source.header.size = 1, ctypes.sizeof(SOURCE_NAME)
        source.header.adapter, source.header.id = path.sourceAdapter, path.sourceId
        target = TARGET_NAME()
        target.header.type, target.header.size = 2, ctypes.sizeof(TARGET_NAME)
        target.header.adapter, target.header.id = path.targetAdapter, path.targetId
        preferred = PREFERRED()
        preferred.header.type, preferred.header.size = 3, ctypes.sizeof(PREFERRED)
        preferred.header.adapter, preferred.header.id = path.targetAdapter, path.targetId
        if user32.DisplayConfigGetDeviceInfo(ctypes.byref(source)) or user32.DisplayConfigGetDeviceInfo(ctypes.byref(target)):
            continue
        native = (0, 0)
        if not user32.DisplayConfigGetDeviceInfo(ctypes.byref(preferred)):
            native = (preferred.width, preferred.height)
        native = own_resolution(native, read_edid(target.path))
        drawn = (0, 0)
        if path.sourceMode < count_modes.value and modes[path.sourceMode].infoType == 1:
            mode = modes[path.sourceMode].data.source
            drawn = (mode.width, mode.height)
        if path.rotation in (2, 4):  # turned a quarter: Windows reports the native size upright
            native = native[::-1]
        found.append((source.gdiName, target.friendly.strip(), target.technology in INTERNAL_TECHNOLOGIES,
                      drawn, native, path.technology == MIRACAST or target.technology == MIRACAST))
    return found


def soft_displays(shown_on=None):
    """External displays Windows feeds below their own resolution or in another shape.

    shown_on: only this device, where a show is about to open; then a built-in screen counts as
    well (the panel of a smart board with its own computer, a 4K laptop).

    [(friendly name, GDI device, (w, h) drawn, (w, h) native, mirrored?)]; mirrored when the
    laptop's own screen shares the same picture ("Duplicate"), which forces one resolution on both."""
    modes = display_modes()
    sources = {}
    for device, *_ in modes:
        sources[device] = sources.get(device, 0) + 1
    soft = []
    for device, friendly, internal, drawn, native, wireless in modes:
        # A wireless (cast) display gets the size the stream decides: nothing to fix from here.
        if (internal and device != shown_on) or wireless or 0 in drawn or 0 in native or drawn == native:
            continue
        if shown_on is not None and device != shown_on:
            continue
        other_shape = abs(drawn[0] / drawn[1] - native[0] / native[1]) > 0.02 * native[0] / native[1]
        smaller = drawn[0] < native[0] * 0.9
        if other_shape or smaller:
            if internal and not friendly:
                from app.core import msg
                friendly = str(msg("This computer"))
            soft.append((friendly or device, device, drawn, native, sources[device] > 1))
    return soft


_DEVMODE = None


def _devmode():
    global _DEVMODE
    if _DEVMODE is None:
        import ctypes
        from ctypes import wintypes

        class DEVMODEW(ctypes.Structure):
            _fields_ = [("dmDeviceName", wintypes.WCHAR * 32), ("dmSpecVersion", wintypes.WORD),
                        ("dmDriverVersion", wintypes.WORD), ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD),
                        ("dmFields", wintypes.DWORD), ("dmPositionX", wintypes.LONG), ("dmPositionY", wintypes.LONG),
                        ("dmDisplayOrientation", wintypes.DWORD), ("dmDisplayFixedOutput", wintypes.DWORD),
                        ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
                        ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short), ("dmFormName", wintypes.WCHAR * 32),
                        ("dmLogPixels", wintypes.WORD), ("dmBitsPerPel", wintypes.DWORD), ("dmPelsWidth", wintypes.DWORD),
                        ("dmPelsHeight", wintypes.DWORD), ("dmDisplayFlags", wintypes.DWORD),
                        ("dmDisplayFrequency", wintypes.DWORD), ("dmICMMethod", wintypes.DWORD),
                        ("dmICMIntent", wintypes.DWORD), ("dmMediaType", wintypes.DWORD), ("dmDitherType", wintypes.DWORD),
                        ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
                        ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]
        _DEVMODE = DEVMODEW
    return _DEVMODE


def _rates(device, size):
    """Refresh rates to try for a size, best first: what Windows has stored for it, then the smoothest
    up to 60 Hz (4K over an older HDMI only runs at 30), then the rest."""
    import ctypes
    DEVMODEW = _devmode()
    user32 = ctypes.windll.user32
    found, index = set(), 0
    while index < 4000:
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        if not user32.EnumDisplaySettingsW(device, index, ctypes.byref(mode)):
            break
        if (mode.dmPelsWidth, mode.dmPelsHeight) == tuple(size) and not mode.dmDisplayFlags & 2:   # not interlaced
            found.add(mode.dmDisplayFrequency)
        index += 1
    rates = sorted((r for r in found if r <= 60), reverse=True) + sorted(r for r in found if r > 60)
    stored = DEVMODEW()
    stored.dmSize = ctypes.sizeof(DEVMODEW)
    if (user32.EnumDisplaySettingsW(device, -2, ctypes.byref(stored))      # ENUM_REGISTRY_SETTINGS
            and (stored.dmPelsWidth, stored.dmPelsHeight) == tuple(size) and stored.dmDisplayFrequency > 1):
        rates = [stored.dmDisplayFrequency] + [r for r in rates if r != stored.dmDisplayFrequency]
    return rates


def display_resolutions(device):
    """Every (w, h) Windows can drive this display at (in Duplicate: what both screens share)."""
    if sys.platform != "win32":
        return set()
    try:
        import ctypes
        DEVMODEW = _devmode()
        found, index = set(), 0
        while index < 4000:
            mode = DEVMODEW()
            mode.dmSize = ctypes.sizeof(DEVMODEW)
            if not ctypes.windll.user32.EnumDisplaySettingsW(device, index, ctypes.byref(mode)):
                break
            if mode.dmBitsPerPel >= 24 or mode.dmBitsPerPel == 0:
                found.add((mode.dmPelsWidth, mode.dmPelsHeight))
            index += 1
        return found
    except Exception:
        return set()


def best_resolution(device, drawn, native):
    """The size to switch to: the native one, or else the largest one in the display's own shape.

    In Duplicate a laptop may not reach the board's 4K; a 16:9 size it does reach still keeps text
    from looking squashed. None when nothing is better than what runs now."""
    modes = display_resolutions(device)
    if not modes or native in modes:
        return native
    shape = native[0] / native[1]
    same = [m for m in modes if m[1] and abs(m[0] / m[1] - shape) <= 0.02 * shape]
    if not same:
        return None
    best = max(same, key=lambda m: m[0] * m[1])
    drawn_same = drawn[1] and abs(drawn[0] / drawn[1] - shape) <= 0.02 * shape
    if best == tuple(drawn) or (drawn_same and best[0] <= drawn[0]):
        return None
    return best


def set_resolution(device, size, keep=False):
    """Drive one display at size. keep=False changes it until Windows resets it (unplug, restart)
    or we set it back; keep=True stores it like Windows Settings does. Tested first, never forced."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        DEVMODEW = _devmode()
        user32 = ctypes.windll.user32
        mode = DEVMODEW()
        mode.dmSize = ctypes.sizeof(DEVMODEW)
        if not user32.EnumDisplaySettingsW(device, -1, ctypes.byref(mode)):  # ENUM_CURRENT_SETTINGS
            return False
        mode.dmPelsWidth, mode.dmPelsHeight = size
        for rate in _rates(device, size) + [0]:
            mode.dmFields = 0x80000 | 0x100000  # DM_PELSWIDTH | DM_PELSHEIGHT
            if rate:
                mode.dmFields |= 0x400000       # DM_DISPLAYFREQUENCY
                mode.dmDisplayFrequency = rate
            if user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 0x2, None):  # CDS_TEST
                continue
            if user32.ChangeDisplaySettingsExW(device, ctypes.byref(mode), None, 0x1 if keep else 0, None) == 0:
                return True
        return False
    except Exception:
        return False


def use_native_resolution(device, size):
    """Switch one display to its own resolution for good (what Windows Settings marks Recommended)."""
    return set_resolution(device, size, keep=True)


def screen_for_device(device):
    """The QScreen Windows calls device (\\.\DISPLAY2), matched by its top-left corner; or None."""
    try:
        corners = {name: (left, top) for name, left, top in _monitor_devices()}
    except Exception:
        return None
    corner = corners.get(str(device).lower())
    for screen in QApplication.screens():
        if (screen.name() or "").lower() == str(device).lower():
            return screen
        point = screen.geometry().topLeft()
        if corner == (point.x(), point.y()):
            return screen
    return None


def device_for_screen(screen):
    """Windows' name (\\\\.\\DISPLAY2) of a QScreen's display, or None."""
    if sys.platform != "win32" or screen is None:
        return None
    for device in {mode[0] for mode in display_modes()}:
        if screen_for_device(device) is screen:
            return device
    return None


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
