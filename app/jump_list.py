"""The menu Windows shows when the Shine Up button on the taskbar is right-clicked or held.

Windows calls it a Jump List. Shine Up fills it with its own tasks (new presentation, open, import,
start presenting, feedback), each with an icon, and a "Recent presentations" list that opens a
presentation in one click. It is written through the shell's COM interfaces with ctypes, so no
extra package is needed. Every entry launches Shine Up with an argument; a copy that is already
open receives it through app.single_instance instead of a second window starting.
"""
import ctypes
import sys
import uuid
from ctypes import POINTER, byref, c_int, c_uint, c_ushort, c_void_p, c_wchar_p
from pathlib import Path

APP_ID = "ShineUp.Desktop"
TASKS = ("new", "open", "import", "present", "feedback")
TASK_ICONS = {"new": "plus", "open": "presentations", "import": "import", "present": "play", "feedback": "feedback"}
TASK_TITLES = {"new": "New presentation", "open": "Open presentation", "import": "Import presentation",
               "present": "Start presentation", "feedback": "Send feedback"}
TASK_TIPS = {"new": "Start a new, empty presentation",
             "open": "Choose one of your presentations",
             "import": "Bring in a PowerPoint, Google Slides or PDF file",
             "present": "Present the last presentation you opened",
             "feedback": "Tell us what you think of Shine Up"}
RECENT_COUNT = 6


class GUID(ctypes.Structure):
    _fields_ = [("data", ctypes.c_byte * 16)]

    @classmethod
    def of(cls, text):
        guid = cls()
        ctypes.memmove(guid.data, uuid.UUID(text).bytes_le, 16)
        return guid


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", ctypes.c_ulong)]


class PROPVARIANT(ctypes.Structure):
    # vt, three reserved words, then the value (a pointer or a short); 24 bytes on 64-bit Windows.
    _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                ("value", c_void_p), ("pad", c_void_p)]


