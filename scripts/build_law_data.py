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

BROKEN = re.compile(r"স্ন(?![েিা]হ|া[নত])|[ািীুূৃেৈ]্|(^|\s)[ািীুূৃেৈ]|[ািীুূৃ][ািীুূৃ]")  # old-font leftovers that cannot be repaired safely


def norm(t):
    t = t.replace("৷", "।").replace("\u200c", "").replace("স্ত্ত", "স্তু").replace("ু্য", "্যু").replace("সত্দ", "স্ত").replace("ত্স", "ৎস").replace("বলবত্ ", "বলবৎ ")
    # Old-font leftovers in the saved Labour Act text
    for a, b in (("ৰ", "ক্ষ"), ("শিস্নষ্ট", "শ্লিষ্ট"), ("উলিস্নখ", "উল্লিখ"), ("উলেস্নখ", "উল্লেখ"), ("নত্দ", "ন্ত"), ("অনূ্যন", "অন্যূন"), ("কিছু্ই", "কিছুই")):
        t = t.replace(a, b)
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", t)).strip()

IF_ONLY = "তবে শর্ত থাকে যে"
LIMITS = re.compile("তবে|শর্ত|ব্যতীত|ব্যতিরেকে|ব্যতিক্রম|সাপেক্ষে|যদি|ক্ষেত্রে|হইলে|থাকিলে|অন্যথা|না কেন|ছাড়া|পর্যন্ত|নিম্ন|যথা")


def one_line(t):
    return re.sub(r"\s+", " ", t).strip(" ,:;ঃ।-–—")


