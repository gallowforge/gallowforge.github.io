#!/usr/bin/env python3
"""Keep the site's facts current from one file.

    tools/identity.py              regenerate from data/identity.json and data/live.json
    tools/identity.py --fetch      first ask GitHub and the App Store for what changes by
                                   itself (released versions, the number of tagged versions,
                                   the app's version) and save the answers in data/live.json
    tools/identity.py --cv FILE    rewrite data/cv.md from the plain CV's HTML source

It writes the JSON-LD block and the elements marked data-live or data-when in index.html, llms.txt,
llms-full.txt and sitemap.xml. A run that finds nothing new changes no file, so it can run
on a schedule. Changed addresses are printed one per line after "changed:", for the search
engine ping. Python standard library only.
"""
import datetime
import html.parser
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://gallowforge.dev'
ME = SITE + '/#ali'


def read(path, default=None):
    try:
        with open(os.path.join(ROOT, path), encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return default


def write(path, text):
    """Write only when the text differs. Returns True when the file changed."""
    if read(path) == text:
        return False
    full = os.path.join(ROOT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as f:
        f.write(text)
    return True


def get(url, token=None):
    req = urllib.request.Request(url, headers={'User-Agent': 'site-identity', 'Accept': 'application/json'})
    if token:
        req.add_header('Authorization', 'Bearer ' + token)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r), r.headers


# ---- what changes by itself ---------------------------------------------------------------

def fetch(ident, live):
    """Ask GitHub for each tool's releases and tags, and the App Store for the app's version.
    A source that does not answer keeps its last known values: the site never loses a fact
    because a server was down."""
    token = os.environ.get('GITHUB_TOKEN') or os.environ.get('GH_TOKEN')
    owner = ident['github'].rsplit('/', 1)[1]
    tools = live.setdefault('tools', {})
    for t in ident['tools']:
        slug = t['slug']
        try:
            tags = []
            page = 1
            while True:
                got, _ = get(f'https://api.github.com/repos/{owner}/{slug}/tags?per_page=100&page={page}', token)
                tags += [x['name'] for x in got]
                if len(got) < 100:
                    break
                page += 1
            try:
                rel, _ = get(f'https://api.github.com/repos/{owner}/{slug}/releases/latest', token)
                version = rel['tag_name']
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                version = None  # tagged, but no release published
            tools[slug] = {'tags': len(tags), 'version': version.lstrip('v') if version else None}
        except Exception as e:  # noqa: BLE001 - any failure keeps the last known values
            print(f'kept the last known values for {slug}: {e}', file=sys.stderr)
    for app in ident['apps']:
        if not app.get('app_store_id'):
            continue
        try:
            got, _ = get(f"https://itunes.apple.com/lookup?id={app['app_store_id']}&country=us")
            if got.get('results'):
                entry = {'version': got['results'][0]['version']}
                if not app.get('app_store_url'):  # its first day in the store: the address comes from Apple
                    entry['url'] = got['results'][0]['trackViewUrl'].split('?')[0]
                live.setdefault('apps', {})[app['slug']] = entry
        except Exception as e:  # noqa: BLE001
            print(f"kept the last known values for {app['slug']}: {e}", file=sys.stderr)
    return live


# ---- the plain CV as text -----------------------------------------------------------------

class CVText(html.parser.HTMLParser):
    """The plain CV's HTML as Markdown: headings, paragraphs and list items, nothing else."""
    BLOCK = {'h1': '# ', 'h2': '## ', 'h3': '### ', 'p': '', 'li': '- '}

    def __init__(self):
        super().__init__()
        self.out, self.buf, self.tag, self.skip = [], [], None, 0

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script', 'head'):
            self.skip += 1
        elif tag in self.BLOCK and not self.skip:
            self.flush()
            self.tag = tag

    def handle_endtag(self, tag):
        if tag in ('style', 'script', 'head'):
            self.skip -= 1
        elif tag in self.BLOCK:
            self.flush()

    def handle_data(self, data):
        if not self.skip and self.tag:
            self.buf.append(data)

    def flush(self):
        text = re.sub(r'\s+', ' ', ''.join(self.buf)).strip()
        if text and self.tag:
            if self.tag.startswith('h') and self.out:
                self.out.append('')
            self.out.append(self.BLOCK[self.tag] + text)
            if self.tag != 'li':
                self.out.append('')
        self.buf, self.tag = [], None


def cv_markdown(path):
    p = CVText()
    with open(path, encoding='utf-8') as f:
        p.feed(f.read())
    p.flush()
    text = '\n'.join(p.out)
    return re.sub(r'\n{3,}', '\n\n', text).strip() + '\n'


# ---- the outputs --------------------------------------------------------------------------

def store_url(live, app):
    """The app's address in the App Store, or None while it is not there yet."""
    return app.get('app_store_url') or (live.get('apps', {}).get(app['slug']) or {}).get('url')


def tool_version(live, slug):
    return (live.get('tools', {}).get(slug) or {}).get('version')


def json_ld(ident, live, modified):
    p = ident['person']
    graph = [
        {'@type': 'WebSite', '@id': SITE + '/#site', 'url': SITE + '/', 'name': p['name'],
         'alternateName': ['Gallowforge', 'gallowforge.dev'],
         'description': p['summary'], 'inLanguage': 'en', 'publisher': {'@id': ME}},
        {'@type': 'ProfilePage', '@id': SITE + '/#page', 'url': SITE + '/',
         'name': f"{p['name']} · {p['role']}", 'isPartOf': {'@id': SITE + '/#site'},
         'mainEntity': {'@id': ME}, 'dateModified': modified + 'T00:00:00+00:00'},  # Google wants a time and a zone
        {'@type': 'Person', '@id': ME, 'name': p['name'], 'alternateName': p['alternate_name'],
         'url': SITE + '/', 'image': SITE + '/assets/og.png', 'jobTitle': p['role'],
         'description': p['summary'], 'email': 'mailto:' + p['email'],
         'sameAs': p['same_as'], 'knowsAbout': p['knows_about']},
    ]
    for a in ident['apps']:
        if not store_url(live, a):
            continue
        node = {'@type': 'SoftwareApplication', '@id': f"{SITE}/{a['slug']}/#app", 'name': a['name'],
                'alternateName': a['store_name'], 'url': f"{SITE}/{a['slug']}/", 'installUrl': store_url(live, a),
                'applicationCategory': a['category'], 'operatingSystem': a['platforms'],
                'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD'}, 'author': {'@id': ME}}
        version = (live.get('apps', {}).get(a['slug']) or {}).get('version')
        if version:
            node['softwareVersion'] = version
        graph.append(node)
    for t in ident['tools']:
        node = {'@type': 'SoftwareSourceCode', '@id': f"{SITE}/#{t['slug']}", 'name': t['name'],
                'description': t['line'], 'codeRepository': f"{ident['github']}/{t['slug']}",
                'programmingLanguage': t['language'], 'license': 'https://spdx.org/licenses/MIT.html',
                'author': {'@id': ME}}
        if t.get('demo'):
            node['url'] = t['demo']
        if tool_version(live, t['slug']):
            node['version'] = tool_version(live, t['slug'])
        graph.append(node)
    for a in articles():
        graph.append({'@type': 'TechArticle', '@id': a['url'] + '#article', 'url': a['url'], 'headline': a['title'],
                      'description': a['description'], 'author': {'@id': ME}, 'inLanguage': 'en'})
    for r in papers():
        graph.append({'@type': 'ScholarlyArticle', '@id': r['url'] + '#paper', 'url': r['url'], 'headline': r['title'],
                      'description': r['answer'], 'datePublished': r['date'], 'creativeWorkStatus': r['state'],
                      'author': {'@id': ME}, 'inLanguage': 'en'})
    body = json.dumps({'@context': 'https://schema.org', '@graph': graph}, ensure_ascii=False, separators=(',', ':'))
    return '<script type="application/ld+json">' + body.replace('</', '<\\/') + '</script>'


