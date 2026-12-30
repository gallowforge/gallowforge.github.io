#!/usr/bin/env python3
"""Build the Writing pages of gallowforge.dev from the Markdown beside them.

    python3 tools/build_writing.py                  rebuild every page from writing/ in this repository
    python3 tools/build_writing.py SLUG [SLUG ...]  first bring those articles in, then rebuild
    python3 tools/build_writing.py --source DIR SLUG

An article is a folder: article.md, meta.json and figure-N-dark.png / figure-N-light.png.
Bringing one in copies article.md and meta.json as they are and converts the figures to WebP.
Nothing else in the folder is copied. From then on the copy in writing/SLUG/ is the source.

What a run writes:

    writing/SLUG/index.html   one page per article
    writing/index.html        the list of articles
    writing/articles.json     the same list as data, in the order it is shown
    index.html                only the lines between the two "writing:" comments

The pages take their header, footer, icons, stylesheet and theme script from index.html, so they
cannot drift from the home page. A run that has nothing to change writes nothing.

The Markdown is a small subset: a title, an italic first paragraph, headings, paragraphs, bullet
and numbered lists, fenced code, links, inline code, bold, italics and images written as
![alt](figure-1). Anything else stops the run and names the line.

Python standard library only. Bringing an article in also needs ImageMagick (magick) or cwebp.
"""

import argparse
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WRITING = ROOT / "writing"
HOME = ROOT / "index.html"
DEFAULT_SOURCE = ROOT.parent / "writing"

START = "<!-- writing:start"
END = "<!-- writing:end -->"
START_LINE = "<!-- writing:start (this list is written by tools/build_writing.py) -->"

REPO = "https://github.com/gallowforge/"   # a tool's source is REPO + the "tool" of its article
WORDS_PER_MINUTE = 200                     # slower than plain prose: the sessions are read too
HOME_LIMIT = 4                             # the home page lists this many; the rest are on /writing/
CARD = (1200, 630)                         # the picture shown when an article is shared
CODE_COLUMNS = 80                          # a code block with a longer line is given the wide column
SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")

ARROW_OUT = '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 11 11 5M6 5h5v5"/></svg>'
ARROW_ON = '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4"/></svg>'
ARROW_BACK = '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M13 8H3M7 4 3 8l4 4"/></svg>'


class Stop(Exception):
    """A problem the run cannot work around. The message says where."""


def esc(text):
    return html.escape(text, quote=False)


def attr(text):
    return html.escape(text, quote=True)


# ---------------------------------------------------------------- Markdown

PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


