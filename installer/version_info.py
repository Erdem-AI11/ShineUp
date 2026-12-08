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


def msix_version(version):
    """The Store package version: a.b.(patch*1000 + stage*100 + n).0.

    The Store needs the last number to be 0 and each upload to be higher than the one before, so the
    stage and its number move into the third: 0.1.3-beta.1 -> 0.1.3201.0, 0.1.3 -> 0.1.3900.0
    (alpha 1xx, beta 2xx, rc 3xx, the final release 900)."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?", version)
    if not match:
        raise SystemExit(f"Unsupported version: {version}")
    major, minor, patch, stage, number = match.groups()
    number = int(number or 0)
    if number > 99 or int(patch) > 64:
        raise SystemExit(f"Version {version} does not fit a Store package version")
    third = int(patch) * 1000 + ({"alpha": 100, "beta": 200, "rc": 300}.get(stage, 900)) + number
    return f"{int(major)}.{int(minor)}.{third}.0"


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