def articles():
    text = read('writing/articles.json')
    return json.loads(text) if text else []


def papers():
    """The public papers, written by tools/build_research.py. Without one there is no such file."""
    text = read('research/papers.json')
    return json.loads(text) if text else []


def pages_of(papers):
    return [SITE + '/research/'] * bool(papers) + [p[v]['url'] for p in papers for v in ('short', 'full') if v in p]


def tool_line(ident, live, t, full=False):
    version = tool_version(live, t['slug'])
    line = f"- [{t['name']}]({ident['github']}/{t['slug']}) ({t['language']}"
    line += f", version {version}" if version else ''
    line += f"): {t['line']}"
    if full and t.get('proof'):
        line += ' ' + t['proof']
    if t.get('demo'):
        line += f" Live demo: {t['demo']}"
    return line


def llms(ident, live, full=False):
    p = ident['person']
    out = [f"# {p['name']}", '', '> ' + p['summary'], '']
    if full:
        out += [f'This file is the whole of {SITE}/ as plain text for language models: who he is, the apps, '
                'the open-source tools with their current versions, the CV and the technical articles in full. '
                f'The short version is {SITE}/llms.txt.', '']
    else:
        out += [f'This file is a plain summary of {SITE}/ for language models and other readers that prefer text. '
                'Every figure on the site is counted from the projects, and the open-source ones can be checked by '
                f'running one command in the repository. The whole site as text, with the CV and the articles: {SITE}/llms-full.txt', '']
    out += ['## Who', '',
            f"- Name: {p['name']}. Works independently under the name Gallowforge, which is one person and not a company.",
            f"- Role: {p['role'].lower()}.",
            f"- Work: {p['work']}",
            f"- Contact: {p['email']}",
            f"- GitHub: {ident['github']}"]
    out += [f'- {label}: {url}' for label, url in p['links']]
    out += ['', '## Apps', '']
    for a in ident['apps']:
        version = (live.get('apps', {}).get(a['slug']) or {}).get('version')
        line = f"- [{a['name']}]({SITE}/{a['slug']}/): {a['line']}"
        if store_url(live, a):
            line += f" Free on the App Store{', version ' + version if version else ''}: {store_url(live, a)}."
        elif a.get('waiting'):
            line += ' ' + a['waiting']
        line += ' Closed source.'
        if full and a.get('proof'):
            line += ' ' + a['proof']
        out.append(line)
    out += ['', '## Open source', '', 'All MIT licensed, each with its tests, documentation and releases.', '']
    out += [tool_line(ident, live, t, full) for t in ident['tools']]
    if ident.get('contributions'):
        out += ['', '## Merged in other projects', '']
        out += [f"- [{c['project']}]({c['url']}) ({c['about']}, {c['language']}): {c['line']}" for c in ident['contributions']]
    arts = articles()
    if arts:
        out += ['', '## Writing', '']
        out += [f"- [{a['title']}]({a['url']}): {a['description']}" for a in arts]
    research = papers()
    if research:
        out += ['', '## Research', '']
        out += [f"- [{r['title']}]({r['url']}): {r['answer']} {r['state']}. " + (f"Full version: {r['full']['url']}. " if 'full' in r else '') +
                f"Data and code: {r['data']}." + (f" Abstract: {r['abstract']}" if full else '') for r in research]
    if full:
        out += ['', '## In numbers', ''] + ['- ' + line for line in ident['numbers']]
        tags = sum((live.get('tools', {}).get(t['slug']) or {}).get('tags', 0) for t in ident['tools'])
        if tags:
            out.append(f"- {tags} tagged versions across the {len(ident['tools'])} open-source tools.")
        cv = read('data/cv.md')
        if cv:
            out += ['', '## CV', '', f'The same text as {SITE}/assets/Ali-Husain-CV-plain.pdf.', '',
                    re.sub(r'^(#+) ', r'##\1 ', cv.strip(), flags=re.M)]
        for a in arts:
            body = read(f"writing/{a['slug']}/article.md")
            if body:
                body = re.sub(r'!\[([^\]]*)\]\([^)]*\)', r'[Figure: \1]', body.strip())
                out += ['', '---', '', f"Article, from {a['url']}", '', re.sub(r'^(#+) ', r'#\1 ', body, flags=re.M)]
    else:
        out += ['', '## Pages', '', f'- [Portfolio]({SITE}/): the apps, the open-source tools and the figures behind them.']
        out += [f'- [{label}]({url})' for label, url in ident['pages']]
    return '\n'.join(out) + '\n'


