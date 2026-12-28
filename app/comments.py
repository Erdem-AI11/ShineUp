"""Comments on slides, for the people who make the presentation: never shown to the audience, never printed.

A slide keeps them in page["comments"], one flat list:
    {"id", "author", "text", "at": seconds, "x", "y", "item": uid of the object it is about, "done": True}
    {"id", "to": id of the comment it answers, "author", "text", "at"}
Flat, because two people may write at the same moment: each entry travels on its own (see app.together).
"""
import re
import time
import uuid
from datetime import datetime, timezone

LONGEST, MOST = 2000, 300                    # letters in one comment, entries on one slide
FIELD = "comment:"                           # how an entry is named among a slide's settings on its way


def entries(page):
    return [one for one in page.get("comments") or [] if isinstance(one, dict) and one.get("id")]


def threads(page):
    """[(comment, [its answers]), ...]: the open ones first, each in the order they were written."""
    found = entries(page)
    roots = sorted((one for one in found if not one.get("to")), key=lambda one: (bool(one.get("done")), one.get("at") or 0, one["id"]))
    return [(root, sorted((one for one in found if one.get("to") == root["id"]), key=lambda one: (one.get("at") or 0, one["id"])))
            for root in roots]


def open_count(page):
    return sum(1 for one in entries(page) if not one.get("to") and not one.get("done"))


def tidy_text(text):
    return str(text).replace("\r\n", "\n").replace("\r", "\n").strip()[:LONGEST]


def _put(page, found):
    if found:
        page["comments"] = found
    else:
        page.pop("comments", None)


def add(page, author, text, x=0, y=0, item=None, to=None, at=None):
    """The new entry, or None when there is nothing to write or no more room. An answer opens its comment again."""
    text, found = tidy_text(text), entries(page)
    if not text or len(found) >= MOST or to and all(one["id"] != to for one in found):
        return None
    made = {"id": uuid.uuid4().hex[:16], "author": str(author)[:60], "text": text, "at": time.time() if at is None else at}
    if to:
        made["to"] = to
        found = [{key: value for key, value in one.items() if key != "done"} if one["id"] == to else one for one in found]
    else:
        made.update(x=round(x, 1), y=round(y, 1))
        if item:
            made["item"] = item
    _put(page, [*found, made])
    return made


def change(page, number, **fields):
    """Other fields for one entry; None takes a field away."""
    _put(page, [{key: value for key, value in {**one, **fields}.items() if value is not None} if one["id"] == number else one
                for one in entries(page)])


def remove(page, number):
    """Takes an entry away, a comment with its answers. Returns what was taken, for bringing it back."""
    found = entries(page)
    gone = [one for one in found if number in (one["id"], one.get("to"))]
    _put(page, [one for one in found if one not in gone])
    return gone


def bring_back(page, taken):
    known = {one["id"] for one in entries(page)}
    _put(page, entries(page) + [one for one in taken if one["id"] not in known])


# ----- people named in a comment ----------------------------------------------------------------------------
def tags(text, names=()):
    """[(start, end, name)] of every "@Name" in it: one of the known names, however many words it has, or else one word.
    An e-mail address is none."""
    found, text = [], str(text or "")
    known = sorted({name for name in names if name}, key=len, reverse=True)
    for at in re.finditer(r"(?<![\w.@])@(?=\w)", text):
        rest = text[at.end():]
        name = next((name for name in known if rest[:len(name)].casefold() == name.casefold()
                     and not rest[len(name):len(name) + 1].isalnum()), None) or re.match(r"\w+(?:[-'’]\w+)*", rest).group()
        found.append((at.start(), at.end() + len(name), name))
    return found


def people(pages):
    """Everybody who wrote in this presentation or was named in it, by the alphabet."""
    writers, named = {}, {}
    for page in pages:
        for one in entries(page):
            name = " ".join(str(one.get("author") or "").split())
            writers.setdefault(name.casefold(), name)
    for page in pages:
        for one in entries(page):
            for _start, _end, name in tags(one.get("text"), writers.values()):
                named.setdefault(name.casefold(), name)
    first = {key.split()[0] for key in writers if key}       # "@Ada" is Ada Lovelace, not one more person
    writers.update({key: name for key, name in named.items() if key not in writers and key not in first})
    writers.pop("", None)
    return sorted(writers.values(), key=str.casefold)


