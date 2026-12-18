"""Self-check for build_discover.py — run: python scripts/test_build_discover.py"""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import build_books
import build_discover as bd
import build_library
import build_news
import import_gutenberg as ig

N = len(bd.LOCALES)  # site languages

LONG_TITLE = "Hukukun Temel Kavramları Sınav Hazırlık 2 Başarılar Rüzgarın Sesinin (Q13) ve devamı"  # 82 characters
EXPORT = {
    "generatedAtUtc": "2026-11-02T02:41:00Z",
    "botUsername": "QuizJetBot",
    "totalCount": 4,
    "truncated": False,
    "totals": {"players": 7, "plays": 25},  # the bot's own counter: fewer players than the cards sum (18)
    "items": [
        {"quizId": "a", "externalId": "good_key-1", "title": "Türkiye <b>coğrafyası</b>", "description": "İller & bölgeler",
         "questionCount": 1, "isAiGenerated": True, "createdAtUtc": "2026-10-30T10:00:00Z", "executionCount": 3, "participantCount": 12},
        {"quizId": "b", "externalId": "bad key/../x", "title": "Unsafe key", "description": "",
         "questionCount": 5, "isAiGenerated": False, "createdAtUtc": "", "executionCount": 0, "participantCount": 0},
        {"quizId": "c", "externalId": "blocked1", "title": "Blocked", "description": "",
         "questionCount": 5, "isAiGenerated": False, "createdAtUtc": "", "executionCount": 0, "participantCount": 0},
        {"quizId": "d", "externalId": "no_desc", "title": "No description</script><script>alert(1)</script>", "description": None,
         "questionCount": 7, "isAiGenerated": False, "createdAtUtc": "2026-10-01T00:00:00Z", "executionCount": 1, "participantCount": 2},
        {"quizId": "e", "externalId": "url_desc", "title": LONG_TITLE, "description": "Katıl: https://t.me/+secretInvite www.example.com/x",
         "questionCount": 3, "isAiGenerated": False, "createdAtUtc": "2026-10-20T00:00:00Z", "executionCount": 9, "participantCount": 4},
    ],
}


# Two packs: English (the root) and Turkish (/tr/); the second carries the one OpenTDB answer that is literally HTML.
QUESTIONS = [{"q": "Which planet is red?", "o": ["Venus", "Mars"], "a": 1}] * 20
LIBRARY = {
    "version": 1,
    "sources": {"opentdb": {"name": "Open Trivia Database", "url": "https://opentdb.com", "license": "CC BY-SA 4.0",
                            "licenseUrl": "https://creativecommons.org/licenses/by-sa/4.0/"},
                "mkqa": {"name": "MKQA by Apple", "url": "https://github.com/apple/ml-mkqa", "license": "CC BY-SA 3.0",
                         "licenseUrl": "https://creativecommons.org/licenses/by-sa/3.0/"}},
    "packs": [
        {"id": "en-planets-and-moons", "language": "en", "shelf": "science", "topic": "Science & Nature", "difficulty": "easy",
         "number": 1, "title": "Planets and Moons", "description": "The planets of the solar system.", "source": "opentdb",
         "ai": False, "questions": QUESTIONS},
        {"id": "tr-web-sayfalari", "language": "tr", "shelf": "general", "topic": "General Knowledge", "difficulty": "hard",
         "number": 1, "title": "Web </script> Sayfaları", "description": "HTML etiketleri.", "source": "opentdb", "ai": False,
         "questions": [{"q": "Kayan yazı etiketi?", "o": ["<blink></blink>", "<marquee></marquee>"], "a": 1}] * 20},
        {"id": "tr-milli-mucadele", "language": "tr", "shelf": "history", "topic": "Millî Mücadele", "difficulty": "easy",
         "number": 1, "title": "Millî Mücadele", "description": "Kongreler ve zaferler.", "source": "synthetic", "ai": True,
         "questions": [{"q": "Samsun'a çıkış?", "o": ["19 Mayıs 1919", "23 Nisan 1920"], "a": 0}] * 20},
        {"id": "en-country-music-hits", "language": "en", "shelf": "mkqa", "topic": "Songs & Singers", "difficulty": "hard",
         "number": 1, "title": "Country Music Hits", "description": "Who sang the country hits.", "source": "mkqa", "ai": False,
         "questions": QUESTIONS},
    ],
}


