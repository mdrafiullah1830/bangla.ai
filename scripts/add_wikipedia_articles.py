"""Add hand-picked Bengali Wikipedia articles from Wikimedia's own dataset copy.

Source: huggingface.co/datasets/wikimedia/wikipedia, config 20231101.bn (two parquet files).
Usage: add_wikipedia_articles.py PICKS.json FILE.parquet [FILE.parquet ...]   PICKS = {"T43": ["title", ...], ...}
Writes corpus/additions/wikipedia_20231101.jsonl. Needs pyarrow.
"""
import hashlib, json, re, sys
from pathlib import Path
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]


def one_form(t):
    """Bengali য়/ড়/ঢ় can be typed as one or two characters."""
    return t.replace("\u09af\u09bc", "\u09df").replace("\u09a1\u09bc", "\u09dc").replace("\u09a2\u09bc", "\u09dd")


def corpus_shape(text):
    """Three line breaks before a section heading, as in corpus/validated.jsonl."""
    out = []
    for b in re.split(r"\n\s*\n", text.strip()):
        first, _, rest = b.partition("\n")
        out.append(("\n\n\n" + first.strip() + "\n" + rest.strip()) if rest.strip() and len(first.strip()) <= 45 and "।" not in first else "\n" + b.strip())
    return "".join(out).strip()


def main():
    picks = {one_form(t): topic for topic, ts in json.load(open(sys.argv[1], encoding="utf-8")).items() for t in ts}
    rows = []
    for p in sys.argv[2:]:
        for r in pq.read_table(p).to_pylist():
            t = one_form(r["title"])
            if t in picks:
                text = corpus_shape(r["text"])
                rows.append({"id": "WIKI23-" + r["id"], "split_group": r["title"], "topic_id": picks.pop(t), "text": text,
                             "source_url": r["url"], "revision_or_version": "dump 2023-11-01", "license": "CC BY-SA 4.0",
                             "content_hash": hashlib.sha256(text.encode()).hexdigest()})
    with open(ROOT / "corpus/additions/wikipedia_20231101.jsonl", "w", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    print(len(rows), "articles added; not found:", list(picks))


if __name__ == "__main__":
    main()
