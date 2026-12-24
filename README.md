# gallowforge.dev

The source of [gallowforge.dev](https://gallowforge.dev) (gallowforge.github.io forwards to it): one page, written by hand, about what I build, the apps I have shipped, the tools I have open-sourced and how I work.

What is here is what the browser gets, unminified and readable:

- `index.html`: the page: capabilities, the apps (Repertory and Ethereal), the open-source tools, method, measurements, toolkit, background and contact
- `assets/style.css`: the styles, dark and light; the page follows the device's theme
- `assets/img/`: the app icons and screens, and in `tools/` straight captures of each open-source tool
- `assets/main.js`: the theme switch, the copy button, the stack in the first view and the section marker
- `assets/Ali-Husain-CV.pdf` and `assets/Ali-Husain-CV-plain.pdf`: the CV, designed and plain
- `llms.txt` and `llms-full.txt`: the same facts as plain text, short and whole, for readers that prefer it; the page carries them as JSON-LD too
- `data/identity.json`: the one file those facts are written in. `tools/identity.py` writes the JSON-LD, the two text files and the sitemap from it, and a workflow runs it four times a day to pick up new releases from GitHub and the App Store, so the versions on the site are never typed by hand
- `robots.txt` and `sitemap.xml`: every crawler is welcome
- `work/` and `ledger/`: old addresses, kept so that links to them land on the right part of the page
- `404.html`: the page for an address that does not exist

The terminal sessions shown beside the smaller tools are real output, copied from a run and trimmed, never written by hand.

There is no framework and no tracker, and the page sets no cookie. It follows your device's light or dark setting; the only thing it keeps is a theme you pick with the switch, on your own device.