def run() -> None:
    original_blocklist, original_news, original_library = bd.BLOCKLIST_PATH, build_news.NEWS_DIR, build_library.LIBRARY_PATH
    original_languages = bd.LANGUAGES_PATH
    build_library.load_library()  # the committed bundle is valid
    fixed = json.loads(bd.LANGUAGES_PATH.read_text(encoding="utf-8"))
    assert all(bd.KEY_RE.match(k) and bd.LANGUAGE_RE.match(v) for k, v in fixed.items()), "a quiz key → a language code"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        blocklist = tmp_path / "blocklist.json"
        blocklist.write_text('["blocked1"]', encoding="utf-8")
        bd.BLOCKLIST_PATH = blocklist
        bd.LANGUAGES_PATH = tmp_path / "languages.json"
        bd.LANGUAGES_PATH.write_text("{}", encoding="utf-8")
        build_news.NEWS_DIR = tmp_path / "no-news"  # the repo carries real editions once the workflow has run; this check counts pages without them
        build_library.LIBRARY_PATH = tmp_path / "library.json"
        build_library.LIBRARY_PATH.write_text(json.dumps(LIBRARY), encoding="utf-8")
        try:
            export = tmp_path / "export.json"
            export.write_text(json.dumps(EXPORT), encoding="utf-8")
            out = tmp_path / "site"

            message = bd.build(out, export)
            assert f"3 quizzes ({N} languages; band: 25 plays, 7 players)" in message and "Skipped 1" in message, message

            # URL segments are English: nothing else appears at the top of the tree, and the Turkish names the site
            # launched with hold nothing but redirects to the English address of the same page
            top = {p.name for p in out.iterdir() if p.is_dir()}
            assert top <= {l["route"] for l in bd.LOCALES if l["route"]} | bd.ROUTES | set(bd.LEGACY_ROUTES) | {"assets", "en"}, top  # en: the legacy English URL
            for old, new in bd.LEGACY_ROUTES.items():
                moved = (out / "tr" / old / "index.html").read_text(encoding="utf-8")
                assert f'content="0;url=/tr/{new}/"' in moved and 'content="noindex"' in moved, (old, new)
                assert f'<link rel="canonical" href="https://quizjet.app/tr/{new}/">' in moved
                assert {p.name for p in (out / old).rglob("*") if p.is_file()} == {"index.html"}, f"only redirects live under /{old}/"
            assert 'content="0;url=/books/sherlock-holmes/"' in (out / "kitaplar" / "sherlock-holmes" / "index.html").read_text(encoding="utf-8")
            assert 'content="0;url=/"' in (out / "en" / "index.html").read_text(encoding="utf-8"), "the old English URL still forwards to the root"

            # static pages are copied, private build inputs are not
            assert (out / "index.html").is_file() and (out / "tr" / "privacy.html").is_file()
            assert not (out / "scripts").exists() and not (out / "_data").exists() and not (out / ".github").exists()
            assert not (out / "CLAUDE.md").exists(), "repo documents are not published"

            catalog = (out / "discover" / "index.html").read_text(encoding="utf-8")
            assert "Türkiye &lt;b&gt;coğrafyası&lt;/b&gt;" in catalog, "titles must be escaped"
            assert "<b>coğrafyası</b>" not in catalog
            assert 'data-search="turkiye <b>cografyasi</b> iller & bolgeler"' not in catalog
            assert 'data-search="turkiye &lt;b&gt;cografyasi&lt;/b&gt; iller &amp; bolgeler"' in catalog, "search key folds case and accents"
            assert "Unsafe key" not in catalog and "Blocked" not in catalog

            quiz = (out / "q" / "good_key-1" / "index.html").read_text(encoding="utf-8")
            assert "https://t.me/QuizJetBot?start=good_key-1" in quiz
            assert "https://t.me/QuizJetBot?startgroup=good_key-1" in quiz
            assert "Questions: 1 · Made with AI · Plays: 3 · Players: 12" in quiz
            assert '<link rel="canonical" href="https://quizjet.app/q/good_key-1/">' in quiz

            injected = (out / "q" / "no_desc" / "index.html").read_text(encoding="utf-8")
            assert "</script><script>alert(1)" not in injected, "JSON-LD must not break out of its script tag"
            assert 'content="A quiz you can play on Telegram with QuizJet. Questions: 7."' in injected, "fallback description"
            assert not (out / "q" / "blocked1").exists() and not any("bad key" in str(p) for p in out.rglob("*"))

            # a creator's description is published, the links in it are not; a long title is clipped in <title> only
            linked = (out / "q" / "url_desc" / "index.html").read_text(encoding="utf-8")
            assert "secretInvite" not in linked and "example.com" not in linked and 'name="description" content="Katıl:"' in linked
            page_title = linked.split("<title>")[1].split("</title>")[0]
            assert page_title.startswith(LONG_TITLE[:60]) and "…" in page_title and len(page_title) < len(LONG_TITLE) + 20, page_title
            assert f"<h1>{LONG_TITLE}</h1>" in linked
            assert "secretInvite" not in catalog and 'data-plays="9"' in catalog and 'data-ai="manual"' in catalog
            assert 'id="sort"' in catalog and 'id="more"' in catalog and 'aria-live="polite"' in catalog, "sort, filter, show-more and a live count"
            assert 'Last update: <time datetime="2026-11-02" dir="ltr">2026-11-02</time>' in catalog

            sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
            assert "https://quizjet.app/discover/" in sitemap and "https://quizjet.app/q/good_key-1/" in sitemap
            assert "https://quizjet.app/tr/" in sitemap, "static pages stay in the sitemap"

            data = json.loads((out / "discover.json").read_text(encoding="utf-8"))
            assert data["count"] == 3 and data["items"][0]["startGroup"].endswith("?startgroup=good_key-1")

            # every Discover page exists in all N languages and keeps the visitor in theirs
            tr_catalog = (out / "tr" / "discover" / "index.html").read_text(encoding="utf-8")
            assert '<html lang="tr" dir="ltr">' in tr_catalog and "<h1>Quiz&#x27;leri keşfet</h1>" in tr_catalog
            assert 'href="/tr/q/good_key-1/"' in tr_catalog and 'href="/q/good_key-1/"' not in tr_catalog
            assert 'href="/de/discover/"' in tr_catalog, "language menu switches to the same page in another language"
            assert ('<details class="nav-menu"><summary aria-label="Menü"></summary><div class="nav-panel">'
                    '<a class="brand nav-panel-brand" href="/tr/">') in tr_catalog and '<div class="nav-panel"><a class="brand' in tr_catalog, "phone menu panel"
            assert tr_catalog.split('<div class="nav-panel">')[1].count('<a href="/tr/discover/">') == 1
            assert tr_catalog.count("querySelectorAll('.nav-menu')") == 1
            assert tr_catalog.count('rel="alternate" hreflang=') == N + 1, "N languages + x-default"
            tr_quiz = (out / "tr" / "q" / "good_key-1" / "index.html").read_text(encoding="utf-8")
            assert 'href="/tr/discover/"' in tr_quiz and "Telegram&#x27;da özelden başlat" in tr_quiz and "Telegram grubunda başlat" in tr_quiz
            assert "Soru: 1 · AI ile hazırlandı · Oynanma: 3 · Oyuncu: 12" in tr_quiz
            assert 'href="/tr/privacy.html"' in tr_quiz, "Turkish keeps its own legal pages"
            assert '<bdi dir="ltr">@QuizJetBot</bdi>' in tr_quiz and "{bot}" not in tr_quiz
            de_quiz = (out / "de" / "q" / "good_key-1" / "index.html").read_text(encoding="utf-8")
            assert 'href="/privacy.html"' in de_quiz and 'href="/de/privacy.html"' not in de_quiz, "legal pages stay EN/TR"
            assert "Datenschutz (EN)</a>" in de_quiz and " (EN)</a>" not in tr_quiz and " (EN)</a>" not in quiz, "and the other languages say so"
            assert " (EN)</a>" in (out / "de" / "index.html").read_text(encoding="utf-8")
            assert " (EN)</a>" not in (out / "tr" / "index.html").read_text(encoding="utf-8")
            ar_quiz = (out / "ar" / "q" / "good_key-1" / "index.html").read_text(encoding="utf-8")
            assert '<html lang="ar" dir="rtl">' in ar_quiz and "→ " in ar_quiz, "RTL back arrow points right"
            assert sum(1 for _ in out.rglob("q/good_key-1/index.html")) == N
            landing_tr = (out / "tr" / "index.html").read_text(encoding="utf-8")
            assert 'href="/tr/discover/"' in landing_tr and 'href="/discover/"' not in landing_tr
            assert sitemap.count("<loc>") == N + N * (1 + 3) + N * (1 + len(build_books.load_books())) + N + 4 + len(bd.LEGAL_URLS), \
                "landing + per language: catalog + 3 quizzes + shelf + each book + library, the 4 packs once, plus the legal pages"
            assert "https://quizjet.app/tr/q/good_key-1/" in sitemap and "https://quizjet.app/tr/privacy.html" in sitemap
            assert "<lastmod>2026-10-30</lastmod>" in sitemap and sitemap.count("<lastmod>") == N * (1 + 3), "dates only where known"

            # the landing band shows the real count, in every language, with no placeholder left
            for landing in ("index.html", "tr/index.html", "ar/index.html"):
                html_text = (out / landing).read_text(encoding="utf-8")
                assert 'id="discover-band"' in html_text and "{count}" not in html_text, landing
            index = (out / "index.html").read_text(encoding="utf-8")
            assert "Community quizzes: 3" in index and "<dt>Plays</dt><dd>25</dd></div><div><dt>Players</dt><dd>7</dd>" in index and "{plays}" not in index
            tr_index = (out / "tr" / "index.html").read_text(encoding="utf-8")
            assert ("Topluluk quiz&#x27;leri: 3" in tr_index or "Topluluk quiz'leri: 3" in tr_index) and "<dt>Oynanma</dt><dd>25</dd></div><div><dt>Oyuncu</dt><dd>7</dd>" in tr_index
            assert '<a class="language-chip" href="/tr/" lang="tr"' in index, "the language grid links the language pages"
            assert '"@type":"SoftwareApplication"' in index and '"inLanguage":"tr"' in tr_index, "structured data on every landing page"
            assert (out / "manifest.webmanifest").is_file() and (out / "assets" / "fonts" / "dm-sans-latin.woff2").is_file()
            not_found = (out / "404.html").read_text(encoding="utf-8")
            assert '<html lang="en"' in not_found and "Sayfa bulunamadı" in not_found and '"tr":{"lang":"tr"' in not_found, "one 404, every language inside"
            assert not (out / "news" / "feed.xml").exists(), "no edition, no feed"

            # no export: placeholder page, not indexed, sitemap untouched
            bare = tmp_path / "bare"
            bd.build(bare, None)
            placeholder = (bare / "discover" / "index.html").read_text(encoding="utf-8")
            assert (bare / "uz" / "discover" / "index.html").is_file(), "placeholder exists in every language"
            assert '<meta name="robots" content="noindex">' in placeholder
            for landing in ("index.html", "tr/index.html"):
                bare_html = (bare / landing).read_text(encoding="utf-8")
                assert 'id="discover-band"' not in bare_html and "{count}" not in bare_html, "band is removed without a catalog"
                assert ('href="/tr/discover/"' if landing.startswith("tr/") else 'href="/discover/"') in bare_html, "hero and menu links stay, in the page's language"
            bare_sitemap = (bare / "sitemap.xml").read_text(encoding="utf-8")
            assert "discover" not in bare_sitemap and "https://quizjet.app/tr/books/sherlock-holmes/" in bare_sitemap

            # Books: shelf + reader in every language, chapters published once and language-neutral
            assert sum(1 for _ in bare.rglob("books/sherlock-holmes/index.html")) == N
            chapter = json.loads((bare / "books" / "sherlock-holmes" / "1.json").read_text(encoding="utf-8"))
            assert chapter["title"] == "A Scandal in Bohemia" and chapter["p"][0][0] == "To Sherlock Holmes she is always THE woman."
            assert not (bare / "tr" / "books" / "sherlock-holmes" / "1.json").exists()
            tr_reader = (bare / "tr" / "books" / "sherlock-holmes" / "index.html").read_text(encoding="utf-8")
            assert '<html lang="tr" dir="ltr">' in tr_reader and 'href="/tr/books/"' in tr_reader
            assert '"lang":"tr"' in tr_reader and "Bu cümle" in tr_reader and "/assets/reader.js?v=" in tr_reader
            assert "To Sherlock Holmes she is always THE woman." in tr_reader, "the first chapter is in the HTML, not only in the JSON"
            # Sherlock Holmes has a quiz per story (2026-11-29): the chapter quiz is promised and its key is in the data;
            # Frankenstein has none yet, so its reader says the quiz is on its way.
            assert '<section class="rd-quiz"' in tr_reader and "Bu kitabın quiz&#x27;i yolda" not in tr_reader
            assert '"chapterQuizzes":{"1":"vVqk53ad"' in tr_reader, "story 1 opens its own Library pack"
            tr_frank = (bare / "tr" / "books" / "frankenstein" / "index.html").read_text(encoding="utf-8")
            assert "Bu kitabın quiz&#x27;i yolda" in tr_frank, "no quiz key: no chapter-quiz promise"
            assert 'href="/de/books/sherlock-holmes/"' in tr_reader, "language menu stays on the book"
            assert '"@type":"Book"' in tr_reader
            assert 'name="autoTr"' in tr_reader and 'id="rd-tip"' in tr_reader and "translate.google.com/?" not in tr_reader
            assert tr_reader.index('id="rd-tip"') < tr_reader.index('class="rd-tools"'), "the tip sits above the toolbar: hiding it never changes the page height"
            shelf = (bare / "books" / "index.html").read_text(encoding="utf-8")
            assert 'href="/books/sherlock-holmes/"' in shelf and "Chapters: 12" in shelf
            assert 'href="/books/frankenstein/"' in shelf and "Chapters: 28" in shelf
            levels = list(dict.fromkeys(b["level"] for b in build_books.load_books()))
            assert re.findall(r'<button type="button" data-v="([^"]*)"', shelf) == [""] + levels, "one level button each, in shelf order"
            assert shelf.count("<li data-level=") == len(build_books.load_books()), "every book carries its level"
            assert 'href="/tr/books/"' in (bare / "tr" / "index.html").read_text(encoding="utf-8"), "landing links the shelf"

            check_by_language(tmp_path)
            check_library(bare)

            # a truncated export is refused
            export.write_text(json.dumps({**EXPORT, "truncated": True}), encoding="utf-8")
            try:
                bd.build(tmp_path / "partial", export)
                raise AssertionError("truncated export must fail")
            except ValueError:
                pass

            # output inside the repository is refused (the page checks scan every index.html)
            try:
                bd.build(bd.ROOT / "_site", None)
                raise AssertionError("output inside the repository must fail")
            except ValueError:
                pass
        finally:
            bd.BLOCKLIST_PATH = original_blocklist
            bd.LANGUAGES_PATH = original_languages
            build_news.NEWS_DIR = original_news
            build_library.LIBRARY_PATH = original_library
    check_books(Path(tempfile.mkdtemp()))
    print("build_discover self-check passed.")


