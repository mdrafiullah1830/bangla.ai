#!/usr/bin/env python3
"""Check training rows, keep test sources out, and write train/valid files.

Usage: python3 training/prepare.py --rows approved.jsonl --tests testset.json \
         --reserved reserved_groups.json --out build/data [--tokenizer DIR_OR_ID]

Each row needs: id, split_group, messages ([system,] user, assistant).
Rows are dropped (and listed in report.json) when they are malformed, belong to
a reserved group, copy a test passage or test question, or are too long.
"""
import argparse, collections, json, random, unicodedata
from pathlib import Path

from answer import SYSTEM


def norm(s):
    return " ".join(unicodedata.normalize("NFC", s).split())


def shingles(s, k=12):
    s = norm(s)
    return {s[i:i + k] for i in range(max(0, len(s) - k + 1))}


def problem(row, reserved, passages, questions):
    msgs = row.get("messages") or []
    roles = [m.get("role") for m in msgs]
    if roles not in (["user", "assistant"], ["system", "user", "assistant"]):
        return "bad_roles"
    if not row.get("id") or not row.get("split_group"):
        return "no_id_or_group"
    user, answer = msgs[-2]["content"], msgs[-1]["content"]
    if not user.strip() or not answer.strip():
        return "empty"
    if "\ufffd" in user + answer:
        return "broken_text"
    if str(row["split_group"]) in reserved:
        return "reserved_group"
    if norm(user) in questions:
        return "test_question"
    for part in (user, answer):
        sh = shingles(part)
        if len(sh) >= 40 and any(len(sh & p) / len(sh) > 0.5 for p in passages):
            return "copies_test_passage"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True, nargs="+")
    ap.add_argument("--tests", required=True)
    ap.add_argument("--reserved", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tokenizer")
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--valid-share", type=float, default=0.05)
    a = ap.parse_args()

    tests = json.loads(Path(a.tests).read_text("utf-8"))
    passages = [shingles(t["passage"]) for t in tests if t["passage"]]
    questions = {norm(t["question"]) for t in tests}
    reserved = {g for v in json.loads(Path(a.reserved).read_text("utf-8")).values() for g in v}
    tok = None
    if a.tokenizer:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(a.tokenizer)

    kept, dropped, seen, lengths = [], [], set(), []
    for path in a.rows:
        for line in Path(path).read_text("utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            why = problem(row, reserved, passages, questions)
            key = tuple(norm(m["content"]) for m in row.get("messages", [])[-2:])
            if not why and key in seen:
                why = "duplicate"
            if not why and tok:
                n = len(tok.apply_chat_template(row["messages"], tokenize=True, return_dict=True)["input_ids"])
                lengths.append(n)
                if n > a.max_tokens:
                    why = "too_long"
            if why:
                dropped.append({"id": row.get("id"), "reason": why})
            else:
                seen.add(key)
                kept.append(row)

    # Validation is split by source group, so no article is on both sides.
    # A split already given in the rows is kept.
    groups = sorted({str(r["split_group"]) for r in kept})
    random.Random(7).shuffle(groups)
    valid = {str(r["split_group"]) for r in kept if r.get("split") == "validation"}
    if not valid and len(groups) > 1:
        valid = set(groups[:max(1, round(len(groups) * a.valid_share))])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", [r for r in kept if str(r["split_group"]) not in valid]),
                       ("valid", [r for r in kept if str(r["split_group"]) in valid])):
        with (out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                msgs = r["messages"]
                if msgs[0]["role"] != "system":  # train with the same system text the tests and app use
                    msgs = [{"role": "system", "content": SYSTEM}] + msgs
                f.write(json.dumps({"messages": msgs}, ensure_ascii=False) + "\n")
        print(name, len(rows))
    report = {"kept": len(kept), "dropped": collections.Counter(d["reason"] for d in dropped),
              "longest_tokens": max(lengths, default=None), "total_tokens": sum(lengths),
              "dropped_rows": dropped}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), "utf-8")
    print({k: v for k, v in report.items() if k != "dropped_rows"})


if __name__ == "__main__":
    main()
