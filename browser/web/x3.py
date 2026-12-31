from PySide6.QtCore import QLibraryInfo,QLocale
import os
p=QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath); str((p,os.path.isdir(p),QLocale.system().name(),app_ if 0 else ''))