class Markdown:
    """Turns one article into blocks. Every error names the file and the line."""

    def __init__(self, path, text):
        self.path = path
        self.lines = text.replace("\r\n", "\n").split("\n")
        self.title = None        # the Markdown of the first line, without the "# "
        self.lede = None         # the italic first paragraph, without its asterisks
        self.blocks = []         # (kind, line number, data)
        self.parse()

    def stop(self, number, message):
        raise Stop(f"{self.path}:{number}: {message}")

    # ---- blocks

    def parse(self):
        lines, n, i = self.lines, len(self.lines), 0
        while i < n and not lines[i].strip():
            i += 1
        if i == n or not lines[i].startswith("# "):
            self.stop(i + 1, "the first line must be the title, written as '# Title'")
        self.title = lines[i][2:].strip()
        i += 1

        while i < n:
            line = lines[i]
            number = i + 1
            if not line.strip():
                i += 1
                continue
            if "\t" in line:
                self.stop(number, "a tab outside a code block is not handled")

            fence = re.match(r"(`{3,}|~{3,})(.*)$", line)
            if fence:
                if fence.group(1) != "```":
                    self.stop(number, "only ``` fences are handled")
                language = fence.group(2).strip()
                if not re.fullmatch(r"[A-Za-z0-9_+-]*", language):
                    self.stop(number, f"this code fence is not handled: {line!r}")
                body, j = [], i + 1
                while j < n and lines[j].rstrip() != "```":
                    body.append(lines[j])
                    j += 1
                if j == n:
                    self.stop(number, "this code block is never closed")
                self.blocks.append(("code", number, (language, body)))
                i = j + 1
                continue

            heading = re.match(r"(#{1,6}) +(.*?)\s*$", line)
            if heading:
                level = len(heading.group(1))
                if level == 1:
                    self.stop(number, "a second '# ' title; sections start with '## '")
                if level > 3:
                    self.stop(number, "headings below '###' are not handled")
                self.blocks.append((f"h{level}", number, heading.group(2)))
                i += 1
                continue
            if line.startswith("#"):
                self.stop(number, "a line that starts with # but is not a heading")

            if line.startswith("!["):
                image = re.fullmatch(r"!\[(.*)\]\(([^()\s]*)\)\s*", line)
                if not image:
                    self.stop(number, "an image must be alone on its line, as ![alt](figure-1)")
                if not re.fullmatch(r"figure-[1-9][0-9]*", image.group(2)):
                    self.stop(number, f"an image must point at figure-N, not {image.group(2)!r}")
                if not image.group(1).strip():
                    self.stop(number, "an image needs alt text")
                before, after = lines[i - 1], lines[i + 1] if i + 1 < n else ""
                if before.strip() or after.strip():
                    self.stop(number, "an image needs an empty line before and after it")
                self.blocks.append(("figure", number, (image.group(2), image.group(1).strip())))
                i += 1
                continue

            if re.match(r"(?:- |[0-9]+\. )", line):
                i = self.read_list(i)
                continue

            if line[0] == ">":
                self.stop(number, "block quotes are not handled")
            if line[0] == "|":
                self.stop(number, "tables are not handled")
            if line[0] == "<":
                self.stop(number, "raw HTML is not handled")
            if re.match(r"[*+] ", line):
                self.stop(number, "write a bullet as '- '")
            if re.fullmatch(r"\s*(?:-{3,}|\*{3,}|_{3,}|={3,})\s*", line):
                self.stop(number, "rules and underlined headings are not handled")
            if re.match(r"\[[^\]]+\]:\s", line):
                self.stop(number, "footnotes and reference links are not handled")
            if line[0] == " ":
                self.stop(number, "an indented line outside a list or a code block is not handled")

            # A paragraph: every line up to an empty one.
            parts, j = [], i
            while j < n and lines[j].strip():
                current = lines[j]
                if j > i and (re.match(r"(?:```|~~~|#{1,6} |- |[0-9]+\. |>|\||!\[)", current)
                              or re.fullmatch(r"\s*(?:-{3,}|={3,})\s*", current)):
                    self.stop(j + 1, "this needs an empty line before it")
                if current.endswith("  ") or current.endswith("\\"):
                    self.stop(j + 1, "a forced line break is not handled")
                parts.append(current.strip())
                j += 1
            text = " ".join(parts)
            if self.lede is None and not self.blocks:
                whole = re.fullmatch(r"\*([^*].*[^*\s])\*", text)
                if whole and "*" not in re.sub(r"`[^`]*`", "", whole.group(1)):
                    self.lede = (number, whole.group(1))
                    i = j
                    continue
            self.blocks.append(("p", number, text))
            i = j

        previous = 1
        for kind, number, _ in self.blocks:
            if kind in ("h2", "h3"):
                level = int(kind[1])
                if level > previous + 1:
                    self.stop(number, "this heading skips a level")
                previous = level

    def read_list(self, i):
        lines, n = self.lines, len(self.lines)
        ordered = lines[i][0] != "-"
        marker = re.compile(r"([0-9]+)\. (.*)$" if ordered else r"(-) (.*)$")
        other = re.compile(r"- " if ordered else r"[0-9]+\. ")
        first, items = i + 1, []
        while i < n:
            line = lines[i]
            found = marker.match(line)
            if found:
                if ordered and int(found.group(1)) != len(items) + 1:
                    self.stop(i + 1, f"a numbered list counts 1, 2, 3; this item should be {len(items) + 1}")
                items.append((i + 1, found.group(2).strip()))
                i += 1
            elif line.strip() and line.startswith("  ") and items:
                if re.match(r"\s+(?:- |[0-9]+\. |```|>)", line):
                    self.stop(i + 1, "a list inside a list is not handled")
                number, text = items[-1]
                items[-1] = (number, text + " " + line.strip())
                i += 1
            elif not line.strip() and i + 1 < n and marker.match(lines[i + 1]):
                i += 1
            elif other.match(line):
                self.stop(i + 1, "bullets and numbers are mixed in one list")
            else:
                break
        self.blocks.append(("ol" if ordered else "ul", first, items))
        return i

    # ---- text inside a block

    def closer(self, text, start, token, number):
        """Where `token` next appears from `start`, skipping code spans and escaped characters."""
        i, n = start, len(text)
        while i < n:
            if text[i] == "\\" and i + 1 < n:
                i += 2
            elif text[i] == "`":
                run = len(text) - len(text[i:].lstrip("`")) - i
                end = self.code_end(text, i + run, run)
                if end < 0:
                    self.stop(number, "a code span is opened with ` and never closed")
                i = end + run
            elif text.startswith(token, i):
                return i
            else:
                i += 1
        return -1

    @staticmethod
    def code_end(text, start, run):
        """Where the run of exactly `run` backticks that closes a code span starts, or -1."""
        for found in re.finditer(r"`+", text[start:]):
            if len(found.group()) == run:
                return start + found.start()
        return -1

    def inline(self, text, number, links=True):
        out, i, n = [], 0, len(text)
        while i < n:
            c = text[i]
            before = text[i - 1] if i else " "
            if c == "\\" and i + 1 < n and text[i + 1] in PUNCTUATION:
                out.append(esc(text[i + 1]))
                i += 2
            elif c == "`":
                run = len(text) - len(text[i:].lstrip("`")) - i
                end = self.code_end(text, i + run, run)
                if end < 0:
                    self.stop(number, "a code span is opened with ` and never closed")
                code = text[i + run:end]
                if len(code) > 2 and code[0] == " " == code[-1] and code.strip():
                    code = code[1:-1]
                out.append(f"<code>{esc(code)}</code>")
                i = end + run
            elif c == "!" and text.startswith("![", i):
                self.stop(number, "an image must be alone on its line")
            elif c == "[":
                close = self.bracket(text, i, number)
                if close < 0 or not text.startswith("(", close + 1):
                    if text.startswith("[^", i) or (close > 0 and text.startswith("[", close + 1)):
                        self.stop(number, "footnotes and reference links are not handled")
                    out.append("[")
                    i += 1
                    continue
                if not links:
                    self.stop(number, "a link inside a link")
                end = text.find(")", close + 2)
                url = text[close + 2:end] if end > 0 else ""
                if not re.fullmatch(r"(?:https?://|mailto:|/|#)[^\s()<>\"]+", url):
                    self.stop(number, f"this link is not handled: {text[i:(end if end > 0 else n) + 1]!r}")
                label = self.inline(text[i + 1:close], number, links=False)
                if not re.sub(r"<[^>]+>", "", label).strip():
                    self.stop(number, "a link with no text")
                out.append(f'<a href="{attr(url)}">{label}</a>')
                i = end + 1
            elif c == "*" and re.match(r"\*+(?:\s|$)", text[i:]):
                run = len(re.match(r"\*+", text[i:]).group())      # asterisks with a space after them are just asterisks
                out.append("*" * run)
                i += run
            elif c == "*":
                token = "**" if text.startswith("**", i) else "*"
                if text.startswith("***", i):
                    self.stop(number, "*** is not handled")
                end = self.closer(text, i + len(token), token, number)
                inner = text[i + len(token):end] if end > 0 else ""
                if end < 0 or not inner or inner[0] == " " or inner[-1] == " ":
                    self.stop(number, f"a {token} with no partner; write \\* for a plain asterisk")
                tag = "strong" if token == "**" else "em"
                out.append(f"<{tag}>{self.inline(inner, number, links)}</{tag}>")
                i = end + len(token)
            elif c == "_" and not before.isalnum() and i + 1 < n and not text[i + 1].isspace():
                end = text.find("_", i + 1)
                if end > 0 and (end + 1 == n or not text[end + 1].isalnum()):
                    self.stop(number, "emphasis with _ is not handled; use *")
                out.append("_")
                i += 1
            elif c == "<" and i + 1 < n and (text[i + 1].isalpha() or text[i + 1] in "/!?"):
                self.stop(number, "raw HTML or an address in <angle brackets> is not handled")
            elif c == "&" and re.match(r"&(?:#[0-9]+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);", text[i:]):
                self.stop(number, "an HTML entity is not handled; write the character itself")
            elif c == "~" and text.startswith("~~", i):
                self.stop(number, "strikethrough is not handled")
            elif c == "h" and not before.isalnum() and re.match(r"https?://", text[i:]):
                self.stop(number, "a bare address; write it as [text](address)")
            else:
                out.append(esc(c))
                i += 1
        return "".join(out)

    def bracket(self, text, start, number):
        """The ] that closes the [ at `start`, or -1."""
        depth, i, n = 0, start, len(text)
        while i < n:
            if text[i] == "\\" and i + 1 < n:
                i += 2
                continue
            if text[i] == "`":
                run = len(text) - len(text[i:].lstrip("`")) - i
                end = self.code_end(text, i + run, run)
                if end < 0:
                    self.stop(number, "a code span is opened with ` and never closed")
                i = end + run
                continue
            if text[i] == "[":
                depth += 1
            elif text[i] == "]":
                depth -= 1
                if depth == 0:
                    return i
            i += 1
        return -1


