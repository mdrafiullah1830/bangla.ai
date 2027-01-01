#!/usr/bin/env python3
"""Build the separate law pack from saved bdlaws.minlaw.gov.bd sections.

Kept apart from the Wikipedia pack because Bangladeshi Acts are government works under
copyright (Copyright Act 2023, ss. 2(49), 14, 28). Rows say license "government_work_permission_needed".

A section is used whole or by whole sub-section, so provisos and exceptions are never cut off.
Usage: build_law_data.py STAGING_DIR   (the folder holding labour_rights/, tax_customs/, ...)
"""
import collections, hashlib, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_training_data import ROOT, grounded, pick, read, h  # noqa: E402

OUT = ROOT / "training_data" / "law"
FOLDERS = "labour_rights tax_customs land_property food_safety traffic_police".split()
LIMIT = 750
NOTE = "আইনটি পরে সংশোধিত হয়ে থাকতে পারে, তাই সিদ্ধান্ত নেওয়ার আগে হালনাগাদ পাঠ দেখে নিন।"
BORING = re.compile("সংক্ষিপ্ত শিরোনাম|প্রবর্তন|ইংরেজি|রহিতকরণ|হেফাজত|বিধি প্রণয়ন|প্রবিধান|অস্পষ্টতা|অসুবিধা দূরীকরণ|তফসিল|প্রাধান্য|বিলুপ্ত|সংশোধন|জনসেবক")


def norm(t):
    t = t.replace("৷", "।").replace("\u200c", "").replace("স্ত্ত", "স্তু").replace("ু্য", "্যু").replace("সত্দ", "স্ত").replace("ত্স", "ৎস").replace("বলবত্ ", "বলবৎ ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", t)).strip()


def main():
    base = Path(sys.argv[1])
    reserved = {x for v in json.load(open(ROOT / "training_data" / "reserved_groups.json", encoding="utf-8")).values() for x in v}
    # The saved Labour Act 2006 text predates the 2026 amendment: leave out every section that Act touched.
    amended = set()
    for d in read(base / "labour_rights" / "documents.jsonl"):
        if d["is_amendment_act"] and "ধারা" in d["heading_bn"]:
            amended |= {("SRC-BD-BLA-2006", x) for x in re.findall(r"[০-৯]+[ক-হ]?", d["heading_bn"].split("ধারা", 1)[1])}
    rows = {"train": [], "validation": []}
    skipped = collections.Counter()
    seen = set()

    def add(doc, q, a, qt):
        if q in seen:
            return
        seen.add(q)
        rows[doc["split"]].append({
            "id": "LAW-" + hashlib.sha256((q + a).encode()).hexdigest()[:12],
            "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}],
            "topic_id": doc["topic_id"], "question_type": qt, "split_group": doc["split_group"],
            "evidence": doc["evidence_locator"], "source_url": doc["source_url"],
            "source_revision": doc["retrieved_at"], "license": "government_work_permission_needed",
            "attribution": doc["attribution"]})

    for folder in FOLDERS:
        for d in read(base / folder / "documents.jsonl"):
            text, head, act, n = norm(d["text"]), norm(d["heading_bn"]), d["act_title_bn"], d["section_number_bn"]
            why = ("reserved for testing" if d["split"] == "test" or d["split_group"] in reserved else
                   "amending act" if d.get("is_amendment_act") else
                   "changed by the 2026 labour amendment" if (d["source_id"], n) in amended else
                   "amended text with editor's brackets" if re.search(r"[\[\]]|\*\*", text + head) else
                   "repealed or procedural" if BORING.search(head) or "বিলুপ্ত" in text else "")
            if why:
                skipped[why] += 1
                continue
            body = re.sub(r"^[০-৯]+[ক-হ]?\s*[।.]\s*", "", text)

            if re.match("সংজ্ঞা", head):
                for m in re.finditer(r"\([০-৯]+[ক-হ]?\)\s*[‘“\"']+([^’”\"']{2,60})[’”\"']+\s*(অর্থ .*?)(?=;\s*(?:এবং|ও)?\s*\([০-৯]+[ক-হ]?\)|$)", body, re.S):
                    term, mean = m.group(1).strip(), m.group(2).strip(" ;।\n")
                    if 20 < len(mean) < LIMIT:
                        q = pick(["{a}-এ ‘{t}’ বলতে কী বোঝানো হয়েছে?", "{a} অনুযায়ী ‘{t}’ কাকে বলে?"], act, term).format(a=act, t=term)
                        add(d, q, f"{act}-এর {n} ধারা অনুযায়ী, ‘{term}’ {mean}।", "law_definition")
                continue
            if len(body) <= LIMIT:
                penal = "দণ্ড" in head and "দণ্ডিত" in body
                if penal:
                    q = f"{act} অনুযায়ী ‘{head}’ কী?"
                else:
                    q = pick(["{a} অনুযায়ী ‘{x}’ বিষয়ে নিয়ম কী?", "‘{x}’ নিয়ে {a} কী বলে?", "{a}-এর {n} ধারায় কী বলা আছে?"], head, act).format(a=act, x=head, n=n)
                add(d, q, f"{act}-এর {n} ধারা ({head}) অনুযায়ী:\n{body}\n\n{NOTE}", "law_penalty" if penal else "law_section")
                # asked about a punishment the section does not set
                if not re.search("দণ্ড|জরিমানা|শাস্তি|অপরাধ", body) and len(body) > 150 and h(d["id"]) % 4 == 0:
                    add(d, grounded(f"{act}, ধারা {n} ({head}): {body}", "এটি না মানলে কত টাকা জরিমানা হবে?", d["id"]),
                        f"দেওয়া ধারায় জরিমানার পরিমাণ বলা নেই। আইনের দণ্ড-সংক্রান্ত ধারা আলাদাভাবে দেখতে হবে।", "law_not_in_passage")
            else:
                parts = re.split(r"(?:(?<=।)|(?<=:)|^)\s*(?=\([০-৯]+[ক-হ]?\)\s)", body)
                subs = [p.strip() for p in parts if re.match(r"\([০-৯]+[ক-হ]?\)", p.strip())]
                passage = body if len(body) < 1300 else None
                for p in sorted(subs, key=lambda x: h(x))[:3]:
                    num = re.match(r"\(([^)]+)\)", p).group(1)
                    txt = re.sub(r"^\([^)]+\)\s*", "", p)
                    if not 80 < len(txt) < LIMIT or not txt.endswith("।"):
                        continue
                    q = f"{act}-এর {n} ধারার ({num}) উপধারায় ‘{head}’ বিষয়ে কী বলা আছে?"
                    a = f"{act}-এর {n} ধারার ({num}) উপধারা অনুযায়ী:\n{txt}"
                    if passage and h(d["id"], num) % 2:
                        add(d, grounded(f"{act}, ধারা {n} ({head}): {passage}", f"({num}) উপধারায় কী বলা আছে?", d["id"] + num), a, "law_grounded")
                    else:
                        add(d, q, f"{a}\n\n{NOTE}", "law_subsection")
                if not subs:
                    skipped["too long to answer whole"] += 1
    OUT.mkdir(parents=True, exist_ok=True)
    for s, rs in rows.items():
        with open(OUT / f"{s}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rs)
    rep = {"rows": {s: len(r) for s, r in rows.items()}, "by_type": collections.Counter(x["question_type"] for r in rows.values() for x in r),
           "by_topic": collections.Counter(x["topic_id"] for r in rows.values() for x in r), "sections_skipped": skipped}
    json.dump(rep, open(OUT / "report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
