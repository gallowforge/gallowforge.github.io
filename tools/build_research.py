#!/usr/bin/env python3
"""Build the Research pages of gallowforge.dev from papers that were built elsewhere.

    python3 tools/build_research.py                read the list of papers, then write or remove their pages
    python3 tools/build_research.py --data FILE    the same, with another list
    python3 tools/build_research.py --frame        no list needed: put the present header, footer and
                                                   links of index.html around the pages that are here

This repository is public, so nothing here may name a paper before its day. The list is a JSON file
OUTSIDE this repository. A paper is written only when its entry says "public": true, and an entry that
does not say so is never mentioned, in no file and in no message of this script:

    {"papers": [{"slug": "a-name", "public": false,
                 "state": "Preprint, not peer reviewed",
                 "short": "folder of the built short version", "full": "folder of the built full version",
                 "data": "https://address.of/the-data-and-code"}]}

A paper with one version only leaves "full" out. Then nothing speaks of a short or a full version.

An entry with "kind": "chart" is a reference chart: a page of its own form, without an abstract, sections
or numbered figures. Its folder also holds list.svg, the small drawing for the list of research.

A built folder holds index.html (one self-contained page), a PDF and social.png. The title, the date,
the answer, the abstract and the figure are read from that page, so no number is typed here.

What a run writes when a paper is public:

    research/index.html               the list of papers
    research/SLUG/                    the short version: page, PDF and share picture
    research/SLUG/full/               the full version, the same, if there is one
    research/papers.json              the public papers as data; tools/identity.py reads it
    index.html                        the newest papers, after the list of articles

With no public paper it removes all of that, and the site is byte for byte what it was. A run that has
nothing to change writes nothing. Run tools/identity.py afterwards: it writes the sitemap, the
structured data and the two text files.

Python standard library, and pdftotext and pdfinfo (poppler) to read the PDFs.
"""

import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import build_writing as writing
from build_writing import ARROW_BACK, ARROW_ON, ARROW_OUT, HOME, ROOT, SLUG, Site, Stop, attr, esc, head, plain, put, rel, social

RESEARCH = ROOT / "research"
PARTS = ROOT / "tools" / "research"
DEFAULT_DATA = ROOT.parent / "research" / "design" / "site" / "papers.json"

LABEL = "Research"
HEADLINE = "One question at a time, <span>measured in the open.</span>"
INTRO = ("Each paper asks one question about how software is built and gives the answer in a sentence. "
         "Its plan, its programs and its results are released with it, and it says what is held back and why.")

START = "<!-- research:start (written by tools/build_research.py) -->"
END = "<!-- research:end -->"
BLOCK = re.compile(r"\n *<!-- research:start.*?<!-- research:end -->", re.S)

DOWN = '<svg class="i" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2.5v8M4.5 7.5 8 11l3.5-3.5M3 13.5h10"/></svg>'
VERSIONS = (("short", "Short version", ""), ("full", "Full version", "full/"))
ALONE = (("short", "The paper", ""),)
CHART = (("short", "The chart", ""),)


def versions(p):
    """The versions of a paper: of an entry of the list, or of what the site says about it."""
    return VERSIONS if "full" in p else CHART if is_chart(p) else ALONE


def is_chart(p):
    return p.get("kind") == "chart"

# The parts of a paper's page that were drawn after this site and share its class names on purpose.
SHARED = set("""brand brand-name brand-role btn fig foot foot-in i is-on js mark n post-grid post-head post-lede post-side prose sect-no skip
                 theme-seg top top-in w wrap""".split())
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def one(pattern, text, what):
    found = re.search(pattern, text, re.S)
    if not found:
        raise Stop(f"{what} was not found")
    return found.group(1)


def tool(*command):
    if not shutil.which(command[0]):
        raise Stop(f"{command[0]} is needed to read a PDF")
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise Stop(f"{command[0]}: {done.stderr.strip()}")
    return done.stdout


# ---------------------------------------------------------------- a paper as it was built

