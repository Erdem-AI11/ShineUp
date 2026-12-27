"""The colours of program code: which part of a text is a comment, a word of the language, a number ...

`parts(text, language)` gives (start, end, kind) for what is coloured; the rest is plain. The text is only
read, never run. Every pattern moves forward one character at a time at worst, so a long file stays quick."""
import re
from functools import lru_cache

LANGUAGES = {
    "python": "Python", "html": "HTML", "css": "CSS", "javascript": "JavaScript", "typescript": "TypeScript", "java": "Java",
    "c": "C", "cpp": "C++", "csharp": "C#", "php": "PHP", "sql": "SQL", "json": "JSON", "go": "Go", "rust": "Rust",
    "kotlin": "Kotlin", "swift": "Swift", "dart": "Dart", "ruby": "Ruby", "lua": "Lua", "r": "R", "shell": "Shell",
    "powershell": "PowerShell", "yaml": "YAML", "text": "Plain text",
}
SUFFIXES = {
    ".py": "python", ".pyw": "python", ".html": "html", ".htm": "html", ".xml": "html", ".vue": "html", ".svelte": "html",
    ".xaml": "html", ".css": "css", ".scss": "css", ".less": "css", ".js": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".jsx": "javascript", ".ts": "typescript", ".tsx": "typescript", ".java": "java", ".c": "c",
    ".h": "c", ".ino": "cpp", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp", ".cs": "csharp",
    ".php": "php", ".sql": "sql", ".json": "json", ".go": "go", ".rs": "rust", ".kt": "kotlin", ".kts": "kotlin",
    ".swift": "swift", ".dart": "dart", ".rb": "ruby", ".lua": "lua", ".r": "r", ".sh": "shell", ".bash": "shell",
    ".bat": "shell", ".cmd": "shell", ".ps1": "powershell", ".yaml": "yaml", ".yml": "yaml", ".toml": "yaml",
    ".ini": "yaml", ".txt": "text", ".md": "text", ".log": "text",
}
OTHER_NAMES = {"py": "python", "js": "javascript", "ts": "typescript", "c++": "cpp", "c#": "csharp", "cs": "csharp", "bash": "shell",
               "sh": "shell", "golang": "go", "yml": "yaml", "xml": "html", "txt": "text"}

_C = "break case continue default do else for goto if return sizeof switch while const static struct enum typedef union extern volatile void"
_OO = ("abstract break case catch class const continue default do else enum extends final finally for if implements import "
       "instanceof interface new package private protected public return static super switch this throw throws try void while "
       "null true false")
_JS = ("async await break case catch class const continue debugger default delete do else export extends finally for from function "
       "get if import in instanceof let new null of return set static super switch this throw true false try typeof undefined "
       "var void while with yield")
