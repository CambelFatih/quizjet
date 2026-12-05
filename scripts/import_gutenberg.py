r"""Turn a Project Gutenberg plain-text book into the reader's chapter data.

    python scripts/import_gutenberg.py pg1661.txt _data/books/sherlock-holmes.json
    python scripts/import_gutenberg.py pg84.txt _data/books/frankenstein.json --chapter-re '^((?:Letter|Chapter) [0-9]+)$'
    python scripts/import_gutenberg.py pg55.txt _data/books/wizard-of-oz.json --chapter-re '^Chapter [IVXL]+\n(.+)$' --skip-re '^\[Illustration'
    python scripts/import_gutenberg.py pg18442.txt _data/books/fifty-famous-stories.json --join-syllables \
        --chapter-re "^(?!CONTENTS|CONCERNING|FIFTY|AMERICAN|HE NEVER|[IVX]+\. )([A-Z][A-Z',. ]+)\.$" \
        --skip-re '^(\[Illustration|[IVX]+\. |HE NEVER|\*\s+\*)'
    (pg14838.txt, Peter Rabbit, has no heading: put a line "THE TALE OF PETER RABBIT" and a blank line before
    "Once upon a time", then --chapter-re '^(THE TALE OF PETER RABBIT)$' --skip-re '^(\[Illustration|THE END)')
    The same for pg14407 (Benjamin Bunny, before "One morning a little rabbit"), pg14814 (Jemima Puddle-Duck, before
    "What a funny sight") and pg11757 (Velveteen Rabbit, before "HERE was once", whose drop cap T is missing: write
    "There"); delete the front matter above it, write the heading as the title should read, skip "THE END" and
    "* * *", and for the Velveteen Rabbit the seven picture captions ("Christmas Morning" ... "At Last! At Last!").
    pg19994.txt _data/books/aesop-for-children.json --chapter-re "^(?!CHILDREN|WITH PICTURES|MILO|CHICAGO|A LIST)([A-Z][A-Z',. -]+)$"
    pg11.txt _data/books/alice-in-wonderland.json --chapter-re '^CHAPTER [IVXL]+\.\n(.+)$' --skip-re '^(\*[ *]*$|THE END$|\[later editions)'
    pg271.txt _data/books/black-beauty.json --chapter-re '^\d\d (.+)$' --skip-re '^Part [IV]+$'
    pg120.txt _data/books/treasure-island.json --chapter-re '^[IVXL]+\n(.+)$' --skip-re '^PART '
    pg35.txt _data/books/time-machine.json --chapter-re '^(?:[IVX]+\.\n\s*(?=\S)|(?=Epilogue$))(.+)$'
    pg174.txt _data/books/dorian-gray.json --chapter-re '^(CHAPTER [IVXL]+|THE PREFACE)\.?$' --skip-re '^(OSCAR WILDE|THE END)$'
    pg1342.txt _data/books/pride-and-prejudice.json --chapter-re '(?i)^(chapter [ivxl]+)\.?$' --skip-re '^CHISWICK PRESS'
    (first put "CHAPTER I." before "It is a truth universally": that heading sits inside a picture caption, and
    delete the "/* NIND " / "/* RIGHT " / " */" letter markup)

Output: {"chapters": [{"title": ..., "p": [[sentence, ...], ...]}]}. Only the text between the
Gutenberg START/END markers is kept. A chapter starts at a line matching --chapter-re (group 1 is
the title); lines matching --skip-re (part numbers such as "II.") are dropped. Book metadata —
title, author, level, quiz keys — lives in _data/books.json and is never touched by this script,
so re-importing a corrected text keeps the quiz links.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import string
from pathlib import Path

# Defaults fit Gutenberg #1661 ("ADVENTURE I. A SCANDAL IN BOHEMIA", "VII. THE ADVENTURE OF ...").
CHAPTER_RE = r"^(?:ADVENTURE )?[IVXL]+\. ([A-Z][A-Z' -]+)$"
SKIP_RE = r"^[IVXL]+\.$"
SMALL_WORDS = {"a", "an", "and", "in", "of", "the", "with", "on", "at", "to", "for"}
# ponytail: fixed abbreviation list, enough for 19th-century English prose; add entries when a new
# book splits a sentence after one of its own abbreviations.
ABBREVIATIONS = {"mr", "mrs", "messrs", "dr", "st", "mme", "mlle", "no", "co", "vol", "rev", "capt", "col",
                 "gen", "lt", "sgt", "jr", "sr", "prof", "hon", "esq", "ft", "mt", "vs", "etc", "i.e", "e.g", "dec"}
CURLY_QUOTES = str.maketrans("“”‘’", "\"\"''")
# A sentence ends at . ! ? (plus closing quotes/brackets) followed by space and a capital or opening quote.
BOUNDARY_RE = re.compile(r"""[.!?]+["')\]]*(?=\s+["'(\[]?[A-Z0-9])""")


def title_case(text: str) -> str:
    words = string.capwords(text.lower()).split(" ")
    title = " ".join(w.lower() if i and w.lower() in SMALL_WORDS else w for i, w in enumerate(words))
    return re.sub(r"\b(Chapter|Part|Book|Letter) ([ivxlc]+)\b", lambda m: f"{m[1]} {m[2].upper()}", title, flags=re.I)


def clean(text: str) -> str:
    text = text.replace("--", "—").replace("_", "")  # Gutenberg dashes and _italics_
    text = text.translate(CURLY_QUOTES)  # newer Gutenberg files use “ ” ‘ ’; the splitter knows " and '
    return " ".join(text.split())


def split_sentences(paragraph: str) -> list[str]:
    sentences, start = [], 0
    for match in BOUNDARY_RE.finditer(paragraph):
        last_word = re.search(r"([A-Za-z.]+)\W*$", paragraph[start:match.start() + 1])
        word = last_word.group(1).rstrip(".").lower() if last_word else ""
        if word in ABBREVIATIONS or (len(word) == 1 and word.isalpha()):  # "Mr." or an initial "J."
            continue
        if re.search(r"[!?]['\"]$", match.group()) and re.match(r"\s+I [a-z]", paragraph[match.end():]):
            continue  # '"Seven!" I answered.' is one sentence
        sentences.append(paragraph[start:match.end()].strip())
        start = match.end()
    tail = paragraph[start:].strip()
    return sentences + [tail] if tail else sentences


def join_syllables(text: str) -> str:
    """"to-geth-er" → "together", "Al-fred" → "Alfred", but "white-haired", "father-in-law" and "Allin-a-Dale" stay.

    ponytail: word frequencies decide (wordfreq, zipf ≥ 1 = a real word); a compound of two rare words can still be
    joined. Read the diff of a new book and add an exception here if one is."""
    from wordfreq import zipf_frequency  # only this option needs it

    def known(piece: str, joined: bool) -> bool:
        return zipf_frequency(piece.lower(), "en") >= (2.5 if joined else 1.5)

    def fix(match: re.Match[str]) -> str:
        word = match.group()
        core, tail = (word[:-2], "'s") if word.endswith("'s") else (word, "")
        parts = re.sub(r"'(?=[a-z])", "", core).split("-")  # the stress mark in "Cin-cin-na'tus"
        if any(p[:1].isupper() for p in parts[1:]) and not core.isupper():
            return word  # a hyphenated name: Allin-a-Dale
        if parts[0][:1].isupper() or zipf_frequency("".join(parts).lower(), "en") >= 1.0:
            return "".join(parts) + tail
        if all(zipf_frequency(p, "en") >= 3.5 for p in parts):
            return word  # white-haired, out-of-the-way
        for n in range(2, len(parts)):  # fewest pieces first: half-broth-ers → half-brothers
            for cuts in itertools.combinations(range(1, len(parts)), n - 1):
                bounds = list(zip((0, *cuts), (*cuts, len(parts))))
                if all(known("".join(parts[a:b]), b - a > 1) for a, b in bounds):
                    return "-".join("".join(parts[a:b]) for a, b in bounds) + tail
        return "-".join(parts) + tail

    text = re.sub(r"[A-Za-z']+(?:-[A-Za-z']+)+", fix, text)
    return re.sub(r"\b([A-Z][a-z]*)'([a-z]{3,})\b", r"\1\2", text)  # Cae'sar; not Ma'am, O'Neill, Caesar's


def parse(text: str, chapter_re: str = CHAPTER_RE, skip_re: str = SKIP_RE) -> list[dict[str, object]]:
    body = re.split(r"^\*\*\* ?START OF.*$", text, maxsplit=1, flags=re.MULTILINE)[-1]
    body = re.split(r"^\*\*\* ?END OF.*$", body, maxsplit=1, flags=re.MULTILINE)[0]
    # The reader has no pictures; a caption can span paragraphs and nest a [_Copyright_] note (Pride and Prejudice).
    body = re.sub(r"\[Illustration(?:[^][]|\[[^][]*\])*\]", "", body)
    chapter_pattern, skip_pattern = re.compile(chapter_re), re.compile(skip_re)
    chapters: list[dict[str, object]] = []
    for block in re.split(r"\n\s*\n", body.replace("\r\n", "\n")):
        first = block.strip()
        heading = chapter_pattern.match(first)
        if heading:
            title = clean(heading.group(1))  # an ALL-CAPS heading gets title case, a written one stays as written
            chapters.append({"title": title_case(title) if title.isupper() else title, "p": []})
        elif chapters and first and not skip_pattern.match(first):
            chapters[-1]["p"].append(split_sentences(clean(block)))
    chapters = [c for c in chapters if c["p"]]  # a table of contents yields headings with no text
    if chapters:
        # The end of the last chapter often carries a trailing "End of the Project Gutenberg..." line.
        last = chapters[-1]["p"]
        while last and last[-1][0].lower().startswith("end of"):
            last.pop()
    return chapters


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a Gutenberg .txt into reader chapter data.")
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--chapter-re", default=CHAPTER_RE)
    parser.add_argument("--skip-re", default=SKIP_RE)
    parser.add_argument("--join-syllables", action="store_true", help="undo syllable marks (needs wordfreq)")
    args = parser.parse_args()
    text = args.source.read_text(encoding="utf-8")
    chapters = parse(join_syllables(text) if args.join_syllables else text, args.chapter_re, args.skip_re)
    if not chapters:
        print("ERROR: no chapter heading matched --chapter-re")
        return 1
    args.target.parent.mkdir(parents=True, exist_ok=True)
    args.target.write_text(json.dumps({"chapters": chapters}, ensure_ascii=False, separators=(",", ":")) + "\n",
                           encoding="utf-8", newline="\n")
    sentences = sum(len(p) for c in chapters for p in c["p"])
    print(f"{len(chapters)} chapters, {sentences} sentences → {args.target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