class Built:
    """One version of a paper, read from the folder that its own build wrote."""

    def __init__(self, folder, state, chart=False):
        if "not-public" in str(folder).lower():
            raise Stop("this folder says of itself that it is not public")
        page = (folder / "index.html").read_text(encoding="utf-8")
        where = f"in the built page {folder.name}, "
        self.title = plain(one(r"<h1>(.*?)</h1>", page, where + "the title"))
        self.date = one(r'<time datetime="(\d{4}-\d\d-\d\d)"', page, where + "the date")
        self.date_long = one(r'<time datetime="[^"]*">(.*?)</time>', page, where + "the date in words")
        self.lede = html.unescape(one(r'<meta name="description" content="([^"]*)"', page, where + "the description"))
        # A sentence ends at a full stop with a capital letter after it: "2.6 to 6.9" and "AGENTS.md is" do not end one.
        self.answer = re.split(r"(?<=[.!?])\s+(?=[A-Z])", self.lede)[0]
        if len(self.answer) > 220 and ": " in self.answer:     # too long for a line in a list: without the details after the colon
            self.answer = self.answer.rpartition(": ")[0] + "."
        self.abstract = self.lede if chart else re.sub(r"\s+", " ", plain(re.sub(r"</p>", " ", one(r'<h2 id="abstract">.*?</h2>(.*?)</section>', page, where + "the abstract")))).strip()
        self.main = one(r'(<main id="main">.*?</main>)', page, where + "the text")
        self.css = re.sub(r"@font-face\{.*?\}", "", one(r"<style>(.*?)</style>", page, where + "the styles")).strip()
        # the script of the paper kit, and after it any that the paper has of its own, for a figure one can handle
        last = one(r"((?:<script>(?:(?!</?script).)*</script>\s*)+)</body>", page, where + "the script")
        self.js = "\n".join(s.strip() for s in re.findall(r"<script>(.*?)</script>", last, re.S))

        says = plain(one(r'<div class="status">(.*?)</div>', page, where + "the line that says its state")).strip()
        if says != state:
            raise Stop(f"the page {folder.name} says {says!r}, and the list says {state!r}: build the paper again, or correct the list")
        words = re.sub(r"<script\b.*?</script>", " ", self.main, flags=re.S)     # the data of a figure may well hold two braces
        if re.search(r"to be filled in|\bTODO\b|\{\{|\}\}", self.lede + plain(words)):
            raise Stop(f"the page {folder.name} still has a gap that was to be filled in")

        self.pdf = folder / one(r'href="([^"/]+\.pdf)"', page, where + "the link to its PDF")
        self.card = folder / "social.png"
        self.small = (folder / "list.svg").read_text(encoding="utf-8").strip() if chart else ""
        if chart and not re.fullmatch(r"<svg\b(?:(?!<script|<style|</svg>|\bon\w+=).)*</svg>", self.small, re.S):
            raise Stop(f"{folder.name}: list.svg is not one plain drawing")
        text = tool("pdftotext", "-layout", str(self.pdf), "-").rstrip("\f").split("\f")
        self.pages = int(one(r"Pages:\s+(\d+)", tool("pdfinfo", str(self.pdf)), "the number of pages"))
        if len(text) != self.pages or any(state not in re.sub(r"\s+", " ", sheet) for sheet in text):
            raise Stop(f"{self.pdf.name}: not every page says {state!r}")
        if png_size(self.card) != (1200, 630):
            raise Stop(f"{folder.name}: the share picture is not 1200 by 630")


