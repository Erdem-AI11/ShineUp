"""Import this before the app: what it keeps outside its own folder (the presentation history, contest results,
the caption models, the update note) then goes to a folder of the test's own, never to the user's."""
import os
import tempfile

from PySide6.QtCore import QStandardPaths

PLACE = tempfile.mkdtemp(prefix="shineup-apart-")
QStandardPaths.writableLocation = staticmethod(lambda _kind: PLACE)
os.environ["LOCALAPPDATA"] = PLACE