def conditions(act, n, head, unit, key, claim):
    """Questions on whether a rule holds without conditions. The rule and the condition stay in the law's own words;
    only the fixed wording around them is added. -> (question, answer, type)"""
    passage = f"{act}, ধারা {n} ({head}): {unit}"
    text = re.sub(r"^\([^)]+\)\s*", "", unit)
    if text.count(IF_ONLY) == 1 and "আরও শর্ত" not in text and "আরো শর্ত" not in text and "ব্যাখ্যা" not in text:
        rule, cond = (one_line(x) for x in text.split(IF_ONLY))
        if 40 < len(rule) < 480 and 25 < len(cond) < 420 and "।" not in cond:
            if claim:
                q = pick(["একজন বললেন, এই নিয়ম কোনো শর্ত ছাড়াই সব সময় খাটে। কথাটি কি ঠিক?", "এই ধারার নিয়মটি কি শর্তহীন?",
                          "এখানে তো কোনো ব্যতিক্রম বা শর্ত নেই, তাই না?", "শুধু মূল নিয়মটুকু জানলেই কি চলবে, নাকি আর কোনো শর্ত আছে?"], key, "q")
                lead = pick(["না, নিয়মটি শর্তহীন নয়।", "না, এখানে একটি শর্ত আছে।"], key, "l") if "নাকি" not in q else "মূল নিয়মটুকু জানলে চলবে না, একটি শর্তও আছে।"
            else:
                q = pick(["এই নিয়মের শর্ত বা ব্যতিক্রম কী?", "মূল নিয়মটি কী, আর তার শর্ত কী?", "“তবে শর্ত থাকে যে” বলে এখানে কী বোঝানো হয়েছে?"], key, "q")
                lead = "এখানে একটি মূল নিয়ম আছে, আর তার সঙ্গে একটি শর্ত আছে।"
            yield grounded(passage, q, key), f"{lead}\n\nমূল নিয়ম: {rule}।\nশর্ত বা বাড়তি বিধান: {cond}।\n\n“তবে শর্ত থাকে যে” কথাটির পরের অংশ মূল নিয়মকে সীমিত করে, বা তার সঙ্গে শর্ত, ব্যতিক্রম কিংবা বাড়তি বিধান যোগ করে। তাই দুটি অংশ একসঙ্গে মানতে হবে।", "law_condition"
        return
    first = text.split("।")[0]
    m = re.match(r"([^,।:;()]{8,90}) সাপেক্ষে,", first)
    if m and "বিধানাবলি" not in m[1] and "বিধান" not in m[1] and len(first) < 480:
        q = pick(["এই কাজ কি কোনো শর্ত ছাড়াই করা যায়?", "এই নিয়মে কি কোনো শর্ত নেই?"], key, "q") if claim else pick(["এখানে “সাপেক্ষে” কথাটির মানে কী?", "এই নিয়ম কোন শর্তে খাটে?"], key, "q")
        lead = "না, শর্ত আছে। " if "ছাড়াই" in q else "শর্ত আছে। " if claim else ""
        yield grounded(passage, q, key), f"{lead}ধারাটিতে “{one_line(m[1])} সাপেক্ষে” লেখা আছে। “সাপেক্ষে” মানে নিয়মটি ওই শর্তের অধীন: শর্তটি মানা হলে তবেই নিয়মটি খাটবে।\n\nপুরো নিয়ম: {one_line(first)}।", "law_condition"
        return
    m = re.search(r"([^ ,।:;()]+ )?([^ ,।:;()]+ )?((?:পূর্বানুমতি|পূর্বানুমোদন|অনুমতি|অনুমোদন|সম্মতি|লাইসেন্স|আদেশ|নোটিশ|নিবন্ধন|পারমিট|সনদ)) (ব্যতীত|ব্যতিরেকে)", first)
    if m and re.search("(যাইবে|পারিবে|পারিবেন|করিবে|করিবেন) না$", first.strip()) and len(first) < 480 and not re.search("যদি|তাহা হইলে", first):
        q = pick([f"{m[3]} ছাড়াই কি এটি করা যাবে?", f"কেউ বললেন, {m[3]} না থাকলেও এটি করা যায়। ঠিক বলেছেন?"], key, "q") if claim else f"এখানে “{m[3]} {m[4]}” কথাটির মানে কী?"
        lead = ("না। " if "কি এটি" in q else "না, ঠিক বলেননি। ") if claim else ""
        yield grounded(passage, q, key), f"{lead}“{m[3]} {m[4]}” মানে {m[3]} ছাড়া। অর্থাৎ {m[3]} না থাকলে ধারাটি কাজটি করতে নিষেধ করে।\n\nপুরো নিয়ম: {one_line(first)}।", "law_condition"
        return
    if not LIMITS.search(text) and 90 < len(text) < 420 and claim and h(key, "plain") % 9 == 0:
        q = pick(["এই নিয়মের কোনো শর্ত বা ব্যতিক্রম কি এখানে লেখা আছে?", "এই ধারায় কি “তবে শর্ত থাকে যে” ধরনের কোনো শর্ত আছে?"], key, "q")
        yield grounded(passage, q, key), f"না, দেওয়া অংশে আলাদা কোনো শর্ত বা ব্যতিক্রম লেখা নেই। নিয়মটি হলো: {one_line(text)}।\n\nতবে আইনের অন্য ধারায় শর্ত থাকতে পারে।", "law_no_condition"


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
        if BROKEN.search(q + " " + a):
            skipped["rows with damaged letters"] += 1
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
                   "tax rate that budgets change" if re.match("আ.{1,2}কর আইন", act) and re.search("%|শতাংশ", text) else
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
            units = [p.strip() for p in re.split(r"(?:(?<=।)|(?<=:)|^)\s*(?=\([০-৯]+[ক-হ]?\)\s)", body)
                     if p.strip()]
            for u in units:
                if len(u) < 950 and u.endswith("।"):
                    for claim in (1, 0):  # once as a wrong claim, once as an open question
                        for q, a, qt in conditions(act, n, head, u, d["id"] + u[:12], claim):
                            add(d, q, a, qt)

            if len(body) <= LIMIT:
                penal = "দণ্ড" in head and "দণ্ডিত" in body
                if penal:
                    q = f"{act} অনুযায়ী ‘{head}’ কী?"
                else:
                    q = pick(["{a} অনুযায়ী ‘{x}’ বিষয়ে নিয়ম কী?", "‘{x}’ নিয়ে {a} কী বলে?", "{a}-এর {n} ধারায় কী বলা আছে?"], head, act).format(a=act, x=head, n=n)
                add(d, q, f"{act}-এর {n} ধারা ({head}) অনুযায়ী:\n{body}\n\n{NOTE}", "law_penalty" if penal else "law_section")
                # asked about a punishment the section does not set
                if not re.search("দণ্ড|জরিমানা|শাস্তি|অপরাধ", body) and len(body) > 150 and h(d["id"]) % 4 == 0:
                    add(d, grounded(f"{act}, ধারা {n} ({head}): {body}", pick(["এটি না মানলে কত টাকা জরিমানা হবে?", "এই নিয়ম ভাঙলে শাস্তি কী?", "এটি অমান্য করলে কি জেল হতে পারে?"], d["id"], "pq"), d["id"]),
                        pick(["দেওয়া ধারায় শাস্তির কথা বলা নেই। আইনের দণ্ড-সংক্রান্ত ধারা আলাদাভাবে দেখতে হবে।", "এই অংশ থেকে তা বলা যায় না, কারণ এখানে কোনো শাস্তি বা জরিমানার উল্লেখ নেই।",
                              "ধারাটিতে এ বিষয়ে কিছু লেখা নেই। শাস্তি থাকলে তা আইনের অন্য ধারায় থাকবে।"], d["id"], "pa"), "law_not_in_passage")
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