def names_me(entry, me, names=()):
    """Whether somebody else named `me` in it."""
    mine = " ".join(str(me or "").split()).casefold()
    if not mine or " ".join(str(entry.get("author") or "").split()).casefold() == mine:
        return False
    return any(name.casefold() in (mine, mine.split()[0]) for _start, _end, name in tags(entry.get("text"), {*names, me}))


# ----- editing together: every entry is a field of its own --------------------------------------------------
def as_fields(page):
    return {FIELD + one["id"]: one for one in entries(page)}


def gather(page, gone=()):
    """Puts entries that arrived as fields of `page` into its list, and takes those in `gone` away."""
    came = {key[len(FIELD):]: page.pop(key) for key in [key for key in page if key.startswith(FIELD)]}
    gone = {key[len(FIELD):] for key in gone if key.startswith(FIELD)}
    if came or gone:
        _put(page, [one for one in entries(page) if one["id"] not in gone and one["id"] not in came]
             + [one for one in came.values() if isinstance(one, dict)])


# ----- PowerPoint ---------------------------------------------------------------------------------------------
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
P15 = "http://schemas.microsoft.com/office/powerpoint/2012/main"
P188 = "http://schemas.microsoft.com/office/powerpoint/2018/8/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
RELATION = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
CONTENT = "application/vnd.openxmlformats-officedocument.presentationml."
UNITS = 8                                    # PowerPoint places a comment in 576ths of an inch; a slide unit is a point


def initials(name):
    words = str(name).split()
    return "".join(word[0] for word in (words[:1] + words[1:][-1:])).upper() or "?"


def write_pptx(deck, pages, corner):
    """The comments of `pages` as those of `deck` (python-pptx). This older form opens in every PowerPoint, which
    turns it into its new comments by itself. `corner(page, comment)` -> where it stands on the slide."""
    from lxml import etree
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    authors, last, number = {}, {}, 0

    def author(name):
        name = name or "Shine Up"
        last[name] = last.get(name, 0) + 1
        return authors.setdefault(name, len(authors)), last[name]

    def part(name, kind, node, owner, relation):
        blob = etree.tostring(node, xml_declaration=True, encoding="UTF-8", standalone=True)
        owner.relate_to(Part(PackURI(name), CONTENT + kind + "+xml", deck.part.package, blob), RELATION + relation)

    for slide, page in zip(deck.slides, pages):
        found = threads(page)
        if not found:
            continue
        root = etree.Element(f"{{{P}}}cmLst", nsmap={"p": P})
        for comment, answers in found:
            x, y = corner(page, comment)
            above = None
            for one in (comment, *answers):
                who, count = author(one.get("author"))
                stamp = datetime.fromtimestamp(float(one.get("at") or 0)).strftime("%Y-%m-%dT%H:%M:%S.000")
                node = etree.SubElement(root, f"{{{P}}}cm", authorId=str(who), dt=stamp, idx=str(count))
                etree.SubElement(node, f"{{{P}}}pos", x=str(round(x * UNITS)), y=str(round(y * UNITS)))
                etree.SubElement(node, f"{{{P}}}text").text = _plain_xml(one.get("text"))
                if above:
                    extra = etree.SubElement(etree.SubElement(node, f"{{{P}}}extLst"), f"{{{P}}}ext",
                                             uri="{C676402C-5697-4E1C-873F-D02D1690AC5C}")
                    info = etree.SubElement(extra, f"{{{P15}}}threadingInfo", nsmap={"p15": P15}, timeZoneBias="0")
                    etree.SubElement(info, f"{{{P15}}}parentCm", authorId=str(above[0]), idx=str(above[1]))
                else:
                    above = who, count
        number += 1
        part(f"/ppt/comments/comment{number}.xml", "comments", root, slide.part, "comments")
    if authors:
        root = etree.Element(f"{{{P}}}cmAuthorLst", nsmap={"p": P})
        for name, who in authors.items():
            etree.SubElement(root, f"{{{P}}}cmAuthor", id=str(who), name=_plain_xml(name), initials=_plain_xml(initials(name)),
                             lastIdx=str(last[name]), clrIdx=str(who))
        part("/ppt/commentAuthors.xml", "commentAuthors", root, deck.part, "commentAuthors")


