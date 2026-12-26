#!/usr/bin/env python3
"""Tests of the Research pages:  python3 tools/test_research.py

The first thing tested is what must NOT happen: a paper that is not public yet leaves no trace. The
papers here are invented, because this repository is public. Every test works in a copy of the site in a
temporary folder. Python standard library, and pdftotext and pdfinfo like the script itself."""

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = "Preprint, not peer reviewed"
# What no file may hold before the day. One word for each way in: name, title, answer, abstract, file, address.
WORDS = ("heron-count", "Herons", "forty-one herons", "wadingbird", "herons-of-the-delta", "A flock on the mud")


def pdf(lines):
    """A small PDF with one line of text on each page."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(lines)))
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", f"<< /Type /Pages /Kids [{kids}] /Count {len(lines)} >>",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i, line in enumerate(lines):
        stream = f"BT /F1 12 Tf 40 700 Td ({line}) Tj ET"
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>",
                    f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"]
    out, at = "%PDF-1.4\n", []
    for n, body in enumerate(objects, 1):
        at.append(len(out))
        out += f"{n} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{a:010} 00000 n \n" for a in at)
    return (out + f"xref\n0 {len(at) + 1}\n0000000000 65535 f \n{table}trailer\n<< /Size {len(at) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF\n").encode()


def png(width=1200, height=630):
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\0" * (height * (width // 8 + 1)))) + chunk(b"IEND", b""))


def page(name, title, answer, state, data):
    """A page with the parts that the real build gives every paper, and a class that the site uses too."""
    return f"""<!doctype html><html lang="en"><head><title>{title}</title>