def plain(markup):
    """The words of a piece of HTML, without its tags."""
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def count_words(text):
    return sum(1 for word in text.split() if any(ch.isalnum() for ch in word))


def anchor(text, used):
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"
    name, k = base, 2
    while name in used:
        name, k = f"{base}-{k}", k + 1
    used.add(name)
    return name


def render_code(language, lines, where):
    """A code block in the manner of the home page's terminal sessions. The text is never changed."""
    out, command = [], False
    for line in lines:
        if language == "console" and (line.startswith("$ ") or line == "$"):
            out.append('<span class="p">$</span>' + (f' <span class="c">{esc(line[2:])}</span>' if len(line) > 1 else ""))
            command = True
        elif language == "console" and command and (line.startswith("> ") or line == ">"):
            # a command that runs on: the shell's own continuation prompt
            out.append('<span class="p">&gt;</span>' + (f' <span class="c">{esc(line[2:])}</span>' if len(line) > 1 else ""))
        elif line == "[...]":
            out.append('<span class="x">[...]</span>')
            command = False
        elif language in ("bash", "sh", "shell") and line.strip():
            out.append(f'<span class="c">{esc(line)}</span>')
        else:
            out.append(esc(line))
            command = False
    markup = "\n".join(out)
    if plain(markup) != "\n".join(lines):
        raise Stop(f"{where}: this code block would not come out as written")
    wide = " term--wide" if max((len(line) for line in lines), default=0) > CODE_COLUMNS else ""
    return f'<pre class="term{wide}" tabindex="0"><code>{markup}</code></pre>'