def _plain_xml(text):
    return "".join(letter for letter in str(text or "") if letter in "\t\n" or ord(letter) >= 32 and ord(letter) not in (0xFFFE, 0xFFFF)
                   and not 0xD800 <= ord(letter) <= 0xDFFF)


def _parts(owner, ending):
    from lxml import etree
    parser = etree.XMLParser(resolve_entities=False, no_network=True)
    for relation in owner.part.rels.values():
        if not relation.is_external and relation.reltype.rsplit("/", 1)[-1] == ending:
            yield etree.fromstring(relation.target_part.blob, parser)


def _seconds(text, local):
    try:
        moment = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return 0
    if moment.tzinfo is None and not local:
        moment = moment.replace(tzinfo=timezone.utc)
    try:
        return max(0, moment.timestamp())
    except (OverflowError, OSError, ValueError):
        return 0


def read_authors(deck):
    names = {}
    for ending, tag in (("commentAuthors", f"{{{P}}}cmAuthor"), ("authors", f"{{{P188}}}author")):
        for root in _parts(deck, ending):
            names.update({(ending, one.get("id")): one.get("name") or "" for one in root.iter(tag)})
    return names


def read_pptx(slide, page, names, place, shapes):
    """Puts the comments of a PowerPoint slide on `page`. `place(x, y)` turns a point in PowerPoint's own units into
    ours; `shapes`: {shape id: our object}."""
    for root in _parts(slide, "comments"):
        if root.tag == f"{{{P}}}cmLst":
            known = {}
            for node in root.iter(f"{{{P}}}cm"):
                spot, words = node.find(f"{{{P}}}pos"), node.find(f"{{{P}}}text")
                above = node.find(f".//{{{P15}}}parentCm")
                to = known.get((above.get("authorId"), above.get("idx"))) if above is not None else None
                x, y = place(_whole(spot, "x") * 914400 / 576, _whole(spot, "y") * 914400 / 576)
                made = add(page, names.get(("commentAuthors", node.get("authorId")), ""), words.text or "" if words is not None else "",
                           x, y, to=to, at=_seconds(node.get("dt"), True))
                if made:
                    known[node.get("authorId"), node.get("idx")] = to or made["id"]
        for node in root.iter(f"{{{P188}}}cm"):
            spot, item = node.find(f"{{{P188}}}pos"), None
            for mark in node.iter():
                if isinstance(mark.tag, str) and mark.tag.rsplit("}", 1)[-1] in ("spMk", "picMk", "graphicFrameMk", "cxnSpMk", "grpSpMk"):
                    item = shapes.get(mark.get("id")) or item
            x, y = place(_whole(spot, "x"), _whole(spot, "y"))
            if item is not None:
                item.setdefault("uid", uuid.uuid4().hex[:16])
                x, y = item["x"] + item["w"], item["y"]
            made = add(page, names.get(("authors", node.get("authorId")), ""), _words(node), x, y, item["uid"] if item is not None else None,
                       at=_seconds(node.get("created"), False))
            if not made:
                continue
            for answer in node.iterfind(f"{{{P188}}}replyLst/{{{P188}}}reply"):
                add(page, names.get(("authors", answer.get("authorId")), ""), _words(answer), to=made["id"],
                    at=_seconds(answer.get("created"), False))
            if node.get("status") in ("resolved", "closed"):
                change(page, made["id"], done=True)


def _whole(node, key):
    try:
        return int(node.get(key, "0"))
    except (AttributeError, ValueError):
        return 0


def _words(node):
    body = node.find(f"{{{P188}}}txBody")
    if body is None:
        return ""
    return "\n".join("".join(one.text or "" if one.tag == f"{{{A}}}t" else "\n" if one.tag == f"{{{A}}}br" else ""
                             for one in line.iter()) for line in body.iterfind(f"{{{A}}}p"))