def png_size(path):
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise Stop(f"{path.name}: not a PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def read_list(path):
    """The public entries. The others are dropped here, and nothing after this line knows of them."""
    try:
        papers = json.loads(path.read_text(encoding="utf-8"))["papers"]
    except (OSError, ValueError, KeyError) as problem:
        raise Stop(f"the list of papers cannot be read: {type(problem).__name__}")
    return [p for p in papers if p.get("public") is True]


def entry(paper, folder, site):
    """What the site says about one paper, and the two versions it was read from."""
    if not SLUG.match(paper["slug"]):
        raise Stop("the name of a paper is lower-case words joined by hyphens")
    if not re.fullmatch(r"https://[^\s\"<>]+", paper["data"]):
        raise Stop("the address of the data and code must start with https://")
    if not paper.get("state", "").strip():
        raise Stop("a paper must say its state")
    if paper.get("kind", "chart") != "chart" or is_chart(paper) and "full" in paper:
        raise Stop("the one other kind is a chart, and a chart has one version")
    built = {key: Built((folder / paper[key]).resolve(), paper["state"], is_chart(paper)) for key, _, _ in versions(paper)}
    said = paper.get("answer")          # the sentence for the lists, where the first one of the paper is not the answer
    if said and said not in built["short"].lede:
        raise Stop(f"the answer that the list gives for {paper['slug']} is not a sentence of the paper")
    short, full = built["short"], built.get("full", built["short"])
    if short.css != full.css or short.js != full.js:
        raise Stop("the two versions come from different builds of the page: build both again")
    apart(built)
    url = f"{site.url}/research/{paper['slug']}/"
    return {
        "slug": paper["slug"], **({"kind": "chart"} if is_chart(paper) else {}), "title": full.title, "answer": said or short.answer, "abstract": full.abstract, "state": paper["state"],
        "author": site.author, "date": max(short.date, full.date), "date_long": max(short, full, key=lambda b: b.date).date_long,
        "url": url, "data": paper["data"],
        **{key: {"title": built[key].title, "url": url + at, "pdf": url + at + built[key].pdf.name, "pages": built[key].pages}
           for key, _, at in versions(paper)},
    }, built


# ---------------------------------------------------------------- the styles and the script of a paper

def apart(built):
    """A class that the paper and the site both use for different things gets a name of its own in the paper."""
    site_css = re.sub(r"/\*.*?\*/", "", (ROOT / "assets/style.css").read_text(encoding="utf-8"), flags=re.S)
    theirs = set(re.findall(r"\.([A-Za-z][\w-]*)", site_css))
    used = {name for b in built.values() for _, names in re.findall(r'\bclass=("?)([^">]+)', b.main) for name in names.split()}
    clash = sorted((used | set(re.findall(r"\.([A-Za-z][\w-]*)", re.sub(r"/\*.*?\*/", "", built["short"].css, flags=re.S)))) & theirs - SHARED)
    rename = lambda names: " ".join("p-" + n if n in clash else n for n in names.split())
    for b in built.values():
        b.main = re.sub(r'(<[a-zA-Z][^<>]*?\bclass=)(?:"([^"]*)"|([^\s">]+))', lambda m: m[1] + '"' + rename(m[2] or m[3] or "") + '"', b.main)
        for name in clash:
            b.css = re.sub(rf"\.{re.escape(name)}(?![\w-])", f".p-{name}", b.css)
            if re.search(rf"['. ]{re.escape(name)}(?![\w-])[^']*'", " ".join(re.findall(r"(?:querySelector(?:All)?|closest|matches|classList\.\w+)\('[^']*'|className = '[^']*'", b.js))):
                raise Stop("the script of the paper uses a class that the site uses too: give it another name in the paper")
    return clash


def own_tokens(css):
    """The names of the colours and sizes that the site's own stylesheet sets for the whole page."""
    return set(re.findall(r"(--[\w-]+)\s*:", " ".join(re.findall(r":root[^{]*\{(.*?)\}", css, re.S))))


CHART_CSS = """/* a chart: its scale stays in view under the bar of the site, the line that says the state included */
.axis { top: var(--bar-h); }
.r { scroll-margin-top: 48px; }
"""


def paper_css(built):
    """The styles the paper was built with, without its typefaces and without any colour that the site sets
    itself, then the few rules that settle the two. In print the paper's own colours stay."""
    site_css = (ROOT / "assets/style.css").read_text(encoding="utf-8")
    screen, mark, paper = built.css.partition("@media print")
    names = "|".join(sorted(map(re.escape, own_tokens(site_css)), key=len, reverse=True))
    screen = re.sub(rf"(?<![\w-])(?:{names})\s*:[^;{{}}]*(?:;[ \t]*|(?=\}}))", "", screen)
    return screen + mark + paper + "\n\n" + (PARTS / "paper.css").read_text(encoding="utf-8") + (CHART_CSS if built.small else "")


def paper_js(built):
    """The script of the paper without its theme switch, since the site's own switch is on the page."""
    if "// A small label beside a mark." not in built.js and built.small:       # a chart has nothing but the theme switch
        return (PARTS / "cite.js").read_text(encoding="utf-8")
    at = built.js.find("// A small label beside a mark.")
    if at < 0 or "theme-seg" in built.js[at:]:
        raise Stop("the script of the paper has changed: its theme switch can no longer be told from the rest")
    return "(function () {\n  " + built.js[at:] + "\n" + (PARTS / "cite.js").read_text(encoding="utf-8")


def figure_tokens(css):
    """The colours of the figures, for the list, which shows one figure of each paper."""
    names = lambda part: "".join(re.findall(r"--k-[\w-]+:[^;}]+;", part))
    dark = names(one(r":root \{(.*?)\}", css, "the dark colours of the figures"))
    light = names(one(r':root\[data-theme="light"\] \{(.*?)\}', css, "the light colours of the figures"))
    paper = re.sub(r"\s+", " ", one(r':root\[data-theme="light"\] \{(.*?)\}', (ROOT / "assets/style.css").read_text(encoding="utf-8"), "the light colours of the site"))
    return (f"\n/* the colours of the figures, from the papers */\n:root {{{dark}}}\n"
            f'@media (prefers-color-scheme: light) {{ :root:not([data-theme="dark"]) {{{light}}} }}\n:root[data-theme="light"] {{{light}}}\n'
            f'/* on paper the page is light, also when the screen is dark */\n@media print {{ :root, :root[data-theme], :root:not([data-theme="dark"]) {{{paper}{light} --bg: #fff; --k-surface: #fff; }} }}\n')


def stamped(address, data):
    return f"{address}?v={hashlib.sha256(data.encode()).hexdigest()[:8]}"


# ---------------------------------------------------------------- the pages

def quiet(title):
    """The second half of a title in the quieter colour, as in the headlines of the site."""
    first, colon, rest = title.partition(": ")
    return f"{esc(first)}: <span>{esc(rest)}</span>" if colon else esc(title)


def bibtex(p):
    year, month, _ = p["date"].split("-")
    given, _, family = p["author"].rpartition(" ")
    first = re.sub(r"[^a-z]", "", p["title"].split()[0].lower())
    return (f"@misc{{{family.lower()}{year}{first},\n  author = {{{family}, {given}}},\n  title  = {{{{{p['title']}}}}},\n"
            f"  year   = {{{year}}},\n  month  = {MONTHS[int(month) - 1]},\n  note   = {{{p['state']}}},\n  url    = {{{p['url']}}}\n}}")


def ld(data):
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"


def linked(main, address, start='<div class="prose">'):
    """The address of the data as a link where the text only names it: the paper was built before that address opened."""
    top, text = main.split(start, 1)
    shown = re.compile(r"(?<![\w./-])(?:https://)?" + re.escape(esc(address.removeprefix("https://"))) + r"(?![\w/-])")   # with or without https://
    parts = re.split(r"(<a\b.*?</a>|<[^>]*>)", text, flags=re.S)       # the words of the text are the even ones
    if not any(shown.search(part) for part in parts[::2]) and f'href="{attr(address)}"' not in text:
        raise Stop("the text of the paper does not name the address of the data and code that the list gives")
    parts[::2] = [shown.sub(lambda m: f'<a href="{attr(address)}">{m[0]}</a>', part) for part in parts[::2]]
    return top + start + "".join(parts)


def cite_block(p):
    return f"""<section class="sect sect--alt sect--more" id="cite" aria-labelledby="cite-h">
  <div class="wrap">
    <h2 class="minis-h" id="cite-h">Cite this {"chart" if is_chart(p) else "paper"}</h2>
    <pre class="term" id="bibtex" tabindex="0" role="region" aria-label="The citation as BibTeX"><code>{re.sub(r"(?<=[^/]/)(?=[^/])", "<wbr>", esc(bibtex(p)))}</code></pre>
    <p class="post-nav cite-do"><button class="btn" type="button" data-cite="bibtex">Copy BibTeX</button><span role="status"></span></p>
    <p class="post-nav">
      <a class="btn" href="/research/">{ARROW_BACK} All research</a>
      <a class="btn" href="/">The portfolio {ARROW_ON}</a>
    </p>
  </div>
</section>
</main>"""


def chart_main(p, built):
    """A chart keeps its own head, with the way to the list, the links and, in print, its address added to it."""
    head = one(r'(<header class="wrap post-head">.*?</header>)', built.main, "the head of the chart")
    new, a = re.subn(r'<p class="sect-no">.*?</p>', f'<p class="sect-no"><a href="/research/">{LABEL}</a><span>Reference chart</span></p>', head, count=1, flags=re.S)
    new, b = re.subn(r"</h1>", f'</h1><p class="on-paper">{esc(p["author"])} · {p["date_long"]} · {esc(p["state"])}<br>{p["url"]}</p>', new, count=1)
    new = new.replace("</header>", f"""
    <p class="post-nav">
      <a class="btn btn--ink" href="{built.pdf.name}">PDF, one page {DOWN}</a>
      <a class="btn" href="{attr(p["data"])}">Data and code {ARROW_OUT}</a>
      <a class="btn" href="#cite">Cite</a>
    </p>
  </header>""")
    if (a, b, built.pages) != (1, 1, 1):
        raise Stop("the head of the chart was not found, or its PDF is longer than one page")
    return linked(built.main.replace(head, new).removesuffix("</main>") + cite_block(p), p["data"], "</header>")


def paper_main(p, key, built):
    """The text of one version, with the head, the links and the citation that the site adds."""
    if is_chart(p):
        return chart_main(p, built)
    main = built.main
    label = next(l for k, l, _ in versions(p) if k == key)
    there = {"short": ("full/", "Full version"), "full": ("../", "Short version")}[key]
    other = f'\n      <a class="btn btn--ink" href="{there[0]}">{there[1]} {ARROW_ON}</a>' if "full" in p else ""
    ink = "btn" if other else "btn btn--ink"
    top = f"""<header class="wrap post-head">
    <p class="sect-no"><a href="/research/">{LABEL}</a>{f"<span>{label}</span>" if other else ""}</p>
    <h1>{quiet(built.title)}</h1>
    <p class="on-paper">{esc(p["author"])} · {p["date_long"]} · {esc(p["state"])}<br>{p[key]["url"]}</p>
    <p class="post-nav">{other}
      <a class="{ink}" href="{built.pdf.name}">PDF, {built.pages} pages {DOWN}</a>
      <a class="btn" href="{attr(p["data"])}">Data and code {ARROW_OUT}</a>
      <a class="btn" href="#cite">Cite</a>
    </p>
  </header>"""
    lede = re.search(r'<p class="post-lede">.*?</p>', main, re.S)
    if lede:
        top = top.replace('\n    <p class="post-nav">', "\n    " + lede[0] + '\n    <p class="post-nav">')
    main, b = re.subn(r'\s*<a class="btn" href="[^"/]+\.pdf">.*?</a>', "", main, count=1, flags=re.S)      # it stands at the top instead
    main, a = re.subn(r'<header class="wrap post-head">.*?</header>', lambda _: top, main, count=1, flags=re.S)
    main, c = re.subn(re.escape(f'href="{p["url"].split("/research/")[0]}/" rel="author"'), 'href="/" rel="author"', main, count=1)
    main, d = re.subn(r"</article>\s*</main>", lambda _: f"""</article>

{cite_block(p)}""", main, count=1)
    main = linked(main, p["data"])
    if (a, b, c, d) != (1, 1, 1, 1):
        raise Stop("the page of the paper has changed: its head, its PDF link, its author or its end was not found")
    return main


PICTURE = re.compile(r"\n  <!-- picture:start -->.*?<!-- picture:end -->", re.S)


def with_picture(p, key, main):
    """A large picture between the head and the first figure, when tools/research/pictures/SLUG.html is there.

    It belongs to the site, not to the paper: the paper, its PDF and its figures stay as they were built.
    Returns the text and the style of the picture, which goes into the head of the page."""
    main = PICTURE.sub("", main)
    source = PARTS / "pictures" / f"{p['slug']}.html"
    if key != "short" or not source.is_file():
        return main, ""
    style, figure = re.fullmatch(r"(<style>.*?</style>)\n(.*?)\n?", source.read_text(encoding="utf-8"), re.S).groups()
    main, n = re.subn(r'(<header class="wrap post-head">.*?</header>)', lambda m: f"{m[1]}\n  <!-- picture:start -->\n  {figure}\n  <!-- picture:end -->", main, count=1, flags=re.S)
    if n != 1:
        raise Stop("the head of the paper, under which the picture stands, was not found")
    return main, style + "\n"


def paper_page(p, key, main, site, css, js):
    """One version inside the site's own head, header and footer. Everything but `main` comes from papers.json and index.html."""
    v = p[key]
    title = v["title"] if key == "short" else p["title"]
    data = {"@context": "https://schema.org", "@type": "TechArticle" if is_chart(p) else "ScholarlyArticle", "@id": v["url"] + ("#chart" if is_chart(p) else "#paper"), "headline": title,
            "description": p["answer"], "url": v["url"], "mainEntityOfPage": v["url"], "inLanguage": "en", "datePublished": p["date"],
            "creativeWorkStatus": p["state"], "author": {"@id": f"{site.url}/#ali"}, "image": v["url"] + "social.png",
            "encoding": {"@type": "MediaObject", "contentUrl": v["pdf"], "encodingFormat": "application/pdf"},
            "isBasedOn": p["data"], "isPartOf": {"@id": f"{site.url}/#site"}}
    extra = [f'<link rel="alternate" type="application/pdf" href="{v["pdf"]}" title="This version as PDF">']
    if key == versions(p)[-1][0] and not is_chart(p):     # the version of record: what a catalogue of papers reads
        extra += [f'<meta name="citation_{k}" content="{attr(x)}">' for k, x in (
            ("title", p["title"]), ("author", p["author"]), ("publication_date", p["date"].replace("-", "/")), ("pdf_url", v["pdf"]), ("abstract_html_url", v["url"]))]
    extra += [social(site.author, "article", title, p["answer"], v["url"], v["url"] + "social.png", 1200, 630, f"{v['title']}. {p['answer']}"), ld(data)]
    page = head(site, title if key == "short" else f"{title} (full version)", p["answer"], v["url"], "\n".join(extra))
    main, style = with_picture(p, key, main)
    page = page.replace("\n</head>", f'\n<link rel="stylesheet" href="{css}">\n{style}</head>', 1)
    bar = site.top("article")
    state = (f'  <div class="status"><p class="wrap" role="note"><i aria-hidden="true"></i><b>{esc(p["state"])}</b></p></div>\n'
             f'  <div class="read" aria-hidden="true"><i></i></div>\n</header>')
    bar = bar.replace("</header>", state, 1)
    return f'{page}{bar}\n\n{main}\n\n{site.footer}\n\n{site.script}\n<script src="{js}" defer></script>\n</body>\n</html>\n'


def small_figure(main):
    """The first figure of the paper, in its drawing for a narrow page: the same drawing, from the same data."""
    figure = one(r'(<figure class="fig.*?</figure>)', main, "the first figure")
    svg = one(r"(<svg\b(?=[^>]*\bclass=\"?n\b)(?:(?!</svg>).)*</svg>)", figure, "the narrow drawing of the first figure")
    alt = one(r'<div class="plot" role="img" aria-label="([^"]*)"', figure, "the description of the first figure")
    title = one(r'<p class="fig-t">(?:<span>.*?</span>)?\s*(.*?)</p>', figure, "the title of the first figure")
    return (f'<figure class="study-fig">\n          <div role="img" aria-label="{alt}">{svg}</div>\n'
            f'          <figcaption>{plain(title)}.</figcaption>\n        </figure>')


def chart_figure(p, svg):
    return (f'<figure class="study-fig">\n          <div role="img" aria-label="{attr(p["answer"])}">{svg}</div>\n        </figure>')


def in_words(label):
    """A label inside a sentence, with one article: some labels begin with it."""
    return "the " + label.lower().removeprefix("the ")


def study(p, figure):
    at = f"/research/{p['slug']}/"
    long = lambda n: "one page" if n == 1 else f"{n} pages"
    way = lambda key, label, to: (f'          <div><dt>{label}</dt><dd><a href="{at}{to}" aria-label="Read {in_words(label)}">Read {ARROW_ON}</a>'
                                  f'<a href="{at}{to}{p[key]["pdf"].rsplit("/", 1)[1]}" aria-label="{in_words(label).capitalize()} as PDF, {long(p[key]["pages"])}">PDF, {long(p[key]["pages"])} {DOWN}</a></dd></div>')
    ways = "\n".join(way(key, label, to) for key, label, to in versions(p))
    return f"""      <li class="study">
        <div class="study-say">
          <p class="tool-kind">{p["date_long"]} · {esc(p["state"])}</p>
          <h2><a href="{at}">{quiet(p["title"])}</a></h2>
          <p class="study-answer">{esc(p["answer"])}</p>
          <dl class="study-ways">
{ways}
          <div><dt>Data and code</dt><dd><a href="{attr(p["data"])}">{esc(re.sub("^https://", "", p["data"]))} {ARROW_OUT}</a></dd></div>
          </dl>
        </div>
        {figure}
      </li>"""


def list_page(papers, figures, site, css):
    address = f"{site.url}/research/"
    extra = social(site.author, "website", f"{LABEL} · {site.author}", INTRO, address, *writing.home_card(site))
    page = head(site, LABEL, INTRO, address, extra).replace("\n</head>", f'\n<link rel="stylesheet" href="{css}">\n</head>', 1)
    return page + f"""{site.top("article")}

<main id="main">
<section class="sect sect--page" aria-labelledby="research-h">
  <div class="wrap">
    <header class="sect-head">
      <span class="sect-no">{LABEL}</span>
      <h1 id="research-h">{HEADLINE}</h1>
      <p>{INTRO}</p>
    </header>
    <ul class="studies">
{chr(10).join(study(p, figures[p["slug"]]) for p in papers)}
    </ul>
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


SHOWN = 3     # papers on the home page


def home_block(papers):
    """The newest papers, each with its own chart, and the way to the others when there are others."""
    more = "" if len(papers) == 1 else (f'\n    <p class="post-nav" data-rise>\n      <a class="btn" href="research/">All {"research" if any(map(is_chart, papers)) else f"{len(papers)} papers"} {ARROW_ON}</a>\n    </p>')
    rows = "\n".join(f"""      <li data-rise>
        <a class="paper-a" href="research/{p["slug"]}/">
          <h4 class="paper-t">{esc(p["short"]["title"])}</h4>
          <span class="paper-pic"><img src="research/{p["slug"]}/social.png" alt="" width="1200" height="630" loading="lazy" decoding="async"></span>
          <span class="paper-line">{esc(p["answer"])}</span>
          <span class="paper-kind">{esc(p["state"])}</span>
        </a>
      </li>""" for p in papers[:SHOWN])
    return f"""
    {START}
    <h3 class="minis-h">{LABEL}</h3>
    <ul class="papers">
{rows}
    </ul>{more}
    {END}"""


def write_home(papers, log):
    text = HOME.read_text(encoding="utf-8")
    bare = BLOCK.sub("", text)
    if "research:start" in bare or bare.count(writing.END) != 1:
        raise Stop("index.html: the end of the list of articles, or of the lines about research, was not found")
    new = bare.replace(writing.END, writing.END + home_block(papers), 1) if papers else bare
    log(HOME, put(HOME, new))


# ---------------------------------------------------------------- a run

def sweep(keep, log):
    """research/ is written by this script alone, so a file that no public paper asks for goes away."""
    if not RESEARCH.is_dir():
        return
    for path in sorted(RESEARCH.rglob("*"), reverse=True):
        if path.is_dir() and not path.is_symlink():
            if not any(path.iterdir()):
                path.rmdir()
        elif path not in keep:
            path.unlink()
            log(path, True)
    if not any(RESEARCH.iterdir()):
        RESEARCH.rmdir()


def from_list(data, site):
    """Every file of research/ but the pages, and the parts the pages are made of."""
    files, papers, mains, sheets = {}, [], {}, {}
    for paper in read_list(data):
        p, built = entry(paper, data.resolve().parent, site)
        if any(p["slug"] == q["slug"] for q in papers):
            raise Stop("two papers have the same name")
        papers.append(p)
        folder = RESEARCH / p["slug"]
        sheets[p["slug"]] = paper_css(built["short"])
        files[folder / "paper.css"], files[folder / "paper.js"] = sheets[p["slug"]], paper_js(built["short"])
        if is_chart(p):
            files[folder / "list.svg"] = built["short"].small
        for key, _, at in versions(paper):
            mains[p["slug"], key] = paper_main(p, key, built[key])
            for source, name in ((built[key].pdf, built[key].pdf.name), (built[key].card, "social.png")):
                files[folder / at / name] = source.read_bytes()
    papers.sort(key=lambda p: p["date"], reverse=True)
    if papers:
        files[RESEARCH / "research.css"] = (PARTS / "list.css").read_text(encoding="utf-8") + figure_tokens(sheets[papers[0]["slug"]])
        files[RESEARCH / "papers.json"] = json.dumps(papers, ensure_ascii=False, indent=2) + "\n"
    return papers, mains, files


def from_site():
    """The same parts, read from the pages that are here: for a new header or footer when the list is not at hand."""
    if not (RESEARCH / "papers.json").is_file():
        return [], {}, {}
    papers = json.loads((RESEARCH / "papers.json").read_text(encoding="utf-8"))
    pages = {p.name for p in RESEARCH.rglob("index.html")}
    files = {p: p.read_bytes() for p in RESEARCH.rglob("*") if p.is_file() and p.name not in pages}
    mains = {(p["slug"], key): one(r'(<main id="main">.*?</main>)', (RESEARCH / p["slug"] / at / "index.html").read_text(encoding="utf-8"), "the text of a paper")
             for p in papers for key, _, at in versions(p)}
    return papers, mains, files


def text(data):
    return data if isinstance(data, str) else data.decode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write the pages of the public papers, or remove them.")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA, help="the list of papers (default: %(default)s)")
    parser.add_argument("--frame", action="store_true", help="only renew what the pages share with index.html")
    args = parser.parse_args(argv)
    written = []
    log = lambda path, changed: written.append(rel(path)) if changed else None
    try:
        site = Site(HOME.read_text(encoding="utf-8"))
        papers, mains, files = from_site() if args.frame else from_list(args.data, site)
        for p in papers:
            folder, at = RESEARCH / p["slug"], f"/research/{p['slug']}/"
            css, js = (stamped(at + name, text(files[folder / name])) for name in ("paper.css", "paper.js"))
            for key, _, to in versions(p):
                files[folder / to / "index.html"] = paper_page(p, key, mains[p["slug"], key], site, css, js)
        figure_of = lambda p: (chart_figure(p, text(files[RESEARCH / p["slug"] / "list.svg"])) if is_chart(p) else small_figure(mains[p["slug"], "short"]))
        if papers:
            files[RESEARCH / "index.html"] = list_page(papers, {p["slug"]: figure_of(p) for p in papers}, site,
                                                       stamped("/research/research.css", text(files[RESEARCH / "research.css"])))
        for path, data in files.items():     # everything was made before the first file is written
            log(path, put(path, data))
        sweep(set(files), log)
        write_home(papers, log)
    except (Stop, OSError, KeyError) as problem:
        print(f"build_research: {problem}", file=sys.stderr)
        return 1
    for path in written:
        print(f"wrote {path}")
    print(f"{len(papers)} public, {len(written)} files written or removed" + ("" if written else ": nothing to change"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