WORDS = {
    "python": "and as assert async await break class continue def del elif else except False finally for from global if import in is "
              "lambda match case None nonlocal not or pass raise return True try while with yield",
    "javascript": _JS,
    "typescript": _JS + " abstract any as boolean declare enum implements interface keyof namespace never number private protected "
                        "public readonly string type unknown",
    "java": _OO + " boolean byte char double float int long short record var",
    "c": _C + " char double float int long short signed unsigned bool true false NULL",
    "cpp": _C + " char double float int long short signed unsigned bool true false auto catch class constexpr delete explicit friend "
                "inline namespace new noexcept nullptr operator override private protected public template this throw try typename "
                "using virtual",
    "csharp": _OO + " as async await base bool byte char decimal double event float foreach get in int internal is lock long "
                    "namespace object out override params readonly ref sealed set string struct using value var virtual yield",
    "php": "abstract and array as break case catch class clone const continue declare default do echo else elseif extends final "
           "finally fn for foreach function global if implements include instanceof interface isset match namespace new null or "
           "print private protected public require require_once return static switch throw trait true false try use var while",
    "sql": "add all alter and as asc between by case check column constraint create cross database default delete desc distinct drop "
           "else end exists foreign from full group having in index inner insert into is join key left like limit not null offset on "
           "or order outer primary references right select set table then union unique update values view when where with",
    "json": "true false null",
    "go": "break case chan const continue default defer else fallthrough for func go goto if import interface map package range "
          "return select struct switch type var nil true false",
    "rust": "as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub "
            "ref return self Self static struct super trait true type unsafe use where while",
    "kotlin": "as break class companion continue data do else false for fun if import in interface internal is null object open "
              "override package private protected public return sealed super suspend this throw true try typealias val var when while",
    "swift": "as async await break case catch class continue default defer do else enum extension false for func guard if import in "
             "init inout is let nil private protocol public return self static struct super switch throw throws true try var where while",
    "dart": _OO + " as async await bool double dynamic factory final int late required String var with yield",
    "ruby": "alias and begin break case class def do else elsif end ensure false for if in module next nil not or redo rescue retry "
            "return self super then true undef unless until when while yield",
    "lua": "and break do else elseif end false for function goto if in local nil not or repeat return then true until while",
    "r": "break else FALSE for function if in Inf NA next NULL repeat return TRUE while",
    "shell": "case do done elif else esac exit export fi for function if in local return then until while echo set",
    "powershell": "begin break catch class continue do else elseif end exit filter finally for foreach function if in param process "
                  "return switch throw try until while",
    "yaml": "true false null yes no on off",
}
HASH = {"python", "ruby", "r", "shell", "powershell", "yaml", "php"}
SLASHES = {"javascript", "typescript", "java", "c", "cpp", "csharp", "php", "go", "rust", "kotlin", "swift", "dart"}


@lru_cache(maxsize=None)
def _pattern(language):
    parts = []
    if language in SLASHES or language == "css":
        parts.append(r"(?P<comment>/\*[^*]*(?:\*(?!/)[^*]*)*(?:\*/)?" + (r"|//[^\n]*" if language != "css" else "")
                     + (r"|\#[^\n]*" if language == "php" else "") + ")")
    elif language in HASH:
        parts.append(r"(?P<comment>(?<![\w$&{])\#[^\n]*)")
    elif language in ("sql", "lua"):
        parts.append(r"(?P<comment>--[^\n]*)")
    if language == "python":
        parts.append(r"(?P<string>[rbfuRBFU]{0,2}(?:'''[^']*(?:'(?!'')[^']*)*(?:''')?|" + r'"""[^"]*(?:"(?!"")[^"]*)*(?:""")?|'
                     + r"'(?:\\.|[^'\\\n])*'?|" + r'"(?:\\.|[^"\\\n])*"?))')
    elif language == "json":
        parts.append(r'(?P<attr>"(?:\\.|[^"\\\n])*"(?=\s{0,9}:))|(?P<string>"(?:\\.|[^"\\\n])*"?)')
    else:
        marks = [r"""'(?:\\.|[^'\\\n])*'?""", r'"(?:\\.|[^"\\\n])*"?']
        if language in ("rust", "swift"):                    # 'a is a lifetime there
            marks[0] = r"'(?:\\.|[^'\\\n])'"
        if language in ("javascript", "typescript", "go", "shell"):
            marks.append(r"`(?:\\.|[^`\\])*`?")
        parts.append("(?P<string>" + "|".join(marks) + ")")
    if language in ("c", "cpp", "csharp"):
        parts.append(r"(?P<attr>(?m:^)[ \t]{0,40}\#[ \t]{0,9}\w+)")
    if language in ("python", "java", "kotlin", "swift", "dart", "typescript"):
        parts.append(r"(?P<attr>@[A-Za-z_][\w.]*)")
    if language == "css":
        parts.append(r"(?P<number>\#[0-9A-Fa-f]{3,8}\b|(?<![\w-])-?\d[\d.]*(?:%|[a-z]{1,4})?)|(?P<keyword>@[\w-]+)"
                     r"|(?P<attr>(?<![\w-])[a-z-]+(?=\s{0,9}:(?![:\w])))|(?P<call>[.\#][A-Za-z_][\w-]*)")
        return re.compile("|".join(parts))
    if language in ("php", "shell", "powershell"):
        parts.append(r"(?P<attr>\$\{?\w+\}?)")
    if language == "yaml":
        parts.append(r"(?P<attr>(?m:^)[ \t]{0,200}(?:-[ \t]+)?[\w.-]+(?=[ \t]{0,9}[:=])|(?m:^)\[[^\]\n]*\])")
    parts.append(r"(?P<number>\b\d[\w.]*)|(?P<call>[^\W\d]\w*(?=\())|(?P<word>[^\W\d]\w*)")
    return re.compile("|".join(parts))


