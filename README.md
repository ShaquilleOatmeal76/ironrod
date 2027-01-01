# Iron Rod

[![Tests](https://github.com/ShaquilleOatmeal76/ironrod/actions/workflows/ci.yml/badge.svg)](https://github.com/ShaquilleOatmeal76/ironrod/actions/workflows/ci.yml)
[![Security checks](https://github.com/ShaquilleOatmeal76/ironrod/actions/workflows/security.yml/badge.svg)](https://github.com/ShaquilleOatmeal76/ironrod/actions/workflows/security.yml)

A self-hosted scripture study app for a family: read the standard works, mark
them up, link verses to talks, keep study plans, share notes with each other
and keep a private, encrypted journal. It runs on your own server, and your
notes stay on your server.

> Dark, keyboard-friendly, and built to feel like a power tool.

## Status

| Phase | What | State |
|---|---|---|
| 1 | Foundation: repo, scripture data, reader | ✅ done |
| 2 | Markup: highlights, notes (rich editor), links | ✅ done |
| 3 | Finding things: command palette (⌘K), search, shortcuts | ✅ done |
| 4 | Talks & more: conference, BYU speeches, Come Follow Me, split view | ✅ done |
| 5 | Plans & goals: reading plans, tracker | ✅ done |
| 6 | Polish: graph view, phone layout, installable web app, offline reading | ✅ done |
| 7 | Family: accounts & invites, sharing (household / groups), feed with comments & reactions, encrypted journal | ✅ done |
| later | Store app (Capacitor wrapper): notifications, App Store/TestFlight | |

## Run it (Docker)

```bash
git clone git@github.com:ShaquilleOatmeal76/ironrod.git
cd ironrod
docker compose up -d --build
```

Open `http://<your-server>:8642`, or set up HTTPS over Tailscale so it can be
installed as an app on phones: see **[docs/ACCESS.md](docs/ACCESS.md)**. To let
family outside your home in without installing anything, put it on your own
domain with a Cloudflare Tunnel: **[docs/DOMAIN.md](docs/DOMAIN.md)** (no router
ports opened). Tailscale Funnel also works: **[docs/FUNNEL.md](docs/FUNNEL.md)**. Lock the server down in Tailscale first:
**[docs/TAILSCALE-POLICY.md](docs/TAILSCALE-POLICY.md)**. On first start it downloads the scripture
data (~8 MB) and loads it into `./data/ironrod.db`. That takes a few seconds.

**New to it?** The app has a built-in how-to guide (`/guide`, or your initials → Guide & help, or `g h`). New family members land on it right after joining.

**First visit:** the app asks you to create the first account. That account is
the admin. Then invite your family from **Family → Invite someone**. How
accounts, sharing and the journal work: **[docs/ACCOUNTS.md](docs/ACCOUNTS.md)**.

> **Upgrading from before accounts?** Pull, rebuild, open the app and run the
> setup screen. Everything already in the database (notes, highlights, links,
> plans) becomes the new admin's. Existing notes are shared with your household
> by default; change any of them to "Only me" from the note's edit button.

**Backups are automatic.** Every night Iron Rod copies the database into
`./data/backups` and keeps two weeks of copies. Those sit on the same disk, so
also pull them onto another machine: [docs/BACKUPS.md](docs/BACKUPS.md) has a
script and the restore steps. Everyone can also download their own notes as
Markdown from Account → Your data.

To update later:

```bash
git pull && docker compose up -d --build
```

## Develop

You need Python 3.12+ and Node 22+.

```bash
# terminal 1: API on :8000 (first run imports the scriptures)
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# terminal 2: web app on :5173 (proxies /api to :8000)
cd frontend
npm install
npm run dev
```

Tests: `cd backend && pip install pytest httpx && pytest`

### Automatic checks on GitHub

Every push runs `.github/workflows/ci.yml`: the backend tests, a type check and
build of the web app, and a start-up test of the hardened container (read-only,
no privileges, both data-folder ownerships). A green ✓ next to a commit means
all of that passed. Pull before you `docker compose up -d --build` on the
server, and only deploy green commits.

Once a week `security.yml` checks every library against the public lists of
known security holes (pip-audit, npm audit), and Dependabot
(`.github/dependabot.yml`) opens pull requests for updates. Merge those when
their checks are green.

## How it's built

```
ironrod/
├── backend/                 Python · FastAPI · SQLite
│   ├── app/
│   │   ├── main.py          app setup; serves /api and the built web app
│   │   ├── db.py            connection + migration runner
│   │   ├── migrations/      numbered .sql files, run once each, in order
│   │   ├── refs.py          "alma 32:21", "Genesis 1–2; Moses 2–3" -> verse ranges
│   │   ├── importers/       fetch + parse conference, Come Follow Me, BYU; background jobs
│   │   └── routers/         API endpoints: library, markup, search, docs, plans, graph
│   ├── scripts/             import_scriptures.py, import_content.py
│   └── tests/
├── frontend/                SvelteKit (Svelte 5) · built as a single-page app
│   ├── static/              icons + manifest (installable web app)
│   └── src/
│       ├── app.css          theme tokens: every color and font lives here
│       ├── service-worker.js  offline cache for the app and what you've read
│       ├── lib/             shared state, API client, components
│       └── routes/          read, doc, library, split, plans, notes, search, graph
├── docs/ACCESS.md           HTTPS over Tailscale, installing on phones
├── docs/DOMAIN.md           your own domain through a Cloudflare Tunnel
├── docs/LANDING.md          the public landing page and request-access form
├── site/                    the landing page (static, Cloudflare Pages)
├── docs/BACKUPS.md          nightly backups, pulling copies off-server, restoring
├── Dockerfile               builds the web app, then bundles it with the API
└── docker-compose.yml
```

A few ideas worth knowing:

- **One container, one port.** FastAPI answers `/api/*` and serves the built
  web app for everything else, so there's no separate web server to run.
- **Migrations, not edits.** To change the database, add
  `backend/app/migrations/002_something.sql`. It runs once on next start. Never
  edit a migration that has already run.
- **Global verse ids.** Every verse has a sequential id across the whole canon,
  so a range like *Alma 32:21–28* is just `id BETWEEN a AND b`. Highlights,
  notes and links will all point at ranges like this.
- **Notes are sanitized on the server.** Notes are rich text (HTML), and HTML
  from a browser is untrusted. Every note goes through an allowlist sanitizer
  (`backend/app/notes_html.py`) so a `<script>` can never be saved and run in
  someone else's browser (stored XSS). There's a test that tries.
- **A reference parser.** `backend/app/refs.py` turns `1 ne 3:7`, `D&C 4:2-4`
  or `heb 11` into verse id ranges, and back into labels. `@` references in
  notes, the link box, and (soon) the command palette all use it.
- **Search that can't be broken.** SQLite's full-text search has its own query
  language, so `backend/app/search.py` rebuilds every query from plain words
  and "quoted phrases" — a stray `"` or `NOT` can't cause an error. The index
  uses the Porter stemmer, so `believe` also finds `believed` and `believing`.
  Matches come back as `[{text, hit}]` pieces rather than HTML, so the UI
  highlights them without ever rendering markup.
- **Commands register themselves.** `frontend/src/lib/commands.svelte.js` holds
  the palette's command list. The layout adds global ones; the reader adds
  verse commands (highlight, note, copy) while it's open.
- **Shared reading state.** `frontend/src/lib/reader.svelte.js` holds what's
  open and selected. The header, sidebar and status bar all read from it.

## What's in it

- **Reader** for the standard works, with meaning-based highlights (each person
  names and colors their own, up to 9, keys 1–9), rich notes (`@verse`
  references, `#tags`) and two-way links. Select several verses (shift-click /
  shift+j·k, or Select more on phones) to highlight, note or copy them together.
- **Highlights page:** every verse you've marked, by label, book or words, in
  scripture order or newest first; relabel, remove, or copy the list.
- **Reading settings** (text size, line spacing, column width) and a
  **customizable sidebar** (drag to reorder, hide items), saved per person.
- **Talks & lessons:** import General Conference (any session since 1971),
  Come Follow Me (with each week's dates and reading) and BYU speeches from
  the Library page. Read, highlight and note them like scripture.
- **Split view:** scripture on one side, a talk on the other. Select verses
  (shift-click for a range) and a paragraph, then press ↵ to link them.
- **Plans:** "read X by a date" (picks your daily chapters and adjusts if you
  fall behind) or "follow Come Follow Me". Today's checklist, weekly goals,
  streak and a six-month heatmap. Press `m` at the end of a chapter to mark it read.
- **Graph:** everything you've connected, as a web you can explore.
- **Command palette** (⌘K) and full-text search over scripture, talks and notes.
- **Family:** username/password accounts, invite links, households, and
  groups that reach across households (e.g. "Siblings"). Every note is
  *Only me*, *your household*, or *chosen groups*. Highlights and plans stay
  personal.
- **Family feed:** shared notes, links and milestones (finished a book, 30-day
  streak…) from the people you share with, with comments and reactions.
- **Journal:** one entry per day with the same rich editor, encrypted at rest
  (AES-256-GCM) with a key only your password or recovery key can unlock.
  Admins can't read it.
- **Installable web app:** works on phones with a bottom tab bar, installs to
  the home screen over HTTPS, and keeps what you've read available offline.

## Importing talks and lessons

Use **Add content** in the app (account menu, admins only), or the command line:

```bash
docker compose exec ironrod python -m scripts.import_content conference 2024 10
docker compose exec ironrod python -m scripts.import_content conference-range 2015 2026
docker compose exec ironrod python -m scripts.import_content cfm 2026
docker compose exec ironrod python -m scripts.import_content byu https://speeches.byu.edu/talks/<speaker>/<title>/
```

Importers wait a second between requests, identify themselves, skip anything
already imported, and keep everything in your own database. They read the
Gospel Library's own web pages (the Church retired its content API in
December 2026) and BYU's speech pages; if either site changes its markup, the parsers in
`backend/app/importers/parse.py` are where to look.

## API

| Method | Path | Returns |
|---|---|---|
| GET | `/api/volumes` | volumes → books → chapter counts |
| GET | `/api/read/{volume}/{book}/{chapter}` | verses + prev/next chapter |
| GET | `/api/health` | `{"status": "ok"}` |
| GET | `/api/refs/resolve?q=alma 32:21` | verse range for a typed reference |
| GET | `/api/refs/suggest?q=` | autocomplete for `@` references |
| GET | `/api/annotations/{volume}/{book}/{chapter}` | per-verse highlight + note/link counts |
| GET | `/api/verses/{id}` | one verse: highlight, notes, links |
| PUT | `/api/highlights` | highlight a verse range with one of your labels (or clear it) |
| GET/POST · PATCH/DELETE · PUT | `/api/highlight-labels` · `/api/highlight-labels/{id}` · `/api/highlight-labels/order` | your highlight labels |
| GET | `/api/highlights?label_id=&volume=&book=&source=&sort=&q=` | your highlights, with filter counts |
| PATCH | `/api/me/prefs` | reading settings, sidebar layout |
| GET/POST | `/api/notes` | search/filter notes · create a note |
| PATCH/DELETE | `/api/notes/{id}` | edit · delete |
| GET | `/api/tags` | tags with counts |
| POST/DELETE | `/api/links`, `/api/links/{id}` | link two verses · remove |
| GET | `/api/search?q=&scope=&kinds=&limit=&offset=` | reference, books, verses, notes, tags and talks in one call |
| GET | `/api/library`, `/api/collections/{id}`, `/api/docs/{id}` | talks & lessons |
| GET | `/api/paras/{id}` · PUT `/api/para-highlights` · POST/DELETE `/api/para-links` | paragraph markup |
| POST | `/api/import` · GET `/api/import/jobs` | start an import · progress |
| GET | `/api/cfm/week?on=` | this week's Come Follow Me lesson |
| POST | `/api/read-log` · GET `/api/read-log/{volume}/{book}/{chapter}` | mark read · status |
| GET/POST/DELETE | `/api/plans`, `/api/plans/preview`, `/api/plans/{id}` | reading plans |
| GET | `/api/stats` · PUT `/api/goals` | streak, week, goals, heatmap |
| GET | `/api/graph?verse_id=&para_id=&depth=` | the study graph |
| GET · POST | `/api/auth/status` · `/api/auth/setup` · `/api/auth/login` · `/api/auth/logout` | sign-in |
| GET/PATCH · POST | `/api/me` · `/api/me/password` | your account |
| GET | `/api/people` · `/api/groups` (POST/PUT/DELETE) | households & groups |
| POST/GET/DELETE | `/api/invites` · GET/POST `/api/join/{token}` | invite links (admin) |
| PATCH · POST | `/api/admin/users/{id}` · `/api/admin/users/{id}/reset-password` | admin tools |
| POST | `/api/auth/login/verify` | second sign-in step (authenticator or recovery code) |
| POST | `/api/me/2fa/setup` · `/enable` · `/disable` · `/recovery-codes` | two-step sign-in |
| GET · DELETE · POST | `/api/me/sessions` · `/api/me/sessions/{id}` · `/api/me/sessions/sign-out-others` | your devices |
| GET | `/api/admin/security-log` · `/api/me/security-log` | security log (admin: all; you: your own) |
| GET | `/api/feed?before=` | family feed |
| GET/POST · DELETE | `/api/notes/{id}/comments` · `/api/comments/{id}` | comments |
| POST | `/api/notes/{id}/reactions` | toggle a reaction |
| POST | `/api/journal/setup` · `/unlock` · `/lock` · `/recovery-key` | journal key |
| GET · GET/PUT | `/api/journal/days` · `/api/journal/search` · `/api/journal/{day}` | journal entries |

Everything except `/api/auth/*`, `/api/join/*` and `/api/health` needs a
signed-in session, and every change (POST/PUT/PATCH/DELETE) must send the
header `x-ironrod: 1` (a CSRF guard; the web app does this for you).

Interactive API docs are off by default (they'd show the whole API to anyone). To turn them on while developing, set `IRONROD_API_DOCS=1` and open `/docs`.

## Keyboard

Press `?` in the app for the full list.

| Key | Action |
|---|---|
| `⌘K` / `Ctrl K` or `/` | command palette: go to a verse, search, run commands |
| `j` / `k` (or ↓ / ↑) | next / previous verse |
| `]` / `[` | next / previous chapter |
| `esc` | clear selection |
| `1` … `9` | highlight with your labels (press again to clear) |
| `⇧j` / `⇧k` or shift-click | select several verses |
| `n` | write a note on the selected verse |
| `l` | link the selected verse to another |
| `y` | copy the verse with its reference |
| `m` | mark the chapter as read |
| `s` | (in a talk) open it in split view |
| `g` then `p` / `t` / `v` / `g` | plans · talks & lessons · split view · graph |
| `g` then `f` / `j` | family feed · journal |
| `g` then `n` | all notes |
| `g` then `m` | my highlights |
| `g` then `s` | search page |
| `g` then `r` | back to reading |
| `⌘/Ctrl + Enter` | save a note |

In the palette, start with `>` for commands only or `#` for tags; `tab` switches between all · verses · notes · commands.

In a note, type `@` for a verse (`@heb 11:1`) and `#` for a tag (`#faith`).

## Content & copyright

- **Scripture text** (KJV Bible, Book of Mormon, D&C, Pearl of Great Price)
  comes from the public-domain
  [LDS Documentation Project](https://scriptures.nephi.org/).
- **Conference talks and other Church content** (phase 4) are copyrighted by
  Intellectual Reserve, Inc. Iron Rod will fetch them for personal study on your
  own server. They are stored in `data/` and are **never committed** to this
  repo (see `.gitignore`).

This project is not affiliated with The Church of Jesus Christ of Latter-day Saints.