CLSID_DestinationList = GUID.of("77f10cf0-3db5-4966-b520-b7c54fd35ed6")
CLSID_EnumerableObjectCollection = GUID.of("2d3468c1-36a7-43b6-ac24-d3f02fd9607a")
CLSID_ShellLink = GUID.of("00021401-0000-0000-c000-000000000046")
IID_ICustomDestinationList = GUID.of("6332debf-87b5-4670-90c0-5e57b408a49e")
IID_IObjectArray = GUID.of("92ca9dcd-5622-4bba-a805-5e9f541bd8c9")
IID_IObjectCollection = GUID.of("5632b1a4-e38a-400a-928a-d4cd63230295")
IID_IShellLinkW = GUID.of("000214f9-0000-0000-c000-000000000046")
IID_IPropertyStore = GUID.of("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")
PKEY_Title = PROPERTYKEY(GUID.of("f29f85e0-4ff9-1068-ab91-08002b27b3d9"), 2)
PKEY_Separator = PROPERTYKEY(GUID.of("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), 6)
PKEY_AppUserModel_ID = PROPERTYKEY(GUID.of("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), 5)
PKEY_RelaunchCommand = PROPERTYKEY(GUID.of("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), 2)
PKEY_RelaunchIcon = PROPERTYKEY(GUID.of("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), 3)
PKEY_RelaunchDisplayName = PROPERTYKEY(GUID.of("9f4c2855-9f79-4b39-a8d0-e1d42de1d5f3"), 4)
CLSCTX_INPROC_SERVER = 1
VT_BOOL, VT_LPWSTR = 11, 31


class _Com:
    """A COM interface pointer with calls by vtable slot."""

    def __init__(self, pointer):
        self.ptr = c_void_p(pointer) if not isinstance(pointer, c_void_p) else pointer

    def call(self, slot, *args, argtypes=()):
        vtable = ctypes.cast(self.ptr, POINTER(POINTER(c_void_p))).contents
        function = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *argtypes)(vtable[slot])
        return function(self.ptr, *args)

    def query(self, iid):
        out = c_void_p()
        self.call(0, byref(iid), byref(out), argtypes=(c_void_p, c_void_p))
        return _Com(out)

    def release(self):
        if self.ptr:
            vtable = ctypes.cast(self.ptr, POINTER(POINTER(c_void_p))).contents
            ctypes.WINFUNCTYPE(c_uint, c_void_p)(vtable[2])(self.ptr)
            self.ptr = c_void_p()


def _create(clsid, iid):
    out = c_void_p()
    ctypes.oledll.ole32.CoCreateInstance(byref(clsid), None, CLSCTX_INPROC_SERVER, byref(iid), byref(out))
    return _Com(out)


def launch_target():
    """The program and the leading arguments that start Shine Up (the exe, or pythonw main.py)."""
    if getattr(sys, "frozen", False):
        return sys.executable, ""
    python = Path(sys.executable)
    windowed = python.with_name("pythonw.exe")
    if windowed.exists():
        python = windowed
    script = Path(__file__).resolve().parent.parent / "main.py"
    return str(python), f'"{script}"'


def _set_text_property(store, key, text):
    value = PROPVARIANT()
    value.vt = VT_LPWSTR
    buffer = ctypes.create_unicode_buffer(text)
    value.value = ctypes.cast(buffer, c_void_p)
    store.call(6, byref(key), byref(value), argtypes=(c_void_p, c_void_p))


def _link(title, arguments="", icon="", tip="", separator=False):
    link = _create(CLSID_ShellLink, IID_IShellLinkW)
    program, lead = launch_target()
    link.call(20, program, argtypes=(c_wchar_p,))                                     # SetPath
    link.call(11, f"{lead} {arguments}".strip(), argtypes=(c_wchar_p,))               # SetArguments
    link.call(9, str(Path(program).parent if getattr(sys, "frozen", False)
                     else Path(__file__).resolve().parent.parent), argtypes=(c_wchar_p,))
    if tip:
        link.call(7, tip[:259], argtypes=(c_wchar_p,))                                # SetDescription
    if icon:
        link.call(17, icon, 0, argtypes=(c_wchar_p, c_int))                           # SetIconLocation
    store = link.query(IID_IPropertyStore)
    if separator:
        value = PROPVARIANT()
        value.vt = VT_BOOL
        value.value = c_void_p(0xFFFF)  # VARIANT_TRUE
        store.call(6, byref(PKEY_Separator), byref(value), argtypes=(c_void_p, c_void_p))
    else:
        _set_text_property(store, PKEY_Title, title)
    store.call(7)                                                                     # Commit
    store.release()
    return link


def _removed_arguments(removed):
    """The arguments of the entries the person removed from the list: Windows refuses them back."""
    found = set()
    count = c_uint()
    removed.call(3, byref(count), argtypes=(c_void_p,))
    for index in range(count.value):
        item = c_void_p()
        try:
            removed.call(4, index, byref(IID_IShellLinkW), byref(item), argtypes=(c_uint, c_void_p, c_void_p))
        except OSError:
            continue
        link = _Com(item)
        buffer = ctypes.create_unicode_buffer(2048)
        try:
            link.call(10, buffer, 2048, argtypes=(c_wchar_p, c_int))
            found.add(buffer.value.strip())
        except OSError:
            pass
        link.release()
    return found


def task_icon(kind, folder):
    """A small purple tile with the task's white symbol, saved as .ico for the shell."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QImage, QPainter

    from app.graphics import ui_icon_pixmap

    path = Path(folder) / f"task-{kind}.ico"
    if path.is_file():
        return str(path)
    size = 32
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#7357D9"))
    painter.drawRoundedRect(QRectF(1, 1, size - 2, size - 2), 8, 8)
    glyph = ui_icon_pixmap(TASK_ICONS.get(kind, kind), "#FFFFFF", 20, 1.0, 2.2)
    painter.drawPixmap(6, 6, glyph)
    painter.end()
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path) if image.save(str(path), "ICO") else ""


def project_icon(folder):
    from app.file_types import icon_path
    icon = icon_path()
    return str(icon) if icon and Path(icon).is_file() else ""


def update_jump_list(recent=(), translate=str, icon_folder=None):
    """Write Shine Up's taskbar Jump List. `recent`: (title, project folder) pairs, newest first.

    Returns True when Windows accepted the list. Never raises: the taskbar is a nicety."""
    if sys.platform != "win32":
        return False
    try:
        ctypes.oledll.ole32.CoInitializeEx(None, 2)  # apartment threaded, as Qt's GUI thread is
    except OSError:
        pass  # already initialised, possibly in another mode: fine for these in-process objects
    links = []
    destination = None
    try:
        destination = _create(CLSID_DestinationList, IID_ICustomDestinationList)
        destination.call(3, APP_ID, argtypes=(c_wchar_p,))                            # SetAppID
        slots = c_uint()
        removed_ptr = c_void_p()
        destination.call(4, byref(slots), byref(IID_IObjectArray), byref(removed_ptr),
                         argtypes=(c_void_p, c_void_p, c_void_p))                      # BeginList
        removed = _Com(removed_ptr)
        refused = _removed_arguments(removed)
        removed.release()
        _, lead = launch_target()

        def allowed(arguments):
            return f"{lead} {arguments}".strip() not in refused

        recent = [(title, folder) for title, folder in recent
                  if Path(folder).is_dir() and allowed(f'--project "{folder}"')][:RECENT_COUNT]
        if recent:
            collection = _create(CLSID_EnumerableObjectCollection, IID_IObjectCollection)
            icon = project_icon(None)
            for title, folder in recent:
                link = _link(title, f'--project "{folder}"', icon, translate("Open {0}").format(title))
                links.append(link)
                collection.call(5, link.ptr, argtypes=(c_void_p,))                    # AddObject
            array = collection.query(IID_IObjectArray)
            try:
                destination.call(5, translate("Recent presentations"), array.ptr,
                                 argtypes=(c_wchar_p, c_void_p))                       # AppendCategory
            except OSError:
                pass  # a category Windows will not take must not cost the tasks
            array.release()
            collection.release()

        tasks = _create(CLSID_EnumerableObjectCollection, IID_IObjectCollection)
        for kind in TASKS:
            if kind == "feedback":
                separator = _link("", separator=True)
                links.append(separator)
                tasks.call(5, separator.ptr, argtypes=(c_void_p,))
            icon = task_icon(kind, icon_folder) if icon_folder else ""
            link = _link(translate(TASK_TITLES[kind]), f"--task {kind}", icon, translate(TASK_TIPS[kind]))
            links.append(link)
            tasks.call(5, link.ptr, argtypes=(c_void_p,))
        array = tasks.query(IID_IObjectArray)
        destination.call(7, array.ptr, argtypes=(c_void_p,))                           # AddUserTasks
        array.release()
        tasks.release()
        destination.call(8)                                                            # CommitList
        return True
    except OSError:
        if destination is not None and destination.ptr:
            try:
                destination.call(11)                                                   # AbortList
            except OSError:
                pass
        return False
    finally:
        for link in links:
            link.release()
        if destination is not None:
            destination.release()


def brand_window(window):
    """Give a window Shine Up's identity on the taskbar: its app ID, icon and relaunch command.

    With an explicit app ID (needed for the Jump List) Windows takes the taskbar button's icon from a
    shortcut carrying that ID; started from main.py there is none, and the button showed the
    system's blank program icon. The same details stored on the window itself fix that."""
    if sys.platform != "win32":
        return False
    try:
        from app.file_types import icon_path
        store_ptr = c_void_p()
        hwnd = c_void_p(int(window.winId()))
        ctypes.windll.shell32.SHGetPropertyStoreForWindow(hwnd, byref(IID_IPropertyStore), byref(store_ptr))
        store = _Com(store_ptr)
        program, lead = launch_target()
        icon = str(icon_path())
        _set_text_property(store, PKEY_AppUserModel_ID, APP_ID)
        _set_text_property(store, PKEY_RelaunchCommand, f'"{program}" {lead}'.strip())
        _set_text_property(store, PKEY_RelaunchDisplayName, "Shine Up")
        if Path(icon).is_file():
            _set_text_property(store, PKEY_RelaunchIcon, f"{icon},0")
        store.call(7)                                                         # Commit
        store.release()
        return True
    except (OSError, ValueError, AttributeError):
        return False


def parse_arguments(arguments):
    """`--task new` and `--project "folder"` from the command line: (task, project folder)."""
    task = project = None
    items = list(arguments)
    for index, value in enumerate(items):
        if value == "--task" and index + 1 < len(items) and items[index + 1] in TASKS:
            task = items[index + 1]
        elif value == "--project" and index + 1 < len(items):
            project = items[index + 1]
    return task, project