_MARKUP = re.compile(r"(?P<comment><!--[^-]*(?:-(?!->)[^-]*)*(?:-->)?)|(?P<tag></?[A-Za-z][\w:.-]*|/?>)|(?P<keyword><![^>\n]*>?|<\?[^>\n]*>?)"
                     r"|(?P<entity>&\#?\w{1,30};)")
_INSIDE = re.compile(r"""(?P<string>"[^"]*"?|'[^']*'?)|(?P<attr>[^\s"'<>/=]+)|(?P<end>/?>)|(?P<open><)""")
_LOWER = {"python", "javascript", "typescript", "java", "cpp", "csharp", "rust", "kotlin", "swift", "dart", "go", "ruby", "php"}


def _script(text, language, first, last, out):
    words = _words(language)
    fold = language == "sql"
    for found in _pattern(language).finditer(text, first, last):
        kind = found.lastgroup
        if kind in ("word", "call"):
            word = found.group()
            if (word.lower() if fold else word) in words:
                kind = "keyword"
            elif kind == "word":
                if language not in _LOWER or not word[0].isupper():
                    continue
                kind = "type"
        if found.end() > found.start():
            out.append((found.start(), found.end(), kind))


@lru_cache(maxsize=None)
def _words(language):
    return frozenset(WORDS.get(language, "").split())


def _markup(text, out):
    at, size = 0, len(text)
    while at < size:
        found = _MARKUP.search(text, at)
        if found is None:
            return
        kind, at = found.lastgroup, found.end()
        out.append((found.start(), at, "number" if kind == "entity" else kind))
        if kind != "tag" or found.group().endswith(">"):
            continue
        name = found.group().lower()
        while True:                                          # what stands inside the tag
            inside = _INSIDE.search(text, at)
            if inside is None:
                return
            if inside.lastgroup == "open":
                at = inside.start()
                break
            at = inside.end()
            out.append((inside.start(), at, "tag" if inside.lastgroup == "end" else inside.lastgroup))
            if inside.lastgroup == "end":
                break
        if name in ("<script", "<style") and text[at - 2:at] != "/>":
            close = re.compile("</" + name[1:], re.I).search(text, at)
            stop = close.start() if close else size
            _script(text, "javascript" if name == "<script" else "css", at, stop, out)
            at = stop


@lru_cache(maxsize=64)
def parts(text, language):
    """((start, end, kind), ...) in order; kind is comment, string, number, keyword, call, type, tag or attr."""
    out = []
    if language == "html":
        _markup(text, out)
    elif language in WORDS or language == "css":
        _script(text, language, 0, len(text), out)
    return tuple(out)


def language_of(name):
    """The language a word or a file's name stands for, or None."""
    word = str(name).strip().lower()
    word = OTHER_NAMES.get(word, word)
    if word in LANGUAGES:
        return word
    dot = word.rfind(".")
    return SUFFIXES.get(word[dot:]) if dot >= 0 else None


MAX_BYTES = 200_000


def read_code(path, most=MAX_BYTES):
    """A file as text, or None when it is too large or not text. It is only read."""
    try:
        with open(path, "rb") as file:
            data = file.read(most + 1)
    except OSError:
        return None
    if len(data) > most:
        return None
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = data.decode("utf-16", "replace")
    elif b"\0" in data:
        return None
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1254", "replace")
    return clean(text)


def clean(text):
    text = str(text).replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n").replace("\u2028", "\n").expandtabs(4)
    return "".join(c for c in text if c == "\n" or c >= " ").rstrip()