<meta name="description" content="{answer} A second sentence.">
<meta name="robots" content="noindex">
<style>@font-face{{font-family:"Geist";src:url(data:font/woff2;base64,AAAA) format("woff2")}}
:root {{ --bg: #000; --k-ink:#fff;--k-alert:#d96; --bar-h: 57px; }}
:root[data-theme="light"] {{ --bg:#fff;--k-ink:#000;--k-alert:#b40; }}
.status {{ color: var(--warn); }} .stack .ci {{ display: block; }}
@media print {{ :root {{ --bg: #fff; }} }}</style></head><body>
<header class="top"><div class="status"><p class="wrap" role="note"><i></i><b>{state}</b></p></div></header>
<main id="main">
<article>
  <header class="wrap post-head"><p class="sect-no">Series</p><h1>{title}</h1></header>
  <section class="wrap opening"><figure class="fig"><figcaption><p class="fig-t"><span>Figure 1.</span> A flock on the mud</p></figcaption>
  <div class="plot" role="img" aria-label="A row of birds"><svg viewBox="0 0 720 9" class=w><path d="M0 0h1"/></svg><svg viewBox="0 0 343 9" class=n><path d="M0 0h2"/></svg></div></figure></section>
  <aside class="post-side"><a class="btn" href="{name}.pdf">Print version</a>
  <a href="https://gallowforge.dev/" rel="author">Ali Husain</a><time datetime="2031-05-06">6 May 2031</time></aside>
  <div class="prose"><section class="abstract"><h2 id="abstract">Abstract</h2><p>A wadingbird was seen.</p></section>
  <div class="tab stack"><p>Data: {data}. The plan: {data}-plan.</p></div></div>
</article>
</main>
<script>(function () {{ var b = '.theme-seg button';
  // A small label beside a mark. The same numbers stand below.
  var tip = 1; }})();</script>
</body></html>"""


class Site(unittest.TestCase):
    def setUp(self):
        self.box = Path(tempfile.mkdtemp(prefix="research-test-"))
        self.addCleanup(shutil.rmtree, self.box)
        self.site = self.box / "site"
        leave = shutil.ignore_patterns(".git", "research" if (ROOT / "research").is_dir() else ".git", "__pycache__", "_qa")
        shutil.copytree(ROOT, self.site, ignore=lambda folder, names: leave(folder, names) if Path(folder) == ROOT else shutil.ignore_patterns("__pycache__")(folder, names))
        shutil.copytree(ROOT / "tools", self.site / "tools", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        self.build(papers=[])                     # whatever is public today is not part of these tests
        self.facts()
        self.before = self.tree()

    # ---- helpers

    def paper(self, slug="heron-count", title="Herons: a count", answer="We saw forty-one herons.", state=STATE, sheets=None, public=True, named=None, **more):
        data = more.setdefault("data", "https://example.org/herons-of-the-delta")
        for version in ("short", "full"):
            name = f"{slug}-{version}"
            folder = self.box / name
            folder.mkdir(exist_ok=True)
            (folder / "index.html").write_text(page(name, title, answer, state, named or data))
            (folder / f"{name}.pdf").write_bytes(pdf(sheets or [f"One. {state}", f"Two. {state}"]))
            (folder / "social.png").write_bytes(png())
        return {"slug": slug, "public": public, "state": STATE, "short": f"{slug}-short", "full": f"{slug}-full", **more}

    def run_tool(self, *command):
        return subprocess.run([sys.executable, *command], cwd=self.site, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})

    def build(self, papers):
        (self.box / "papers.json").write_text(json.dumps({"papers": papers}))
        return self.run_tool("tools/build_research.py", "--data", str(self.box / "papers.json"))

    def facts(self):
        return self.run_tool("tools/identity.py")

    def tree(self):
        return {str(p.relative_to(self.site)): p.read_bytes() for p in sorted(self.site.rglob("*")) if p.is_file()}

    def found(self, words, tree):
        """Every file, by name or by content, that holds one of the words. This test file names them itself."""
        return [(w, f) for f, data in tree.items() if f != "tools/test_research.py" for w in words
                if w.lower() in f.lower() or w.lower().encode() in data.lower()]

    # ---- the switch

    def test_a_paper_that_is_not_public_leaves_no_trace(self):
        for said in (False, None, "true", "yes", 1):              # only true itself is yes
            run = self.build([self.paper(public=said)])
            facts = self.facts()
            self.assertEqual(run.returncode, 0, run.stderr)
            after = self.tree()
            self.assertEqual(self.found(WORDS, after), [])
            self.assertEqual({f for f in {*after, *self.before} if after.get(f) != self.before.get(f)}, set())
            for word in WORDS:
                self.assertNotIn(word.lower(), (run.stdout + run.stderr + facts.stdout).lower())

    def test_a_hidden_paper_beside_a_public_one_leaves_no_trace(self):
        run = self.build([self.paper(public=False), self.paper("ink", "Ink: a study", "Ink dries.", data="https://example.org/ink")])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.facts()
        hidden = [w for w in WORDS if w not in ("A flock on the mud", "wadingbird")]      # the invented pages share these two
        self.assertEqual(self.found(hidden, self.tree()), [])
        self.assertIn("research/ink/index.html", self.tree())

    def test_switched_off_again_the_site_is_what_it_was(self):
        self.build([self.paper()])
        self.facts()
        self.assertNotEqual(self.found(WORDS, self.tree()), [])
        self.build([self.paper(public=False)])
        self.facts()
        day = lambda tree: {f: re.sub(rb"\d{4}-\d\d-\d\d", b"DAY", data) if f in ("index.html", "sitemap.xml", "data/live.json") else data for f, data in tree.items()}
        after, before = day(self.tree()), day(self.before)
        self.assertEqual({f for f in {*after, *before} if after.get(f) != before.get(f)}, set())

    # ---- what may not go out

    def test_a_draft_does_not_go_out(self):
        for make, why in ((lambda: self.paper(state="Draft, not reviewed"), "the list says"),
                          (lambda: self.paper(sheets=[f"One. {STATE}", "Two, and nothing about its state"]), "not every page"),
                          (lambda: self.paper(answer="It costs {{price}}."), "gap"),
                          (lambda: self.paper(data="http://example.org"), "https"),
                          (lambda: self.paper(named="https://example.org/elsewhere"), "does not name the address"),
                          (lambda: {**self.paper(), "short": "../secret-NOT-PUBLIC/x"}, "not public")):
            run = self.build([make()])
            self.assertIn(why, run.stderr)
            self.assertEqual(run.returncode, 1, run.stdout)
            self.assertEqual(self.tree(), self.before)

    # ---- the pages

    def test_a_public_paper_stands_in_every_place(self):
        self.build([self.paper()])
        self.facts()
        tree = {f: data.decode("utf-8", "ignore") for f, data in self.tree().items()}
        base = "https://gallowforge.dev/research/heron-count/"
        for f, address in (("research/heron-count/index.html", base), ("research/heron-count/full/index.html", base + "full/")):
            for part in (f'<link rel="canonical" href="{address}">', f'<meta property="og:image" content="{address}social.png">', f"<b>{STATE}</b>",
                         '<meta name="description" content="We saw forty-one herons.">', "@misc{husain2031herons,", 'data-cite="bibtex"', 'href="/#open"',
                         '<p>Data: <a href="https://example.org/herons-of-the-delta">https://example.org/herons-of-the-delta</a>. The plan: https://example.org/herons-of-the-delta-plan.</p>', 'class="tab p-stack"'):
                self.assertIn(part, tree[f])
            for part in ("noindex", "base64", "Series", ">Print version<", "{{ "):
                self.assertNotIn(part, tree[f])
            self.assertIn(f"<loc>{address}</loc>", tree["sitemap.xml"])
        self.assertIn('name="citation_pdf_url"', tree["research/heron-count/full/index.html"])
        self.assertNotIn("theme-seg", tree["research/heron-count/paper.js"])
        css = tree["research/heron-count/paper.css"]
        self.assertNotIn("--bg:", css.split("@media print")[0])      # the colours of the page are the site's
        self.assertIn("--k-ink:", css)
        for f in ("index.html", "research/index.html", "llms.txt", "llms-full.txt"):
            self.assertIn(STATE, tree[f])
        self.assertEqual(tree["index.html"].count("research:start"), 1)

    def test_a_paper_with_one_version_speaks_of_no_other(self):
        paper = self.paper()
        del paper["full"]
        run = self.build([paper])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.facts()
        tree = {f: data.decode("utf-8", "ignore") for f, data in self.tree().items()}
        self.assertNotIn("research/heron-count/full/index.html", tree)
        self.assertIn('name="citation_pdf_url"', tree["research/heron-count/index.html"])
        for f in ("research/heron-count/index.html", "research/index.html"):
            self.assertIn("heron-count-short.pdf", tree[f])
            self.assertNotRegex(tree[f].lower(), "(short|full) version")
        self.assertNotIn("Full version", tree["llms.txt"])
        self.assertNotIn("heron-count/full", tree["sitemap.xml"])

    def test_the_list_may_choose_a_sentence_of_the_paper_and_no_other(self):
        self.build([self.paper() | {"answer": "A second sentence."}])
        self.assertIn('<p class="study-answer">A second sentence.</p>', (self.site / "research/index.html").read_text())
        run = self.build([self.paper() | {"answer": "Herons are the best birds."}])
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("not a sentence of the paper", run.stdout + run.stderr)

    def test_every_link_inside_the_pages_leads_somewhere(self):
        self.build([self.paper(), {k: v for k, v in self.paper("ink", "Ink: a study", "Ink dries.").items() if k != "full"}])
        for f in [p for p in self.tree() if p.startswith("research/") and p.endswith(".html")] + ["index.html"]:
            text = (self.site / f).read_text()
            if f == "index.html":       # its other links lead to pages of other repositories too
                text = re.search(r"<!-- research:start.*?<!-- research:end -->", text, re.S)[0]
            for link in re.findall(r'\b(?:href|src)="([^"]+)"', text):
                link = link.removeprefix("https://gallowforge.dev")
                if re.match(r"[a-z]+:", link):
                    continue
                path, _, anchor = link.partition("#")
                path = path.partition("?")[0]
                target = (self.site / path.lstrip("/") if path.startswith("/") else (self.site / f).parent / path) if path else self.site / f
                target = target / "index.html" if target.is_dir() else target
                self.assertTrue(target.is_file(), f"{f}: {link}")
                if anchor:
                    self.assertIn(f'id="{anchor}"', target.read_text(), f"{f}: {link}")

    def chart(self, state="Reference chart, not peer reviewed", small='<svg viewBox="0 0 343 9" class="n"><path d="M0 0h2"/></svg>', sheets=1, **more):
        folder = self.box / "tide-table"
        folder.mkdir(exist_ok=True)
        text = page("tide-table", "How high is the water?", "It was high at nine places.", state, "https://example.org/tides")
        body = ('<main id="main"><header class="wrap post-head"><p class="sect-no">Reference chart</p><h1>How high is the water?</h1><p class="sub">Nine places</p></header>'
                '<section class="wrap"><details id="north"><summary>North</summary></details></section><section class="wrap notes"><p>Again: https://example.org/tides</p></section></main>')
        text = re.sub(r"<main.*</main>", body, text, flags=re.S).replace("<body>", '<body><a href="tide-table.pdf">PDF</a><time datetime="2031-05-07">7 May 2031</time>')
        text = re.sub(r"  // A small label.*?\n.*?}\)", "})", text)
        (folder / "index.html").write_text(text)
        (folder / "tide-table.pdf").write_bytes(pdf([f"One. {state}"] * sheets))
        (folder / "social.png").write_bytes(png())
        (folder / "list.svg").write_text(small)
        return {"slug": "tide-table", "kind": "chart", "public": True, "state": state, "short": "tide-table", "data": "https://example.org/tides", **more}

    def test_a_chart_is_not_called_a_paper(self):
        entries = [self.chart(), self.paper()]
        run = self.build(entries)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.facts()
        there = self.tree()
        tree = {f: data.decode("utf-8", "ignore") for f, data in there.items()}
        mine = tree["research/tide-table/index.html"]
        for part in ('<a href="https://example.org/tides">https://example.org/tides</a>', "Cite this chart", "PDF, one page", '<details id="north">', '"TechArticle"', "<b>Reference chart, not peer reviewed</b>", '<p class="sub">Nine places</p>'):
            self.assertIn(part, mine)
        for part in ("ScholarlyArticle", "citation_title", "Cite this paper", "theme-seg'"):
            self.assertNotIn(part, mine)
        self.assertNotIn("theme-seg", tree["research/tide-table/paper.js"])
        self.assertIn("<dt>The chart</dt>", tree["research/index.html"])
        self.assertIn(">PDF, one page <", tree["research/index.html"])
        self.assertIn('<path d="M0 0h2"/>', tree["research/index.html"])
        self.assertIn("Cite this paper", tree["research/heron-count/index.html"])
        self.assertNotIn("papers <", re.search(r"<!-- research:start.*?<!-- research:end -->", tree["index.html"], re.S)[0])
        self.assertIn("<loc>https://gallowforge.dev/research/tide-table/</loc>", tree["sitemap.xml"])
        self.assertIn("nothing to change", self.build(entries).stdout)
        self.assertIn("nothing to change", self.run_tool("tools/build_research.py", "--frame").stdout)
        self.assertEqual(self.tree(), there)

    def test_a_chart_that_is_not_ready_does_not_go_out(self):
        for make, why in ((lambda: self.chart(public=True, small="<svg><script>1</script></svg>"), "one plain drawing"), (lambda: self.chart(sheets=2), "longer than one page"),
                          (lambda: self.chart(kind="poster"), "the one other kind"), (lambda: self.chart(full="tide-table"), "one version")):
            run = self.build([make()])
            self.assertIn(why, run.stderr)
            self.assertEqual(self.tree(), self.before)

    def test_a_second_run_changes_nothing(self):
        papers = [self.paper(), self.paper("ink", "Ink: a study", "Ink dries.")]
        self.build(papers)
        self.facts()
        done = self.tree()
        self.assertIn("nothing to change", self.build(papers).stdout)
        self.assertIn("nothing to change", self.run_tool("tools/build_research.py", "--frame").stdout)
        self.assertEqual(self.facts().stdout.strip(), "nothing changed")
        self.assertIn("articles, 0 files written", self.run_tool("tools/build_writing.py").stdout)
        self.assertEqual(self.tree(), done)

    def test_a_figure_one_can_handle_keeps_its_data_and_its_script(self):
        entry = self.paper()
        for f in self.box.glob("heron-count-*/index.html"):
            text = f.read_text().replace("</article>", '<script type="application/json">{"a":{"b":{}}}</script></article>')
            f.write_text(text.replace("</script>\n</body>", "</script>\n<script>\n(function(){ var slider = 7; })();\n</script></body>"))
        self.build([entry])
        self.assertIn('{"a":{"b":{}}}', (self.site / "research/heron-count/index.html").read_text())
        script = (self.site / "research/heron-count/paper.js").read_text()
        self.assertIn("var tip = 1;", script)
        self.assertIn("var slider = 7;", script)
        self.assertNotIn("theme-seg", script)

    def test_the_pages_follow_the_header_of_the_home_page(self):
        self.build([self.paper()])
        home = self.site / "index.html"
        home.write_text(home.read_text().replace(">Toolkit</a>", ">Tool kit</a>"))
        self.assertEqual(self.run_tool("tools/build_research.py", "--frame").returncode, 0)
        for f in ("research/index.html", "research/heron-count/index.html", "research/heron-count/full/index.html"):
            self.assertIn(">Tool kit</a>", (self.site / f).read_text())

    def test_a_picture_of_the_site_stands_under_the_head_of_the_short_version(self):
        entry = self.paper()
        pictures = self.site / "tools/research/pictures"
        pictures.mkdir(exist_ok=True)
        (pictures / "heron-count.html").write_text("<style>\n.lead { margin: 0; }\n</style>\n<figure class=\"wrap lead\">a kingfisher</figure>\n")
        self.assertEqual(self.build([entry]).returncode, 0)
        short, full = (self.site / f"research/heron-count/{f}index.html" for f in ("", "full/"))
        text = short.read_text()
        self.assertEqual((text.count("a kingfisher"), text.count(".lead { margin: 0; }")), (1, 1))
        self.assertLess(text.index(".lead { margin: 0; }"), text.index("</head>"))
        self.assertLess(text.index("</header>", text.index("post-head")), text.index("a kingfisher"))
        self.assertNotIn("a kingfisher", full.read_text())
        self.assertEqual(self.run_tool("tools/build_research.py", "--frame").returncode, 0)
        self.assertEqual(short.read_text(), text)                 # a second run does not hang a second picture
        (pictures / "heron-count.html").unlink()
        self.run_tool("tools/build_research.py", "--frame")
        self.assertNotIn("kingfisher", short.read_text())


if __name__ == "__main__":
    unittest.main()
