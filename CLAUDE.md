# quizjet.app — Claude Code Project Guide

Static website of the QuizJet Telegram bot, published by GitHub Pages. Python 3.13 build scripts, no
framework, no npm. The bot itself lives in `CambelFatih/quizjet-bot`; this repo only reads its public
Discover export.

## Build and checks

```
python scripts/build_locales.py            # regenerates the 18 landing pages, legal pages, 404.html, sitemap.xml — commit the output
python scripts/build_locales.py --check    # ...and these four are the gate: run all before a PR
python scripts/check_seo.py
python scripts/test_build_discover.py
python scripts/test_build_news.py
python scripts/build_discover.py --out /tmp/site [--export export.json]   # the deployable artifact, outside the repo
```

CI runs the four checks on push to `main` only (owner decision 2026-11-04: a PR triggers nothing), then
`deploy.yml` publishes. **Merged = deployed** here, unlike the bot. The daily run (02:41 UTC) also pulls
the Discover catalog. **News generation is off** (owner decision 2026-11-11, OpenAI cost): no workflow
runs `build_news.py --generate`; the committed editions stay published.

## URL rule — path segments are English, never localized

- Every section has one English name: `/discover/`, `/books/<slug>/`, `/news/<date>/`, `/q/<key>/`, `/library/<slug>/`,
  `privacy.html`, `terms.html`, `support.html`. The language is only a prefix (`/tr/`, `/pt-br/`); the
  rest of the address is identical in all 18 languages. **UI text is localized through
  `_data/locales.json`; paths are not.**
- The allowed names live in `build_discover.ROUTES` and nowhere else; `test_build_discover.py` pins the
  built tree against that set and `check_seo.py` rejects a link to any other generated route. A new
  section = one English name added to `ROUTES`.
- The site launched with Turkish names (`kesfet`, `kitaplar`, `haberler`, fixed 2026-11-06).
  `build_discover.LEGACY_ROUTES` keeps a redirect page at every old address (search engines, shared
  links). Never reuse those names, never drop the redirects.
- A quiz page exists ONCE, in the quiz's own language (the export's `language`, bot decision 2026-11-08):
  `/<route>/q/<key>/`, or `/q/<key>/` for English, a language the site lacks and an unknown one. `/q/<key>/` always
  exists (the page or a redirect to it) and `404.html` forwards an old `/<other>/q/<key>/` copy there. Each
  `/<route>/discover/` lists its own language first; "All languages" shows the rest. An export without `language`
  (a bot older than the field) builds the old way, every quiz in every language. A wrong `language` from the
  bot (it is the creator's bot language for a hand-written quiz) is corrected in `_data/discover-languages.json`
  (key → code, wins over the export; owner 2026-12-05: two Hindi quizzes listed as English).
- The reader loads chapters from `D.base` (`/books/<slug>/<n>.json`, `/news/<date>/<n>.json`); a path
  typed anywhere else is a bug.

## Where things live

| What | Source | Output |
|---|---|---|
| Landing page | `_includes/index.template.html` (Turkish placeholder text, `data-copy` keys) + `_data/locales.json` | `<route>/index.html`, committed |
| Legal pages | `_legal/<en\|tr>/*.html` + `_data/legal.json` (bump `updated`) | `privacy.html` etc., committed; other languages link to English |
| Discover | the bot's `GET /public/discover/export` (secret `QUIZJET_EXPORT_TOKEN`) | built at deploy time, never committed (a quiz taken out of Discover must vanish) |
| Books | `_data/books.json` + `_data/books/<slug>.json` (`scripts/import_gutenberg.py`, Project Gutenberg); `chapterQuizzes` links a chapter to its Library pack (`build_library.telegram_key(pack_id)`; Sherlock Holmes: one quiz per story, 2026-11-29) | `/books/`, chapters as `/books/<slug>/<n>.json` |
| Book voice | `scripts/build_audio.py`, run by hand on the session machine, **never on GitHub Actions** (owner 2026-12-06: cost) (owner 2026-12-06: the device voices sounded poor): Kokoro-82M (open weights, Apache-2.0, run locally, no API cost), voice `bf_emma`, one file per chapter (sentence by sentence with fixed gaps, so the start seconds are exact) and one per word of every book, **Opus 32 kbit/s in WebM** (owner 2026-12-06: half of MP3 64k, PESQ 4.44 vs 4.41; iPhones before iOS 17.4 get the device voice via `canPlayType`); on R2 `quizjet-public` (`cdn.quizjet.app/audio/books/<slug>/<n>.webm`, `audio/words/<word>.webm`). The seconds and a hash of the text are `_data/audio/<slug>.json`, written by `--upload` only for files it read back from the CDN (always safe to commit); a run resumes from it; `--upload` refuses to pass 9 GB on the R2 account (both buckets share the free 10 GB); `build_books` refuses a recording of another text. All 32 books are recorded: 927 chapters, recording completed 2026-12-09. The reader falls back to the device voice for anything without a file | chapter JSON `"a"` |
| News | `_data/news/<date>.json`; generation **off since 2026-11-11** (owner decision), the committed editions stay (`scripts/build_news.py`) | `/news/`, `/news/<date>/` |
| Reader | `assets/reader.js`, `assets/reader.css` (books and news share it; copy keys `bk*`, `nw*`) | |
| Fonts, icons | `assets/fonts/` (DM Sans variable + Manrope 700, SIL OFL; the 18 language flags as a Twemoji Country Flags subset, CC-BY 4.0; declared in `styles.css`; no third-party request), `assets/og-image.png` 1200×630, `assets/apple-touch-icon.png`, `manifest.webmanifest`; pictures made with OpenAI `gpt-image-2.6-sunburst` (2026-12-01), never with text in them (18 languages): `assets/shelves/<shelf or MKQA topic id>.webp` 96 px (`build_library.art`, else the emoji) and `assets/books/<slug>.webp` 240×360 behind the HTML title (`build_books.cover`, else the CSS gradient) | |
| Library | `_data/library.json` = the bot's Shelves bundle (`build_packs.py --export ../quizjet/_data/library.json` in `quizjet-sentetik-veri`, the same file as the bot's `Presentation/WebHook/Shelves/shelves.json`) → `scripts/build_library.py`; player `assets/library.js` (copy keys `lb*`, imported from the bot's `miniapp.ui.shelves.*`/`miniapp.ui.play.*`) | `/library/` in 18 languages, laid out like the miniapp (`kutuphane.html`): two tabs (owner decision 2026-11-16) — Trivia (`lbTabTrivia`: Open Trivia DB's seven shelves, a shelf at `#<shelf>` with level and topic filters) and Curious Questions (`lbShelf_mkqa`: MKQA's eight topics, `lbTopic_*`, a topic at `#mkqa-<topic>` with a level filter); `#curious` opens the second tab, the last tab is remembered, each shelf credits its own sources for the chosen quiz language (owner 2026-11-29: a credit per tab put Open Trivia DB under the books shelf; the root lists shelves, so it carries no credit), and filter values of other languages are hidden. QuizJet's own questions (source `synthetic`: the Turkish ATAM series, owner decision 2026-11-28; the English quizzes on the books of `/books/`, shelf `books`, owner 2026-11-29) are credited "© QuizJet" and never name the books they were researched from. A video question (shelf `math`, QuizJet Studio's
wordless videos, owner 2026-11-29; `video`: `question`/`solution`/`poster` in the bundle) plays its question clip with the
question and its solution clip after the answer, then waits for Next (owner 2026-12-03: no auto-advance); the clips are served from Cloudflare R2 since 2026-12-01 (`https://cdn.quizjet.app/video/<topic>/`, public bucket `quizjet-public`); the first copies stay in `assets/video/<topic>/` (`logarithm/`, `kpss/`) because quizzes the bot already imported keep that URL — never delete them. A pack page ONCE, in its language (`/library/<slug>/`, `/tr/library/<slug>/`): the quiz's home with Play here / Start privately / Start in a group (the start code is the bot's own, `build_library.telegram_key`, pinned against .NET), and the player like `oyna.html` (30 s, auto next, Previous/Next, result list), nothing sent. Built at deploy; a retired pack vanishes with the next export |
| Order of sections | owner decision 2026-11-15: the Library comes first — first link in every menu (`build_locales.render_legal_page`, `build_discover.shell`, the template, the 404 page), the hero's second link and the first landing card. Discover stays, second, labelled `navCommunity` (one word: a longer label wrapped the menu at 1100 px); its card title is "Community quizzes: {count}". Revisit when the Library has Turkish packs (Discover is 315 of 317 Turkish) | |
| News feed | written by `build_discover.write_news` from the editions | `/news/feed.xml` (Atom, English), linked from every news page |

