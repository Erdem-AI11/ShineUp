"""Packs the icon library the editor offers (assets/icons/library.bin) from Tabler Icons.

    python installer/make_icon_library.py <the unpacked @tabler/icons npm package>

Leaves out logos and names that belong to someone (category Brand and OWNED), and the drawings that are only old
names of others (they are not in icons.json). icons/sections.txt is what is shown before anything is searched,
icons/words_tr.txt the Turkish names and search words."""
import json
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
OWNED = ("michelin", "pokeball", "pacman", "lego")


def drawing(nodes):
    """The paths of one icon in one line, parted by "|"; a part that is filled as well as drawn starts with "*"."""
    return "|".join(("*" if about.get("fill") == "currentColor" else "") + about["d"] for _tag, about in nodes)


def main(package):
    package = Path(package)
    read = lambda name: json.loads((package / name).read_text(encoding="utf-8"))
    about, outline, filled = read("icons.json"), read("tabler-nodes-outline.json"), read("tabler-nodes-filled.json")
    icons = {}
    for name, facts in sorted(about.items()):
        if facts["category"] == "Brand" or name.startswith("brand-") or name.split("-")[0] in OWNED or name not in outline:
            continue
        own = set(name.split("-"))
        tags = sorted({str(tag).lower() for tag in facts["tags"]} - own)
        solid = filled.get(name)
        icons[name] = [drawing(outline[name]),
                       "|".join(node[1]["d"] for node in solid) if solid else "", " ".join(tags)]
    sections = []
    for line in (HERE / "icons" / "sections.txt").read_text(encoding="utf-8").splitlines():
        title, _, names = line.partition(":")
        if names:
            missing = [name for name in names.split() if name not in icons]
            if missing:
                raise SystemExit(f"{title}: no such icon: {missing}")
            sections.append([title.strip(), names.split()])
    words = {}
    for line in (HERE / "icons" / "words_tr.txt").read_text(encoding="utf-8").splitlines():
        key, equals, meaning = line.partition(" = ")
        if equals and not line.startswith("#"):
            words[key.strip()] = [word.strip() for word in meaning.split(",")]
    version = read("package.json")["version"]
    data = json.dumps({"version": version, "icons": icons, "sections": sections, "words": {"tr": words}},
                      ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    target = HERE.parent / "assets" / "icons" / "library.bin"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(zlib.compress(data, 9))
    print(len(icons), "icons,", sum(bool(i[1]) for i in icons.values()), "filled too,", target.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main(sys.argv[1])