def check_by_language(tmp: Path) -> None:
    """The export says each quiz's language (bot decision 2026-11-08): one page per quiz, own language first."""
    languages = {"good_key-1": "tr", "no_desc": "de-AT", "url_desc": "ja"}  # Turkish · German by its subtag · not a site language
    items = [{**raw, "language": languages.get(raw["externalId"], "")} for raw in EXPORT["items"]]
    export = tmp / "lang-export.json"
    # and comes from a bot that sent no totals: the band keeps its count and drops the plays/players it cannot know
    export.write_text(json.dumps({**{k: v for k, v in EXPORT.items() if k != "totals"}, "items": items}), encoding="utf-8")
    out = tmp / "lang-site"

    assert "3 quizzes (one page per quiz, in its own language; band: no bot totals, count only)" in bd.build(out, export)
    # one page per quiz: Turkish under /tr/, German under /de/, Japanese under the English interface
    assert sum(1 for _ in out.rglob("good_key-1/index.html")) == 2, "the page and the redirect at /q/<key>/"
    tr_quiz = (out / "tr" / "q" / "good_key-1" / "index.html").read_text(encoding="utf-8")
    assert '<html lang="tr"' in tr_quiz and 'hreflang=' not in tr_quiz, "a single-language page names no alternates"
    assert 'href="/de/discover/"' in tr_quiz and 'href="/de/q/good_key-1/"' not in tr_quiz, "the language menu leads to catalogs"
    assert '"inLanguage": "tr"' in tr_quiz
    moved = (out / "q" / "good_key-1" / "index.html").read_text(encoding="utf-8")
    assert 'content="0;url=/tr/q/good_key-1/"' in moved and 'content="noindex"' in moved, "the shared address forwards"
    assert (out / "de" / "q" / "no_desc" / "index.html").is_file() and (out / "q" / "url_desc" / "index.html").is_file()
    assert not (out / "de" / "q" / "good_key-1").exists() and not (out / "tr" / "q" / "url_desc").exists()

    # the catalog: own language first and selected; the rest behind "All languages"; links go to the one page
    tr_catalog = (out / "tr" / "discover" / "index.html").read_text(encoding="utf-8")
    assert tr_catalog.index("good_key-1") < tr_catalog.index("no_desc") and 'data-own="1"' in tr_catalog
    assert '<option value="own" selected>Türkçe (1)</option>' in tr_catalog and "Tüm diller (3)" in tr_catalog
    assert 'href="/de/q/no_desc/"' in tr_catalog and 'href="/q/url_desc/"' in tr_catalog and "Bu dilde henüz" not in tr_catalog
    fr_catalog = (out / "fr" / "discover" / "index.html").read_text(encoding="utf-8")
    assert '<option value="own" disabled>Français (0)</option>' in fr_catalog and '<option value="all" selected>' in fr_catalog
    assert "Aucun quiz dans cette langue" in fr_catalog, "an empty language says so and shows every quiz"
    en_catalog = (out / "discover" / "index.html").read_text(encoding="utf-8")
    assert "English (0)" in en_catalog, "Japanese is not English: an unknown or non-site language belongs to no catalog"

    # sitemap: every catalog, each quiz once, never the redirect
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert sitemap.count("/q/") == 3 and "https://quizjet.app/tr/q/good_key-1/" in sitemap and "https://quizjet.app/q/good_key-1/" not in sitemap
    assert sitemap.count("/discover/</loc>") == N
    # the landing band counts the page's language and disappears where there is none
    assert ("Topluluk quiz&#x27;leri: 1" in (out / "tr" / "index.html").read_text(encoding="utf-8")
            or "Topluluk quiz'leri: 1" in (out / "tr" / "index.html").read_text(encoding="utf-8"))
    assert 'id="discover-band"' not in (out / "fr" / "index.html").read_text(encoding="utf-8")
    assert 'class="band-stats"' not in (out / "tr" / "index.html").read_text(encoding="utf-8"), "no totals, no numbers"
    assert json.loads((out / "discover.json").read_text(encoding="utf-8"))["items"][0]["url"] == "https://quizjet.app/tr/q/good_key-1/"
    assert bd.home_locale({"language": "pt-BR"})["route"] == "pt-br" and bd.home_locale({"language": "zz"}) is None

    # an owner correction wins over the export's language, but never turns an export without languages into one with
    bd.LANGUAGES_PATH.write_text('{"good_key-1": "hi", "no_desc": "en"}', encoding="utf-8")
    assert {i["key"]: i["language"] for i in bd.load_catalog(export)[1]} == {"good_key-1": "hi", "no_desc": "en", "url_desc": "ja"}
    old = tmp / "old-export.json"
    old.write_text(json.dumps(EXPORT), encoding="utf-8")
    assert all(i["language"] == "" for i in bd.load_catalog(old)[1])
    bd.LANGUAGES_PATH.write_text("{}", encoding="utf-8")