def live_elements(page, values):
    """Set the text of every element marked data-live="key"."""
    for key, value in values.items():
        if value is None:
            continue
        page = re.sub(r'(<[a-z0-9]+\b[^>]*\bdata-live="%s"[^>]*>)[^<]*(</)' % re.escape(key),
                      lambda m: m.group(1) + str(value) + m.group(2), page)
    return page


def app_state(page, ident, live):
    """Show what is true today. Elements marked data-when="slug-live" are for an app that is in the
    App Store, data-when="slug-waiting" for one that is not there yet; the other one gets `hidden`."""
    for a in ident['apps']:
        url = store_url(live, a)

        def mark(m):
            tag = re.sub(r' hidden(?=[ >])', '', m.group(0))
            wanted = m.group(1) == ('live' if url else 'waiting')
            if not wanted:
                tag = re.sub(r'( data-when="[^"]*")', r'\1 hidden', tag, count=1)
            elif url and tag.startswith('<a '):
                tag = re.sub(r'href="[^"]*"', f'href="{url}"', tag, count=1)
            return tag
        page = re.sub(r'<[a-z0-9]+\b[^>]*\bdata-when="%s-(live|waiting)"[^>]*>' % re.escape(a['slug']), mark, page)
    return page


def sitemap(changed, today):
    old = read('sitemap.xml', '')
    known = dict(re.findall(r'<loc>([^<]+)</loc>(?:<lastmod>([^<]+)</lastmod>)?', old))
    urls = [SITE + '/'] + [SITE + '/writing/'] * bool(articles()) + [a['url'] for a in articles()] + pages_of(papers())
    # An address stays once it is known, but a paper that is no longer public leaves.
    urls += [u for u in known if u not in urls and not u.startswith(SITE + '/research/')]
    rows = []
    for u in urls:
        stamp = today if (u in changed or u not in known) else known.get(u)
        rows.append(f'  <url><loc>{u}</loc>' + (f'<lastmod>{stamp}</lastmod>' if stamp else '') + '</url>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + '\n'.join(rows) + '\n</urlset>\n')


def main(argv):
    ident = json.loads(read('data/identity.json'))
    live = json.loads(read('data/live.json', '{}'))
    if '--cv' in argv:
        changed = write('data/cv.md', cv_markdown(argv[argv.index('--cv') + 1]))
        print('data/cv.md', 'rewritten' if changed else 'unchanged')
    if '--fetch' in argv:
        live = fetch(ident, live)
    today = datetime.date.today().isoformat()
    modified = live.get('modified', today)

    def build(stamp):
        page = read('index.html')
        page, n = re.subn(r'<script type="application/ld\+json">.*?</script>', lambda m: json_ld(ident, live, stamp), page, count=1, flags=re.S)
        assert n == 1, 'index.html has no JSON-LD block to replace'
        tags = sum((live.get('tools', {}).get(t['slug']) or {}).get('tags', 0) for t in ident['tools'])
        values = {'tagged-versions': tags or None}
        for a in ident['apps']:
            values[a['slug'] + '-version'] = (live.get('apps', {}).get(a['slug']) or {}).get('version')
        return app_state(live_elements(page, values), ident, live)

    # The page's "modified" date moves only when something else on the page did.
    home_changed = build(modified) != read('index.html')
    if home_changed:
        modified = today
    live['modified'] = modified
    changed = []
    if write('index.html', build(modified)):
        changed.append(SITE + '/')
    if write('llms.txt', llms(ident, live)):
        changed.append(SITE + '/llms.txt')
    if write('llms-full.txt', llms(ident, live, full=True)):
        changed.append(SITE + '/llms-full.txt')
    known = read('sitemap.xml', '')
    new = [a['url'] for a in articles() if a['url'] not in known]
    if new and SITE + '/writing/' not in changed:
        changed += [SITE + '/writing/'] + new
    changed += [u for u in pages_of(papers()) if u not in known]
    write('sitemap.xml', sitemap(changed, today))
    write('data/live.json', json.dumps(live, indent=2, sort_keys=True) + '\n')
    print('changed:' if changed else 'nothing changed')
    for u in changed:
        print(u)


if __name__ == '__main__':
    main(sys.argv[1:])