# ---------------------------------------------------------------- an article

class Article:
    """One article, read and rendered. With draft=True the folder is one that is still being
    written: everything is checked the same way, and the figures are looked for as PNG."""

    def __init__(self, folder, draft=False):
        self.folder = folder
        self.draft = draft
        self.slug = folder.name
        self.meta = read_meta(folder / "meta.json")
        source = folder / "article.md"
        try:
            self.md = Markdown(rel(source), source.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as error:
            raise Stop(f"{rel(source)}: {error}")
        md = self.md

        self.title = self.meta["title"]
        self.title_html = md.inline(md.title, 1)
        if plain(self.title_html) != self.title:
            raise Stop(f"{rel(source)}:1: the title here and the title in meta.json are not the same")
        self.description = self.meta["description"]
        self.tool = self.meta["tool"]
        self.tags = self.meta["tags"]
        self.lede_html = md.inline(md.lede[1], md.lede[0]) if md.lede else ""

        used, body, text = set(), [], [plain(self.lede_html)]
        self.figures = []
        for kind, number, data in md.blocks:
            if kind in ("h2", "h3"):
                inner = md.inline(data, number)
                body.append(f'<{kind} id="{anchor(plain(inner), used)}">{inner}</{kind}>')
                text.append(plain(inner))
            elif kind == "p":
                inner = md.inline(data, number)
                body.append(f"<p>{inner}</p>")
                text.append(plain(inner))
            elif kind in ("ul", "ol"):
                items = [md.inline(item, line) for line, item in data]
                body.append(f"<{kind}>\n" + "\n".join(f"  <li>{item}</li>" for item in items) + f"\n</{kind}>")
                text.extend(plain(item) for item in items)
            elif kind == "code":
                body.append(render_code(data[0], data[1], f"{md.path}:{number}"))
            elif kind == "figure":
                body.append(self.figure(data[0], data[1], number))
        self.body = "\n".join(body)
        # The words a reader reads as prose: the standfirst, headings, paragraphs and lists.
        # Code blocks, image descriptions and the title are not counted.
        self.words = count_words(" ".join(text))
        self.minutes = max(1, math.ceil(self.words / WORDS_PER_MINUTE))

    def figure(self, name, alt, number):
        sides = []
        for theme, cls in (("light", "lt"), ("dark", "dk")):
            file = self.folder / f"{name}-{theme}.{'png' if self.draft else 'webp'}"
            if not file.is_file():
                raise Stop(f"{self.md.path}:{number}: {rel(file)} is missing")
            if self.draft:
                continue
            width, height = webp_size(file)
            sides.append(f'<a class="{cls}" href="{file.name}"><img src="{file.name}" alt="{attr(alt)}" '
                         f'width="{width}" height="{height}" loading="lazy"></a>')
        self.figures.append((name, alt))
        return '<figure class="fig">\n  <div class="fig-in">' + "".join(sides) + "</div>\n</figure>"


def read_meta(path):
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Stop(f"{rel(path)}: {error}")
    if not isinstance(meta, dict):
        raise Stop(f"{rel(path)}: must be one object with title, description, tool and tags")
    for key in ("title", "description", "tool"):
        if not isinstance(meta.get(key), str) or not meta[key].strip() or meta[key] != meta[key].strip():
            raise Stop(f"{rel(path)}: \"{key}\" must be a line of text")
    if not re.fullmatch(r"[A-Za-z0-9._-]+", meta["tool"]):
        raise Stop(f"{rel(path)}: \"tool\" must be the name of the tool's repository")
    tags = meta.get("tags")
    if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() for tag in tags):
        raise Stop(f"{rel(path)}: \"tags\" must be a list of words")
    return meta