def check_library(out: Path) -> None:
    """Shelves in every language; a pack page once, in its own language: its home with three ways to play, the player,
    the questions in the HTML, its source credited."""
    # the bot's start code for an imported pack; the value was computed by .NET (ShelfImportService.QuizIdFor →
    # ExternalKeyGenerator.Generate) for all 139 packs on 2026-11-15 and matched this function for every one
    assert build_library.telegram_key("en-the-beatles-pink-floyd-and-rock-s-early-days") == "B7cB0Xvm"
    assert sum(1 for _ in out.rglob("library/index.html")) == N
    en = (out / "library" / "index.html").read_text(encoding="utf-8")
    assert '<li data-shelf="science" data-tab="trivia"><a href="#science">' in en, "shelves, then a section each"
    assert '<section class="lb-shelf" id="science" data-tab="trivia">' in en
    # two tabs (owner decision 2026-11-16): Trivia = Open Trivia DB's shelves, Curious Questions = MKQA's topics
    assert 'id="lb-tabs" role="tablist" hidden><button type="button" role="tab" data-tab="trivia"' in en
    assert '>Trivia<small></small></button><button type="button" role="tab" data-tab="curious" aria-selected="false">Curious Questions' in en
    assert '<li data-shelf="mkqa-songs" data-tab="curious"><a href="#mkqa-songs">' in en and '<strong>Songs &amp; Singers</strong>' in en
    assert '<section class="lb-shelf" id="mkqa-songs" data-tab="curious">' in en and '<a href="#curious">' in en
    # Each shelf credits its own sources, per quiz language (owner, 2026-11-29: the books shelf showed Open Trivia DB's
    # credit). QuizJet's own shelf says "© QuizJet" and nothing else.
    section_of = lambda sid: en.split(f'<section class="lb-shelf" id="{sid}"', 1)[1].split("</section>", 1)[0]
    assert '<p class="quiz-note" data-lang="en">Questions: <a href="https://github.com/apple/ml-mkqa"' in section_of("mkqa-songs")
    assert '<p class="quiz-note" data-lang="en">Questions: <a href="https://opentdb.com"' in section_of("science")
    assert '<p class="quiz-note" data-lang="tr">Questions: <a href="https://opentdb.com"' in section_of("general")
    history = section_of("history")
    assert '<p class="quiz-note" data-lang="tr">Questions: © QuizJet</p>' in history and "opentdb.com" not in history
    assert 'class="quiz-note" data-tab=' not in en, "no credit per tab: a tab mixes shelves of different sources"
    own = (out / "tr" / "library" / "milli-mucadele" / "index.html").read_text(encoding="utf-8")
    assert '<p class="quiz-note">Sorular: © QuizJet</p>' in own and "opentdb.com" not in own, "QuizJet's own pack: no outside credit"
    assert '"copyrightHolder"' in own and '"isBasedOn"' not in own and '"license"' not in own
    row = build_library.chips("topic", [("History", "History", ["en"]), ("Millî Mücadele", "Millî Mücadele", ["tr"])], {"lbAll": "All"})
    assert 'data-v="History" data-l="en"' in row and 'data-v="Millî Mücadele" data-l="tr"' in row, "filter values name their quiz languages"
    mk = (out / "library" / "country-music-hits" / "index.html").read_text(encoding="utf-8")
    assert 'href="/library/#mkqa-songs">← Songs &amp; Singers</a>' in mk and "Curious Questions · Songs &amp; Singers" in mk
    assert 'href="https://creativecommons.org/licenses/by-sa/3.0/"' in mk
    trmk = (out / "tr" / "library" / "index.html").read_text(encoding="utf-8")
    assert "Bilgi Yarışması" in trmk and "Merak Edilenler" in trmk and "Şarkılar ve Şarkıcılar" in trmk
    assert '<h2><img class="lb-hicon" src="/assets/shelves/science.webp" alt="" width="32" height="32"> Science &amp; Nature</h2>' in en
    assert "Questions: 20 · Easy" in en
    assert 'data-level="easy" data-topic="Science &amp; Nature"' in en and 'href="/library/planets-and-moons/"' in en
    assert 'data-f="level"' not in en, "one level on a shelf: no level filter"
    assert 'href="/tr/library/web-sayfalari/"' in en and 'id="lb-lang"' in en, "two quiz languages: the picker"
    assert '<option value="en" selected>English (2)</option>' in en
    tr = (out / "tr" / "library" / "index.html").read_text(encoding="utf-8")
    assert '<option value="tr" selected>Türkçe (2)</option>' in tr and "<h1>Kütüphane</h1>" in tr, "own language first"
    assert 'href="https://creativecommons.org/licenses/by-sa/4.0/"' in tr
    pack = (out / "library" / "planets-and-moons" / "index.html").read_text(encoding="utf-8")
    key = build_library.telegram_key("en-planets-and-moons")
    assert f'href="https://t.me/QuizJetBot?start={key}"' in pack and f'href="https://t.me/QuizJetBot?startgroup={key}"' in pack
    assert 'id="lb-start" hidden>Play here' in pack and 'href="/library/#science"' in pack, "home: play here, back to the shelf"
    assert '"seconds":30' in pack and 'id="lb-prev"' in pack and 'id="lb-next"' in pack and 'id="lb-tm"' in pack
    assert '<html lang="en"' in pack and "hreflang=" not in pack and "/assets/library.js?v=" in pack
    assert "<li><p>Which planet is red?</p><ul><li>Venus</li><li>Mars</li></ul></li>" in pack, "questions in the HTML too"
    assert 'href="/de/library/"' in pack, "the language menu leads to the shelves"
    assert '"@type":"Quiz"' in pack and '"@type":"BreadcrumbList"' in pack and '"license":"https://creativecommons.org/licenses/by-sa/4.0/"' in pack
    tr_pack = (out / "tr" / "library" / "web-sayfalari" / "index.html").read_text(encoding="utf-8")
    assert '<html lang="tr"' in tr_pack and "&lt;marquee&gt;&lt;/marquee&gt;" in tr_pack and "<li><marquee>" not in tr_pack
    assert "Web </script> Sayfaları" not in tr_pack and 'href="/tr/library/#general"' in tr_pack and "Burada çöz" in tr_pack
    assert not (out / "library" / "web-sayfalari").exists() and not (out / "tr" / "library" / "planets-and-moons").exists()
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert "https://quizjet.app/tr/library/web-sayfalari/" in sitemap and sitemap.count("/library/</loc>") == N
    landing = (out / "tr" / "index.html").read_text(encoding="utf-8")
    assert '<section class="discover-band band-library" id="library-band">' in landing and 'href="/tr/library/"' in landing
    assert "Kütüphaneyi aç" in landing, "the landing page has a Library card, like quizzes, books and news"
    # the Library comes first (owner decision 2026-11-15): menu, hero link, first card; the user catalog follows
    nav = landing.split('<div class="nav-links">')[1].split("</div>")[0]
    assert nav.index('href="/tr/library/"') < nav.index('href="/tr/discover/"')
    assert ">Topluluk</a>" in nav, "a one-word menu label: the long one wrapped at 1100 px in es, de, fr"
    assert '<a class="text-link" href="/tr/library/">' in landing
    assert landing.index('id="library-band"') < landing.index('id="books-band"')
    page = (out / "tr" / "library" / "index.html").read_text(encoding="utf-8").split('<div class="nav-links">')[1]
    assert page.index('href="/tr/library/"') < page.index('href="/tr/discover/"'), "generated pages: the same order"
    bad = json.loads(json.dumps(LIBRARY))
    bad["packs"][0]["questions"] = [{"q": "x", "o": ["a", "b"], "a": 2}]
    build_library.LIBRARY_PATH.write_text(json.dumps(bad), encoding="utf-8")
    try:
        build_library.load_library()
        raise AssertionError("an answer index outside the options must fail the build")
    except ValueError:
        pass


