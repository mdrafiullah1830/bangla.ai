#!/usr/bin/env python3
"""Score saved answers: python score.py --tests testset.json base.jsonl tuned.jsonl

A keyword check, not a judge: every "must" group needs one of its spellings in
the answer, and no "must_not" phrase may appear. Read the failures (--show) and
a sample of the passes before trusting a number.
"""
import argparse, collections, json, unicodedata
from pathlib import Path

DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")


def norm(s):
    return " ".join(unicodedata.normalize("NFC", s).translate(DIGITS).lower().split())


def passed(t, answer):
    x = norm(answer) + " "
    bangla = sum("\u0980" <= c <= "\u09ff" for c in x) > 0.4 * sum(c.isalpha() or "\u0980" <= c <= "\u09ff" for c in x)
    return (bangla and "\ufffd" not in x
            and all(any(" ".join(norm(w).split()) in x for w in g) for g in t["must"])
            and not any(norm(w) in x for w in t["must_not"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", nargs="+")
    ap.add_argument("--tests", required=True)
    ap.add_argument("--show", action="store_true", help="print failed answers")
    a = ap.parse_args()
    tests = {t["id"]: t for t in json.loads(Path(a.tests).read_text("utf-8"))}
    for path in a.answers:
        rows = [json.loads(l) for l in Path(path).read_text("utf-8").splitlines()]
        total, good = collections.Counter(), collections.Counter()
        for r in rows:
            t = tests[r["id"]]
            ok = passed(t, r["answer"])
            total[t["type"]] += 1
            good[t["type"]] += ok
            if a.show and not ok:
                print(f"\n{r['id']} [{t['type']}] {t['question']}\n  expected: {t['reference']}\n  got: {r['answer'][:400]}")
        print(f"\n{path}: {sum(good.values())}/{sum(total.values())}" + ("" if len(rows) == len(tests) else f"  (only {len(rows)} of {len(tests)} answered)"))
        for k in total:
            print(f"  {k:8} {good[k]}/{total[k]}")


if __name__ == "__main__":
    main()