def rel(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def webp_size(path):
    with open(path, "rb") as file:
        head = file.read(30)
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if kind == b"VP8L":
            bits = int.from_bytes(head[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if kind == b"VP8 ":
            return int.from_bytes(head[26:28], "little") & 0x3FFF, int.from_bytes(head[28:30], "little") & 0x3FFF
    raise Stop(f"{rel(path)}: not a WebP image this script can measure")


# ---------------------------------------------------------------- bringing an article in

def run(*command):
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise Stop(f"{command[0]} failed: {done.stderr.strip() or done.stdout.strip()}")


def to_webp(png, target, work):
    """Lossless and lossy are both tried and the smaller file is kept. A flat capture or a diagram
    is smaller lossless, and exact; a picture with gradients is smaller at quality 90."""
    exact, lossy = work / "exact.webp", work / "lossy.webp"
    if shutil.which("magick"):
        run("magick", str(png), "-strip", "-define", "webp:lossless=true", "-define", "webp:method=6", str(exact))
        run("magick", str(png), "-strip", "-quality", "90", "-define", "webp:method=6",
            "-define", "webp:alpha-quality=100", str(lossy))
    elif shutil.which("cwebp"):
        run("cwebp", "-quiet", "-lossless", "-m", "6", str(png), "-o", str(exact))
        run("cwebp", "-quiet", "-q", "90", "-m", "6", "-alpha_q", "100", str(png), "-o", str(lossy))
    else:
        raise Stop("converting figures needs ImageMagick (magick) or cwebp")
    best = exact if exact.stat().st_size <= lossy.stat().st_size else lossy
    return put(target, best.read_bytes())


def to_card(png, target, work):
    """The picture a link to the article shows when it is shared: 1200 by 630, the dark figure set
    on the site's dark ground and running off the bottom edge. A JPEG, which every reader of
    these tags accepts."""
    if not shutil.which("magick"):
        return False
    card = work / "card.jpg"
    run("magick", "-size", "%dx%d" % CARD, "xc:#07090c",
        "(", str(png), "-resize", "1080x", ")", "-gravity", "North", "-geometry", "+0+56", "-composite",
        "-alpha", "off", "-strip", "-sampling-factor", "4:4:4", "-quality", "88", str(card))
    return put(target, card.read_bytes())


def bring_in(source, slug, log):
    if not SLUG.match(slug):
        raise Stop(f"{slug!r} is not an article name: lower-case words joined by hyphens")
    folder = source / slug
    if not (folder / "article.md").is_file() or not (folder / "meta.json").is_file():
        raise Stop(f"{folder}: article.md and meta.json must both be there")
    # The whole article is read and rendered where it is before anything is copied,
    # so one that cannot be built never reaches the repository.
    names = sorted({name for name, _ in Article(folder, draft=True).figures})

    target = WRITING / slug
    target.mkdir(parents=True, exist_ok=True)
    for name in ("article.md", "meta.json"):
        log(target / name, put(target / name, (folder / name).read_bytes()))
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        for name in names:
            for theme in ("dark", "light"):
                image = target / f"{name}-{theme}.webp"
                log(image, to_webp(folder / f"{name}-{theme}.png", image, work))
        if "figure-1" in names:
            log(target / "og.jpg", to_card(folder / "figure-1-dark.png", target / "og.jpg", work))
    # A picture the article no longer shows does not stay behind.
    keep = {f"{name}-{theme}.webp" for name in names for theme in ("dark", "light")} | ({"og.jpg"} if "figure-1" in names else set())
    for old in sorted(target.glob("figure-*.webp")) + sorted(target.glob("og.*")):
        if old.name not in keep:
            old.unlink()
            log(old, True)


def put(path, data):
    """Write a file only if that changes it. Says whether it did."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    try:
        if path.read_bytes() == data:
            return False
    except FileNotFoundError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)
    return True


# ---------------------------------------------------------------- what the home page gives

class Site:
    """Everything the pages share with the home page, read from index.html as it is now."""

    def __init__(self, text):
        self.text = text
        head = self.one(r"<head>(.*?)</head>", text, "the <head>")
        self.url = self.one(r'<link rel="canonical" href="([^"]+)"', head, "the canonical address").rstrip("/")
        self.author = self.one(r'<meta name="author" content="([^"]+)"', head, "the author")
        self.card = self.one(r'<meta property="og:image" content="([^"]+)"', head, "og:image")
        self.card_alt = self.one(r'<meta property="og:image:alt" content="([^"]+)"', head, "og:image:alt")

        tags = re.findall(r"<script\b[^>]*>.*?</script>|<noscript>.*?</noscript>|<meta\b[^>]*>|<link\b[^>]*>", head, re.S)
        early, late = [], []
        for tag in tags:
            if "assets/home.css" in tag:
                continue                              # the front page's own stylesheet
            if re.match(r"<script(?![^>]*\b(?:type|src)=)", tag) or re.match(r'<meta name="(?:color-scheme|theme-color)"', tag):
                early.append(tag)                     # the forward from the old host, the theme before first paint
            elif re.match(r'<link rel="(?:icon|apple-touch-icon|manifest|preload|stylesheet)"|<link rel="alternate" type="application/atom\+xml"', tag) or tag.startswith("<noscript>"):
                late.append(self.rooted(tag))
        if not any("stylesheet" in tag for tag in late):
            raise Stop("index.html: the stylesheet link was not found")
        self.head_early, self.head_late = "\n".join(early), "\n".join(late)

        self.skip = self.one(r'(<a class="skip"[^>]*>.*?</a>)', text, "the skip link")
        self.header = self.one(r'(<header class="top">.*?</header>)', text, "the header")
        self.footer = self.one(r'(<footer class="foot">.*?</footer>)', text, "the footer")
        self.script = self.rooted(self.one(r'(<script src="[^"]*main\.js[^"]*"[^>]*></script>)', text, "the script"))
        self.name = plain(self.one(r'<span class="brand-name">(.*?)</span>', self.header, "the name in the header"))

        section = self.one(r'<section[^>]*\bid="writing"[^>]*>(.*?)</section>', text, "the Writing section")
        self.label = self.one(r'<span class="sect-no">(.*?)</span>', section, "the label of the Writing section")
        self.headline = self.one(r"<h2[^>]*>(.*?)</h2>", section, "the headline of the Writing section")
        self.intro = self.one(r"<header class=\"sect-head\">.*?<p>(.*?)</p>", section, "the first words of the Writing section")
        self.ids = set(re.findall(r'\bid="([^"]+)"', text))

    @staticmethod
    def one(pattern, text, what):
        found = re.search(pattern, text, re.S)
        if not found:
            raise Stop(f"index.html: {what} was not found")
        return found.group(1)

    @staticmethod
    def rooted(tag):
        """The same tag for a page two folders down: addresses start at the root of the site."""
        return re.sub(r'\b(href|src)="(?!/|#|[a-z][a-z0-9+.-]*:)', r'\1="/', tag)

    def top(self, here):
        """The home page's header for another page. `here` is "list" on /writing/, "article" below it."""
        bar = self.header
        bar = re.sub(r'(<a class="brand" href=")#top(" aria-label=")[^"]*"', rf'\1/\2{attr(self.name)}, home page"', bar)
        bar = bar.replace('<nav aria-label="Sections">', '<nav aria-label="Site">')
        current = ' class="is-on" aria-current="page"' if here == "list" else ' class="is-on"'
        bar = re.sub(r'<a href="#writing"[^>]*>', f'<a href="/writing/"{current}>', bar)
        bar = re.sub(r' data-spy="[^"]*"', "", bar)
        bar = re.sub(r'href="#', 'href="/#', bar)
        if 'href="/writing/"' not in bar:
            raise Stop('index.html: the header has no <a href="#writing"> for the pages to point at')
        return self.rooted(bar)

    def tool(self, repository):
        """What the home page says about a tool: its name, its one line, and its demo if it has one."""
        found = re.search(r'<article class="(?:tool|mini)" id="%s"[^>]*>(.*?)</article>' % re.escape(repository), self.text, re.S)
        block = found.group(1) if found else ""
        name = re.search(r"<h[34][^>]*>(.*?)</h[34]>", block, re.S)
        say = re.search(r'<p class="tool-say">(.*?)</p>', block, re.S)
        source = REPO + repository
        demo = None
        for href, label in re.findall(r'<a class="btn[^"]*" href="([^"]+)">\s*([^<]+?)\s*<svg', block):
            if href.rstrip("/") != source:
                demo = (href, label)
        return {
            "name": plain(name.group(1)) if name else repository,
            "say": say.group(1).strip() if say else "",
            "source": source,
            "demo": demo,
            "home": f"/#{repository}" if found else None,
        }


# ---------------------------------------------------------------- the pages

def split_title(markup):
    """The home page sets the second half of a headline in a quieter colour. A title of two
    sentences, or one with a comma, is split the same way; any other title is left whole."""
    if "<" in markup:
        return markup
    two = re.fullmatch(r"(.+?[.!?])\s+(\S.*)", markup)
    if two:
        return f"{two.group(1)} <span>{two.group(2)}</span>"
    head, comma, tail = markup.rpartition(", ")
    return f"{head}, <span>{tail}</span>" if comma else markup


def minutes(article):
    return f"{article.minutes} min read"


def row(article, site, level, prefix):
    """One article in a list: the whole row is the link."""
    tool = site.tool(article.tool)
    return (f'      <li class="note" data-rise>\n'
            f'        <a class="note-a" href="{prefix}{article.slug}/">\n'
            f'          <h{level} class="note-t">{article.title_html}</h{level}>\n'
            f'          <p class="tool-kind">{esc(tool["name"])} · {minutes(article)}</p>\n'
            f'          <p class="note-line">{esc(article.description)}</p>\n'
            f'          <span class="note-go">Read {ARROW_ON}</span>\n'
            f'        </a>\n'
            f'      </li>')


def rows(articles, site, level, prefix):
    return '    <ul class="notes">\n' + "\n".join(row(a, site, level, prefix) for a in articles) + "\n    </ul>"


def head(site, title, description, address, extra):
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)} · {esc(site.author)}</title>
<meta name="description" content="{attr(description)}">
<meta name="author" content="{attr(site.author)}">
{site.head_early}
<link rel="canonical" href="{address}">
<link rel="author" href="{site.url}/">
{extra}
{site.head_late}
</head>
<body>
{site.skip}

"""


def social(site_name, kind, title, description, address, image, width, height, alt):
    return f"""<meta property="og:type" content="{kind}">
<meta property="og:site_name" content="{attr(site_name)}">
<meta property="og:title" content="{attr(title)}">
<meta property="og:description" content="{attr(description)}">
<meta property="og:url" content="{address}">
<meta property="og:image" content="{image}">
<meta property="og:image:width" content="{width}">
<meta property="og:image:height" content="{height}">
<meta property="og:image:alt" content="{attr(alt)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{attr(title)}">
<meta name="twitter:description" content="{attr(description)}">
<meta name="twitter:image" content="{image}">
<meta name="twitter:image:alt" content="{attr(alt)}">"""


def home_card(site):
    width = Site.one(r'<meta property="og:image:width" content="([^"]+)"', site.text, "og:image:width")
    height = Site.one(r'<meta property="og:image:height" content="([^"]+)"', site.text, "og:image:height")
    return site.card, width, height, site.card_alt


def article_page(article, others, site):
    address = f"{site.url}/writing/{article.slug}/"
    tool = site.tool(article.tool)
    if (article.folder / "og.jpg").exists():
        image = (address + "og.jpg", *CARD, article.figures[0][1] if article.figures else article.title)
    else:
        image = home_card(site)

    about = {"@type": "SoftwareSourceCode", "name": tool["name"], "codeRepository": tool["source"]}
    if article.tool in site.ids:
        about = {"@type": "SoftwareSourceCode", "@id": f"{site.url}/#{article.tool}", "name": tool["name"],
                 "codeRepository": tool["source"]}
    data = {
        "@context": "https://schema.org",
        "@type": "TechArticle",
        "@id": address + "#article",
        "headline": article.title,
        "description": article.description,
        "url": address,
        "mainEntityOfPage": address,
        "inLanguage": "en",
        "wordCount": article.words,
        "author": {"@id": f"{site.url}/#ali"},
        "about": about,
        "keywords": article.tags,
        "image": image[0],
        "isPartOf": {"@id": f"{site.url}/#site"},
    }
    ld = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    extra = (f'<link rel="alternate" type="text/markdown" href="{address}article.md" title="This article as Markdown">\n'
             + social(site.author, "article", article.title, article.description, address, *image)
             + f'\n<script type="application/ld+json">{ld}</script>')

    links = f'<a class="btn btn--ink" href="{tool["source"]}">Source {ARROW_OUT}</a>'
    if tool["demo"]:
        links += f'\n          <a class="btn" href="{attr(tool["demo"][0])}">{esc(tool["demo"][1])} {ARROW_OUT}</a>'
    name = f'<a href="{tool["home"]}">{esc(tool["name"])}</a>' if tool["home"] else esc(tool["name"])
    say = f'\n        <p class="post-tool-say">{tool["say"]}</p>' if tool["say"] else ""
    topics = (f'\n        <div><dt>Topics</dt><dd>{esc(" · ".join(article.tags))}</dd></div>' if article.tags else "")
    lede = f'\n    <p class="post-lede">{article.lede_html}</p>' if article.lede_html else ""
    more = ""
    if others:
        more = f"""    <h2 class="minis-h" id="more-h">More writing</h2>
{rows(others[:3], site, 3, "/writing/")}
"""

    return head(site, article.title, article.description, address, extra) + f"""{site.top("article")}

<main id="main">
<article class="post">
  <header class="wrap post-head">
    <p class="sect-no"><a href="/writing/">{site.label}</a></p>
    <h1>{split_title(article.title_html)}</h1>{lede}
  </header>

  <div class="wrap">
    <div class="post-grid">
      <aside class="post-side" aria-label="About this article">
        <p class="tool-kind">The tool</p>
        <p class="post-tool">{name}</p>{say}
        <div class="tool-links">
          {links}
        </div>
        <dl class="post-facts">
        <div><dt>Reading time</dt><dd>{article.minutes} {"minute" if article.minutes == 1 else "minutes"}</dd></div>
        <div><dt>Written by</dt><dd><a href="/" rel="author">{esc(site.author)}</a></dd></div>{topics}
        </dl>
      </aside>

      <div class="prose">
{article.body}
      </div>
    </div>
  </div>
</article>

<section class="sect sect--alt sect--more" {'aria-labelledby="more-h"' if others else 'aria-label="More writing"'}>
  <div class="wrap">
{more}    <p class="post-nav">
      <a class="btn" href="/writing/">{ARROW_BACK} All writing</a>
      <a class="btn" href="/">The portfolio {ARROW_ON}</a>
    </p>
  </div>
</section>
</main>

{site.footer}

{site.script}
</body>
</html>
"""


def list_page(articles, site):
    address = f"{site.url}/writing/"
    description = plain(site.intro)
    extra = social(site.author, "website", f"{plain(site.label)} · {site.author}", description, address, *home_card(site))
    return head(site, plain(site.label), description, address, extra) + f"""{site.top("list")}

<main id="main">
<section class="sect sect--page" aria-labelledby="writing-h">
  <div class="wrap">
    <header class="sect-head">
      <span class="sect-no">{site.label}</span>
      <h1 id="writing-h">{site.headline}</h1>
      <p>{site.intro}</p>
    </header>
{rows(articles, site, 2, "/writing/")}
    <p class="post-nav">
      <a class="btn" href="/">{ARROW_BACK} The portfolio</a>
    </p>
  </div>
</section>
</main>

{site.footer}

{site.script}
</body>
</html>
"""


def home_block(articles, site):
    """The lines between the two comments on the home page."""
    shown = articles[:HOME_LIMIT]
    block = START_LINE + "\n" + rows(shown, site, 3, "writing/") + "\n"
    if len(articles) > len(shown):
        block += (f'    <p class="post-nav" data-rise>\n'
                  f'      <a class="btn" href="writing/">All {len(articles)} articles {ARROW_ON}</a>\n'
                  f'    </p>\n')
    return block + "    " + END


def write_home(articles, log):
    """Only the lines between the two comments are replaced. Another program may be editing other
    parts of the file, so it is read again just before it is written, and read once more if it
    changed in between."""
    for _ in range(20):
        raw = HOME.read_bytes()
        text = raw.decode("utf-8")
        start, end = text.find(START), text.find(END)
        if start < 0 or end < start or text.count(START) != 1 or text.count(END) != 1:
            raise Stop(f"index.html: the two comments, {START_LINE!r} and {END!r}, must each be there once")
        new = text[:start] + home_block(articles, Site(text)) + text[end + len(END):]
        if new == text:
            return log(HOME, False)
        if HOME.read_bytes() != raw:
            continue
        temporary = HOME.with_name("index.html.tmp")
        temporary.write_bytes(new.encode("utf-8"))
        if HOME.read_bytes() != raw:
            temporary.unlink()
            continue
        os.replace(temporary, HOME)
        return log(HOME, True)
    raise Stop("index.html kept changing while this ran; run it again")


# ---------------------------------------------------------------- the run

def in_order(articles):
    """The order of articles.json is the order shown. An article that is not in it yet goes first."""
    listed = []
    try:
        listed = [entry["slug"] for entry in json.loads((WRITING / "articles.json").read_text(encoding="utf-8"))]
    except FileNotFoundError:
        pass
    except (ValueError, KeyError, TypeError) as error:
        raise Stop(f"writing/articles.json: {error}")
    place = {slug: k for k, slug in enumerate(listed)}
    new = sorted((a for a in articles if a.slug not in place), key=lambda a: a.slug)
    return new + sorted((a for a in articles if a.slug in place), key=lambda a: place[a.slug])


def main():
    parser = argparse.ArgumentParser(description="Build the Writing pages. With article names, bring those in first.")
    parser.add_argument("slugs", nargs="*", metavar="SLUG", help="an article to bring in from the source folder")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                        help="the folder the articles are written in (default: writing/ beside this repository)")
    args = parser.parse_args()

    written = []

    def log(path, changed):
        if changed:
            written.append(rel(path))

    try:
        for slug in args.slugs:
            bring_in(args.source, slug, log)

        folders = sorted(p for p in WRITING.iterdir() if (p / "article.md").is_file()) if WRITING.is_dir() else []
        if not folders:
            raise Stop("writing/ has no article yet; name one to bring in")
        articles = in_order([Article(folder) for folder in folders])
        site = Site(HOME.read_text(encoding="utf-8"))

        for article in articles:
            others = [a for a in articles if a is not article]
            log(article.folder / "index.html", put(article.folder / "index.html", article_page(article, others, site)))
        log(WRITING / "index.html", put(WRITING / "index.html", list_page(articles, site)))
        listing = [{"slug": a.slug, "title": a.title, "description": a.description, "tool": a.tool, "tags": a.tags,
                    "words": a.words, "url": f"{site.url}/writing/{a.slug}/"} for a in articles]
        log(WRITING / "articles.json",
            put(WRITING / "articles.json", json.dumps(listing, ensure_ascii=False, indent=2) + "\n"))
        write_home(articles, log)
    except (Stop, OSError) as problem:
        print(f"build_writing: {problem}", file=sys.stderr)
        return 1

    for path in written:
        print(f"wrote {path}")
    print(f"{len(articles)} articles, {len(written)} files written" + ("" if written else ": nothing to change"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
