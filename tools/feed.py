#!/usr/bin/env python3
"""Write feed.xml, the Atom feed of the public studies, from research/papers.json. Run it after build_research.py."""
import json, pathlib, sys
from xml.sax.saxutils import escape

SITE = pathlib.Path(__file__).resolve().parent.parent
HOME = "https://gallowforge.dev/"


def feed(papers):
    day = lambda p: p["date"] + "T09:00:00Z"
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<feed xmlns="http://www.w3.org/2005/Atom">',
           "  <title>Ali Husain: research</title>", "  <subtitle>Small studies of what software really does, with data and programs.</subtitle>",
           f"  <id>{HOME}research/</id>", f'  <link href="{HOME}research/"/>', f'  <link rel="self" type="application/atom+xml" href="{HOME}feed.xml"/>',
           f"  <updated>{max(map(day, papers))}</updated>", f"  <author><name>Ali Husain</name><uri>{HOME}</uri></author>"]
    for p in papers:
        out += ["  <entry>", f"    <title>{escape(p['title'])}</title>", f"    <id>{escape(p['url'])}</id>", f'    <link href="{escape(p["url"])}"/>',
                f"    <published>{day(p)}</published>", f"    <updated>{day(p)}</updated>", f"    <summary>{escape(p['answer'])}</summary>", "  </entry>"]
    return "\n".join(out + ["</feed>", ""])


if __name__ == "__main__":
    new, path = feed(json.loads((SITE / "research/papers.json").read_text())), SITE / "feed.xml"
    if path.exists() and path.read_text() == new:
        sys.exit("nothing changed")
    path.write_text(new)
    print("feed.xml written")
