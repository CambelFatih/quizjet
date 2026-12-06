"""Recorded read-aloud for /books/: one audio file per chapter and one per word, served from cdn.quizjet.app.

The reader (assets/reader.js) used to read only with the visitor's own speech engine, which sounds different on every
device and robotic on many phones. This records the text once with Kokoro-82M (open weights, Apache-2.0, run on this
machine: nothing is sent to a speech service), so every visitor hears the same voice and a recording costs nothing.

- A chapter: every sentence is synthesized on its own and the sentences are joined with a fixed silence (a longer one
  between paragraphs), so the second each sentence starts at is known exactly, with no alignment step. Those seconds go
  to _data/audio/<slug>.json with a hash of the text; build_books puts them into the chapter JSON and refuses a
  recording of another text.
- A word: every word of every book (the reader's WORD_RE, lower-cased; spoken in its most frequent spelling) is
  audio/words/<word>.webm, for the 🔊 of the word panel and the word list. The reader falls back to the device voice
  for a word that has no file (news words, a new book's words before this ran).
- The format: Opus at 32 kbit/s in WebM (owner 2026-12-06). Against the uncompressed output it scored PESQ 4.44, MP3 at
  64 kbit/s 4.41, at half the size; browsers seek it as exactly. iPhones before iOS 17.4 cannot play it: the reader
  checks canPlayType and uses the device voice there.
- Where: on this machine only, never on GitHub Actions (owner 2026-12-06). A run resumes: a chapter is skipped when
  the committed _data/audio/<slug>.json (verified on R2) or OUT/index/ already has it in this voice and format.

Run by hand, never in CI (hours of CPU, about 4x real time on 4 cores; all books are ~180 h of audio):
    pip install kokoro-onnx                                   # and ffmpeg with libopus
    python scripts/build_audio.py --level A1,A2 --jobs 2      # chapters -> OUT/books/, their seconds -> OUT/index/
    python scripts/build_audio.py --words --jobs 2            # words -> OUT/words/
    python scripts/build_audio.py --upload                    # OUT -> R2 bucket quizjet-public as audio/..., then
                                                              # each file read back from cdn.quizjet.app and compared
--upload copies into _data/audio/<slug>.json only the chapters whose file it has read back from the CDN, so that
JSON is always safe to commit (the deployed reader plays what it points at), even while a recording still runs.
The model files (~350 MB) are downloaded once into --models and checked against their SHA-256.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool
from pathlib import Path

import build_books

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL_FILES = {  # kokoro-onnx model-files-v1.0, full precision (the int8 file is 4x slower here and sounds worse)
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
VOICE, LANG, SPEED = "bf_emma", "en-gb", 0.95  # British, a touch slower than Kokoro's default for learners
SR = 24000
SENTENCE_GAP, PARAGRAPH_GAP = 0.3, 0.7  # seconds; reader.js stops a single sentence 0.1 s before the next one starts
EXT, CONTENT_TYPE, ENCODE = "webm", "audio/webm", ["-c:a", "libopus", "-b:a", "32k", "-f", "webm"]
MADE_BY = f"Kokoro-82M v1.0 {VOICE} {SPEED}, opus 32k"  # an index made otherwise (the first MP3s) is recorded again
COMMENT = "Synthetic speech (Kokoro-82M, voice bf_emma), quizjet.app"
WORD_RE = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")  # the same as WORD_RE in assets/reader.js
BUCKET, CDN = "quizjet-public", "https://cdn.quizjet.app/"
# R2's free 10 GB is for the whole account, the bot's private user-media bucket included. --upload refuses to go past
# this; raise it on purpose (past 10 GB, R2 bills about $0.015 per GB-month).
R2_BUCKETS, R2_LIMIT = ("quizjet-public", "quizjet-media"), 9 * 10**9
API = "https://api.cloudflare.com/client/v4/"


def sha12(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def fetch_models(models: Path) -> None:
    models.mkdir(parents=True, exist_ok=True)
    for name, digest in MODEL_FILES.items():
        path = models / name
        if not path.exists():
            print(f"downloading {name}", flush=True)
            urllib.request.urlretrieve(MODEL_URL + name, path.with_suffix(".part"))
            path.with_suffix(".part").replace(path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit(f"{path}: SHA-256 differs from the pinned one; delete it to download again")


_tts = None


def _start(models: str, threads: int) -> None:
    global _tts
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    opts = ort.SessionOptions()
    opts.intra_op_num_threads, opts.inter_op_num_threads = threads, 1
    session = ort.InferenceSession(str(Path(models) / "kokoro-v1.0.onnx"), opts, providers=["CPUExecutionProvider"])
    _tts = Kokoro.from_session(session, str(Path(models) / "voices-v1.0.bin"))


def say(text: str):
    import numpy as np
    text = re.sub(r"\[\*\]|_", "", text).replace("’", "'").strip()  # Gutenberg footnote marks and italics
    if not re.search(r"[A-Za-z0-9]", text):
        return np.zeros(0, np.float32)
    audio, sr = _tts.create(text, voice=VOICE, lang=LANG, speed=SPEED)
    assert sr == SR, sr
    return audio


def write_audio(samples, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")  # --upload may run meanwhile: it only ever sees whole files
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    *ENCODE, "-metadata", "comment=" + COMMENT, str(part)],
                   input=samples.astype("<f4").tobytes(), check=True)
    part.replace(path)
    return sha12(path.read_bytes())


def record_chapter(job: tuple) -> tuple:
    import numpy as np
    slug, n, text, paragraphs, out = job
    parts, starts, at = [], [], 0
    for para in paragraphs:
        for k, sentence in enumerate(para):
            if parts:
                parts.append(np.zeros(round(SR * (SENTENCE_GAP if k else PARAGRAPH_GAP)), np.float32))
                at += len(parts[-1])
            starts.append(round(at / SR, 2))
            parts.append(say(sentence))
            at += len(parts[-1])
    return slug, n, text, starts, write_audio(np.concatenate(parts), Path(out) / "books" / slug / f"{n}.{EXT}")


def record_word(job: tuple) -> str:
    word, spelling, out = job
    write_audio(say(spelling + "."), Path(out) / "words" / f"{word}.{EXT}")  # the full stop: a statement, not a question
    return word


def read_index(path: Path) -> dict:
    index = json.loads(path.read_text()) if path.exists() else {}
    return index if index.get("voice") == MADE_BY else {"voice": MADE_BY, "chapters": {}}


def write_index(path: Path, index: dict) -> None:
    index["chapters"] = dict(sorted(index["chapters"].items(), key=lambda kv: int(kv[0])))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(".part").write_text(json.dumps(index, separators=(",", ":")) + "\n")
    path.with_suffix(".part").replace(path)  # a reader of the file never sees half of it


def chapter_jobs(books: list[dict], out: Path) -> list[tuple]:
    jobs = []
    for book in books:
        slug = book["slug"]
        local = read_index(out / "index" / f"{slug}.json")["chapters"]
        published = read_index(build_books.AUDIO_DIR / f"{slug}.json")["chapters"]  # already on R2
        for n, chapter in enumerate(book["chapters"], start=1):
            text, path, rec = build_books.text_hash(chapter), out / "books" / slug / f"{n}.{EXT}", local.get(str(n))
            if rec and rec["text"] == text and path.exists() and sha12(path.read_bytes()) == rec["audio"]:
                continue
            if published.get(str(n), {}).get("text") == text:
                continue
            jobs.append((slug, n, text, chapter["p"], str(out)))
    return jobs


def word_jobs(books: list[dict], out: Path) -> list[tuple]:
    spellings: dict[str, Counter] = {}
    for book in books:
        for chapter in book["chapters"]:
            for para in chapter["p"]:
                for sentence in para:
                    for m in WORD_RE.finditer(sentence):
                        spellings.setdefault(m[0].lower().replace("’", "'"), Counter())[m[0]] += 1
    return [(w, c.most_common(1)[0][0], str(out)) for w, c in sorted(spellings.items())
            if not (out / "words" / f"{w}.{EXT}").exists()]


def record(jobs: list[tuple], work, models: Path, n_jobs: int, out: Path) -> None:
    if not jobs:
        print("nothing to record")
        return
    fetch_models(models)
    started = time.time()
    with Pool(n_jobs, _start, (str(models), max(1, (os.cpu_count() or 2) // n_jobs))) as pool:
        for k, result in enumerate(pool.imap_unordered(work, jobs), start=1):
            if work is record_chapter:
                slug, n, text, starts, digest = result
                index = read_index(out / "index" / f"{slug}.json")
                index["chapters"][str(n)] = {"text": text, "audio": digest, "t": starts}
                write_index(out / "index" / f"{slug}.json", index)
                label = f"{slug} {n}"
            else:
                label = result
            if work is record_chapter or k % 500 == 0 or k == len(jobs):
                print(f"{k}/{len(jobs)} {label} ({time.time() - started:.0f} s)", flush=True)


def api(method: str, path: str, body: bytes | None = None, headers: dict | None = None) -> dict:
    token = os.environ.get("CLOUDFLARE_API_TOKEN") or sys.exit("CLOUDFLARE_API_TOKEN is not set")
    return json.loads(fetch(urllib.request.Request(API + path, data=body, method=method,
                                                   headers={"Authorization": "Bearer " + token, **(headers or {})})) or b"{}")


def fetch(req: urllib.request.Request) -> bytes:
    """The response body, retried on what waiting can fix: 429, 5xx and a dropped connection (2026-12-06: a reset
    from the CDN in the middle of a read-back ended an upload of thousands of files)."""
    for attempt in range(10):  # about 6 minutes: Cloudflare blocks the whole API for 5 after its rate limit is passed
        wait = min(2 ** attempt, 60)
        try:
            with urllib.request.urlopen(req, timeout=60) as res:
                return res.read()
        except urllib.error.HTTPError as err:
            if err.code != 429 and err.code < 500:
                raise
            after = err.headers.get("Retry-After", "")
            wait = max(wait, int(after) if after.isdigit() else 0)
        except OSError:  # URLError, a reset connection, a timeout
            pass
        time.sleep(wait)
    raise RuntimeError(f"{req.get_method()} {req.full_url}: gave up after 10 attempts")


def upload(out: Path) -> None:
    """Every recorded file under OUT to R2, then each one read back from the CDN and compared."""
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID") or api("GET", "accounts")["result"][0]["id"]
    ledger = out / "uploaded.json"  # key -> sha12 of what is on R2, so a re-run sends only new or changed files
    done = json.loads(ledger.read_text()) if ledger.exists() else {}
    files = [p for p in sorted(out.rglob(f"*.{EXT}")) if done.get("audio/" + p.relative_to(out).as_posix()) != sha12(p.read_bytes())]
    # R2 reports usage a few hours late, and a replaced file is counted twice here: both err on the safe side.
    used = sum(int(api("GET", f"accounts/{account}/r2/buckets/{b}/usage", headers={"cf-r2-jurisdiction": "eu"})["result"]["payloadSize"])
               for b in R2_BUCKETS)
    new = sum(p.stat().st_size for p in files)
    print(f"R2: {used / 1e9:.2f} GB used + {new / 1e9:.2f} GB to send, limit {R2_LIMIT / 1e9:.0f} GB", flush=True)
    if used + new > R2_LIMIT:
        sys.exit("refused: this would pass R2_LIMIT in scripts/build_audio.py (fewer books, or raise it on purpose)")
    lock, slot = threading.Lock(), [0.0]

    def send(path: Path) -> tuple[str, str]:
        # The Cloudflare API allows 1200 requests per 5 minutes for the whole account, dashboard and other tools
        # included: 2.5 a second leaves a third of it to them (2026-12-06: an upload found the API blocked).
        with lock:
            wait, slot[0] = slot[0] - time.monotonic(), max(slot[0], time.monotonic()) + 1 / 2.5
        time.sleep(max(0.0, wait))
        key, data = "audio/" + path.relative_to(out).as_posix(), path.read_bytes()
        api("PUT", f"accounts/{account}/r2/buckets/{BUCKET}/objects/{urllib.parse.quote(key)}", data,
            {"cf-r2-jurisdiction": "eu", "Content-Type": CONTENT_TYPE, "Cache-Control": "public, max-age=86400"})
        # The query string is a fresh cache key, so this reads R2 and not an older copy at the edge.
        check = urllib.request.Request(f"{CDN}{urllib.parse.quote(key)}?v={sha12(data)}",
                                       headers={"User-Agent": "quizjet-build-audio"})  # Cloudflare refuses Python-urllib
        if fetch(check) != data:
            raise RuntimeError(f"{key}: the CDN serves other bytes than were uploaded")
        return key, sha12(data)

    with ThreadPoolExecutor(6) as pool:
        for k, (key, digest) in enumerate(pool.map(send, files), start=1):
            done[key] = digest
            if k % 100 == 0 or k == len(files):
                ledger.write_text(json.dumps(done, indent=0, sort_keys=True))
                print(f"uploaded {k}/{len(files)}", flush=True)
    print(f"{len(done)} files on R2")
    for local in sorted((out / "index").glob("*.json")):  # the recorded chapters that are on R2 now -> _data/audio
        index, path = read_index(build_books.AUDIO_DIR / local.name), build_books.AUDIO_DIR / local.name
        for n, rec in read_index(local)["chapters"].items():
            if done.get(f"audio/books/{local.stem}/{n}.{EXT}") == rec["audio"]:
                index["chapters"][n] = rec
        if index["chapters"]:
            write_index(path, index)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("slugs", nargs="*", help="books to record (default: --level, else every book)")
    ap.add_argument("--level", help="comma-separated levels, e.g. A1,A2")
    ap.add_argument("--words", action="store_true", help="record every word of every book instead of chapters")
    ap.add_argument("--upload", action="store_true", help="send OUT to R2 instead of recording")
    ap.add_argument("--out", type=Path, default=Path("/tmp/quizjet-audio"))
    ap.add_argument("--models", type=Path, default=Path.home() / ".cache" / "kokoro")
    ap.add_argument("--jobs", type=int, default=2, help="parallel processes (2 on 4 cores is ~4.7x real time)")
    args = ap.parse_args()
    if args.upload:
        upload(args.out)
        return
    books = build_books.load_books(with_audio=False)
    if args.words:
        record(word_jobs(books, args.out), record_word, args.models, args.jobs, args.out)
        return
    levels = set(args.level.split(",")) if args.level else None
    chosen = [b for b in books if (b["slug"] in args.slugs if args.slugs else not levels or b["level"] in levels)]
    if args.slugs and len(chosen) != len(args.slugs):
        sys.exit(f"unknown book: {sorted(set(args.slugs) - {b['slug'] for b in chosen})}")
    record(chapter_jobs(chosen, args.out), record_chapter, args.models, args.jobs, args.out)


if __name__ == "__main__":
    main()