## Rules that the checks enforce

- Every copy key exists in all 18 locales (`build_locales --check`); English owns `/`, Turkish `/tr/`.
- Nothing under `scripts/`, nothing starting with `_` or `.` is published (`build_discover.publishable`).
- Generated pages carry no `data-copy`, exactly one `h1`, a versioned stylesheet URL, hreflang for all
  18 languages; the committed `sitemap.xml` lists the landing pages only (generated routes are added at build).
- Every landing page carries one JSON-LD graph (WebSite, Organization, SoftwareApplication), a title of 25–70
  and a description of 50–160 characters (`seoTitle`/`seoDescription`, `{languages}` = live count), links to all 18
  language pages from the language grid, and only `t.me` links whose `?start=` payload is in
  `build_locales.START_PAYLOADS` (anything else answers "Quiz not found." in the bot; `startgroup` never).
- The deployed sitemap adds `<lastmod>` only where a date is known (news editions, quiz creation dates) and the six
  legal pages. A creator's description is published without the links in it (`build_discover.URL_RE`).
- A Library pack page carries its questions as plain HTML too (no answer marked) and credits its source and license
  (CC BY-SA for OpenTDB); questions are never reworded here.
- The texts of a book's first chapter and of every news edition are in the HTML (`build_books.static_text`);
  `reader.js` replaces them when it runs. Keep it so: it is what search engines and readers without JavaScript get.
- News texts are written in a clean room: a research call (hosted web search) returns facts of at most 12
  words plus report links, dated from the runner's clock; the writer call sees those facts only. The
  copyright posture is the docstring of `scripts/build_news.py`; keep code and docstring in step.
- News selection is the desk briefs in `build_news.TOPICS` (sport = Arda Güler first, then Real Madrid / Turkey,
  European football, then F1, tennis, NBA, Olympics; golf, NFL and the like never; politics = told through its
  economic effects); a story or report link used in the last 3 days is not picked again. The business desk is in
  `ANALYSIS_DESKS`: not one story but the day's US stock market across dimensions (market, drivers, geopolitical
  risk, risk appetite/fear, Magnificent Seven, what next), a 380–480-word text, skipped below 14 facts / 3 reports.
- User-facing text is never hardcoded in a script: add a key to all 18 locales.

## Working loop

Branch → change → run the four checks → PR to `main` → merge → it is live within minutes. The owner
reads Turkish; code, commits and comments are English.
