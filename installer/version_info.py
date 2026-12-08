"""Write a Windows version resource for PyInstaller (--version-file / the spec's version=).

Programs that say who made them and what they are look less suspicious to antivirus
heuristics than bare ones, and Windows shows these details under Properties → Details.

    python installer/version_info.py <version> <output file> <file description> <original name>
"""
import re
import sys


def numbers(version):
    """0.1.1-beta.2 -> (0, 1, 1, 2): the fourth number is the beta (or rc) number."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(?:alpha|beta|rc)\.(\d+))?", version)
    if not match:
        raise SystemExit(f"Unsupported version: {version}")
    return tuple(int(part or 0) for part in match.groups())


def main():
    version, output, description, original = sys.argv[1:5]
    four = numbers(version)
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={four}, prodvers={four}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Berkay Erdem'),
      StringStruct('FileDescription', {description!r}),
      StringStruct('FileVersion', {version!r}),
      StringStruct('InternalName', {original.rsplit('.', 1)[0]!r}),
      StringStruct('LegalCopyright', 'Copyright (c) Berkay Erdem'),
      StringStruct('OriginalFilename', {original!r}),
      StringStruct('ProductName', 'Shine Up'),
      StringStruct('ProductVersion', {version!r})])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    with open(output, "w", encoding="utf-8") as stream:
        stream.write(text)


if __name__ == "__main__":
    main()