def check_books(tmp: Path) -> None:
    # sentence splitting keeps abbreviations, initials and '"Seven!" I answered.' together
    assert ig.split_sentences('"Wedlock suits you," he remarked. "I think, Watson, that you have." Mr. St. Simon came.') == [
        '"Wedlock suits you," he remarked.', '"I think, Watson, that you have."', "Mr. St. Simon came."]
    assert ig.split_sentences('"Seven!" I answered. J. Smith left. Then?') == ['"Seven!" I answered.', "J. Smith left.", "Then?"]
    assert ig.clean("a--b _word_\n  c") == "a—b word c"
    assert ig.clean("“It’s _so_.”") == '"It\'s so."', "curly quotes become the ones the splitter knows"
    toc = "*** START OF X\n\nChapter 1\n\nChapter 2\n\nChapter 1\n\nHi.\n"
    assert [c["title"] for c in ig.parse(toc, r"^(Chapter [0-9]+)$")] == ["Chapter 1"], "contents entries are dropped"
    # a children's reader's syllable and stress marks were undone at import (--join-syllables): the dictionary and the
    # voice get whole words; real compounds stay
    text = json.dumps(build_books.load_books()[[b["slug"] for b in build_books.load_books()].index("fifty-famous-stories")])
    assert "to-geth-er" not in text and "together" in text and "Cincinnatus" in text and "Cae'sar" not in text
    assert "white-haired" in text and "father-in-law" in text and "Allin-a-Dale" in text
    # metadata errors fail the build instead of publishing a broken link
    (tmp / "b.json").write_text('{"chapters": [{"title": "One", "p": [["Hi."]]}]}', encoding="utf-8")
    for bad in ({"quiz": "bad key"}, {"chapterQuizzes": {"2": "k"}}, {"slug": "Bad/Slug"}):
        meta = {"slug": "b", "title": "T", "author": "A", "level": "A1", "source": "https://x", **bad}
        (tmp / "books.json").write_text(json.dumps([meta]), encoding="utf-8")
        try:
            build_books.load_books(tmp / "books.json", tmp)
            raise AssertionError(f"{bad} must be refused")
        except (ValueError, FileNotFoundError):
            pass
    # the data blob cannot close its <script> tag
    meta = {"slug": "b", "title": "</script><script>alert(1)</script>", "author": "A", "level": "A1", "source": "https://x",
            "chapterQuizzes": {"1": "chapter_key"}}
    (tmp / "books.json").write_text(json.dumps([meta]), encoding="utf-8")
    book = build_books.load_books(tmp / "books.json", tmp)[0]
    _, _, body, jsonld, _ = build_books.reader_page(bd.LOCALES[0], "", book)
    assert "</script><script>alert(1)" not in body and "</script><script>alert(1)" not in jsonld
    assert '"chapterQuizzes":{"1":"chapter_key"}' in body
    # a recording (scripts/build_audio.py) reaches the chapter JSON only while it matches the text it was made from
    chapter = {"title": "One", "p": [["Hi."]]}
    audio = {"chapters": {"1": {"text": build_books.text_hash(chapter), "audio": "abc123", "t": [0.0]}}}
    (tmp / "b.json").write_text(json.dumps({"chapters": [chapter]}), encoding="utf-8")
    (tmp / "audio").mkdir(exist_ok=True)
    (tmp / "audio" / "b.json").write_text(json.dumps(audio), encoding="utf-8")
    book = build_books.load_books(tmp / "books.json", tmp, tmp / "audio")[0]
    assert json.loads(build_books.chapter_files(book)["books/b/1.json"])["a"] == {
        "u": "https://cdn.quizjet.app/audio/books/b/1.webm?v=abc123", "t": [0.0]}
    (tmp / "b.json").write_text(json.dumps({"chapters": [{"title": "One", "p": [["Hello."]]}]}), encoding="utf-8")
    try:
        build_books.load_books(tmp / "books.json", tmp, tmp / "audio")
        raise AssertionError("a recording of another text must be refused")
    except ValueError:
        pass
    assert "a" not in build_books.load_books(tmp / "books.json", tmp, tmp / "audio", with_audio=False)[0]["chapters"][0]


if __name__ == "__main__":
    run()
