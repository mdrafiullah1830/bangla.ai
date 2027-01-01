"""Automatic checks for the rebuilt question-answer files. Exits 1 when a rule is broken."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_CHARS = 2600  # question + answer

def read(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def squash(t):
    return re.sub(r"[^\u0980-\u09ffA-Za-z0-9]", "", re.sub(r"\[[^\]]*\]", "", t))

def groups(x):
    if isinstance(x, str): yield x
    elif isinstance(x, dict):
        for v in x.values(): yield from groups(v)
    elif isinstance(x, list):
        for v in x: yield from groups(v)

def main(folder, sources):
    reserved = set(groups(json.load(open(ROOT / "training_data/reserved_groups.json", encoding="utf-8"))))
    reserved |= {r["split_group"] for r in read(ROOT / "evaluation/heldout.jsonl")}
    text = {}
    for p in sources:
        for r in read(p):
            text[r["split_group"]] = text.get(r["split_group"], "") + squash(r["text"])
    bad, ids, qs, by = [], set(), {}, {}
    for split in ("train", "validation"):
        for r in read(Path(folder) / f"{split}.jsonl"):
            u, a = r["messages"][0]["content"], r["messages"][1]["content"]
            e, g = r["id"], r["split_group"]
            by.setdefault(g, set()).add(split)
            if g in reserved: bad.append((e, "reserved source"))
            if e in ids: bad.append((e, "repeated id"))
            if u in qs: bad.append((e, "repeated question"))
            ids.add(e); qs[u] = 1
            if not u.strip() or not a.strip(): bad.append((e, "empty"))
            if len(u) + len(a) > MAX_CHARS: bad.append((e, f"long {len(u) + len(a)}"))
            if r["question_type"] == "not_in_passage": continue
            # The subject's name may have been put in front, so each sentence is checked without its opening words
            for s in re.split(r"(?<=[।?!]) ", r["evidence"]):
                t = squash(" ".join(re.sub("^" + re.escape(g if s.startswith(g) else re.sub(r" *\\([^)]*\\)$", "", g)) + r"[\u0980-\u09ff-]*", "", s).split()[-6:]))
                if t and t not in text.get(g, ""): bad.append((e, "not in source: " + s[:80]))
    bad += [(g, "in both splits") for g, s in by.items() if len(s) > 1]
    print(f"{folder}: {len(ids)} rows, {len(by)} sources, {len(bad)} problems")
    for b in bad[:25]: print("  ", *b)
    return bad

if __name__ == "__main__":
    src = [ROOT / "corpus/validated.jsonl", *sorted((ROOT / "corpus/additions").glob("*.jsonl"))]
    sys.exit(bool(main(ROOT / "training_data/wiki", src)))
