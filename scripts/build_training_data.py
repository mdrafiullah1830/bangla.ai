#!/usr/bin/env python3
"""Build BanglaBot training data v2 from Bengali Wikipedia articles.

Replaces the v1.1 generator (scripts/validate_and_qa.py), whose questions were the
first 60 characters of the answer sentence plus a fixed suffix.

Every factual answer is source text: whole sentences, never cut. The only changes are
removal of empty or foreign-script brackets and archive notes, and replacing a leading
"এটি" with the article's title. Questions come from templates that name the article in full.

Inputs : corpus/validated.jsonl, corpus/additions/*.jsonl, training_data/article_topics.json,
         instructions/{train,validation,test}.jsonl, evaluation/heldout.jsonl
Outputs: training_data/wiki/{train,validation}.jsonl, training_data/wiki/report.json
"""
import argparse, collections, glob, hashlib, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "training_data" / "wiki"
LICENSE = "CC BY-SA 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"
MAX_ANSWER, MAX_PASSAGE = 480, 900

SKIP_HEADINGS = re.compile(
    "তথ্যসূত্র|আর[ওো] দেখুন|আর[ওো] পড়ুন|বহিঃসংযোগ|চিত্রশালা|গ্যালারি|টীকা|পাদটীকা|গ্রন্থপঞ্জি|গ্রন্থাগার|"
    "উৎস|সূত্র|তালিকা|বিবিধ|অন্যান্য|উপসংহার|সমালোচনা|বিতর্ক|অনিয়ম|কেলেঙ্কারি|উল্লেখযোগ্য|জনপ্রতিনিধি|"
    "মহাপরিচালক|উপাচার্য|চেয়ারম্যান|মন্ত্রীগণ|বর্তমান|শিক্ষক|পুরস্কার|প্রতিক্রিয়া|ফলাফল")
# Office holders and "now" claims go stale; drop them rather than teach them.
STALE = re.compile(
    r"বর্তমানে |বর্তমান (?!বাংলাদেশ|ভারত|পাকিস্তান)|(উপদেষ্টা|চেয়ারম্যান|গভর্নর|সভাপতি|মহাপরিচালক|উপাচার্য|অধ্যক্ষ|মন্ত্রী|মেয়র|সচিব) (হলেন|হচ্ছেন)"
    r"|(মন্ত্রী|উপদেষ্টা|চেয়ারম্যান|গভর্নর|উপাচার্য|অধ্যক্ষ|সচিব|মেয়র) (হিসেবে|হিসাবে) .*(দায়িত্ব পালন করছেন|নিযুক্ত আছেন|কর্মরত)"
    r"|সম্প্রতি|এখন পর্যন্ত|(গত|বিগত) [^ ]+ (বছর|দশক|মাস)|আগামী (বছর|[০-৯])|সর্বশেষ|চলতি বছর|এই মুহূর্তে")
OPENER = re.compile(
    r"^(এছাড়া|এ ছাড়া|কিন্তু|তবে|ফলে|তাই|এর ফলে|এ কারণে|এই কারণে|এজন্য|এ জন্য|অতএব|সুতরাং|তারপর|এরপর|পরে |পরবর্তীতে|"
    r"অন্যদিকে|অপরদিকে|এদিকে|একইভাবে|যেমন|অর্থাৎ|উদাহরণ|এবং|আর |আবার|তাছাড়া|উপরন্তু|এমনকি|সেখানে|এখানে|এতে|এসব|এগুলো|"
    r"সেই|তার |তাঁর |তাদের|তাঁদের|তিনি|সে |তারা|তাঁরা|এভাবে|ও |বা |যা |যার |যে |যেটি|যেখানে|উক্ত|উপরোক্ত|নিচে|নিম্ন|উপরে|এদের|এঁদের|এই |এ |এর |এরা)")
SENSITIVE = re.compile("যৌন|ধর্ষণ|আত্মহত্যা|পর্নো|ছাত্রলীগ|ছাত্রদল|ছাত্রশিবির")
BEGAN = re.compile("^[^।]*(প্রতিষ্ঠিত|প্রতিষ্ঠা|যাত্রা শুরু|সূচনা|স্থাপিত|গড়ে ও)")
# Rates, fees and prices change every budget; keep them only when the sentence says which year.
RATE = re.compile(r"(হার|হারে|ফি|মূল্য|দাম|বেতন|মজুরি|কর|আয়কর|ভ্যাট|শুল্ক)\b.*(%|শতাংশ|টাকা)|(%|শতাংশ|টাকা).*(হার|হারে|ফি|মূল্য|দাম|বেতন|মজুরি|কর|আয়কর|ভ্যাট|শুল্ক)")
PLACES = re.compile("^(ভারত|ডেনমার্ক|কম্বোডিয়া|নরওয়ে|সুইডেন|ফিনল্যান্ড|মালয়েশিয়া|ইন্দোনেশিয়া|সিঙ্গাপুর|থাইল্যান্ড|ভিয়েতনাম|ফিলিপাইন|তুরস্ক|ইরান|ইরাক|মিশর|সৌদি আরব|সংযুক্ত আরব আমিরাত|নেদারল্যান্ডস|বেলজিয়াম|সুইজারল্যান্ড|অস্ট্রিয়া|পোল্যান্ড|গ্রিস|পর্তুগাল|আয়ারল্যান্ড|ইংল্যান্ড|স্কটল্যান্ড|মেক্সিকো|চিলি|কেনিয়া|নাইজেরিয়া|ইসরায়েল|হংকং|তাইওয়ান|দক্ষিণ কোরিয়া|উত্তর কোরিয়া|আফগানিস্তান|মালদ্বীপ|ইউরোপীয় ইউনিয়ন|কানাডা|আফ্রিকা|যুক্তরাষ্ট্র|মার্কিন যুক্তরাষ্ট্র|যুক্তরাজ্য|অস্ট্রেলিয়া|ইউরোপ|জাপান|চীন|পাকিস্তান|নিউজিল্যান্ড|ব্রাজিল|আর্জেন্টিনা|এশিয়া|"
                    "মধ্যপ্রাচ্য|উত্তর আমেরিকা|দক্ষিণ আমেরিকা|লাতিন আমেরিকা|দক্ষিণ আফ্রিকা|জার্মানি|ফ্রান্স|রাশিয়া|ইতালি|স্পেন|নেপাল|ভুটান|মিয়ানমার|শ্রীলঙ্কা|আন্তর্জাতিক|বিশ্ব)$")
PERSON = re.compile(r"একজন [^।]{0,160}(ছিলেন|হলেন|হচ্ছেন)|(ছিলেন|হলেন|হচ্ছেন) [^।]{0,60}একজন|^[^।(]{2,60}\((জন্ম|মৃত্যু|[^)]{0,40}[–-] ?[^)]{0,40}[০-৯]{4})[^)]*\)[^।]*(একজন|ছিলেন|হলেন)")
YEAR = re.compile(r"(?<![০-৯])(1[5-9][0-9]{2}|20[0-2][0-9]|১[৫-৯][০-৯]{2}|২০[০-২][০-৯])(?![০-৯])")
TO_BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
TO_EN = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


DISTRICTS = ("ঢাকা গাজীপুর নারায়ণগঞ্জ টাঙ্গাইল ফরিদপুর কুমিল্লা চাঁদপুর নোয়াখালী ফেনী চট্টগ্রাম কক্সবাজার সিলেট মৌলভীবাজার হবিগঞ্জ "
             "সুনামগঞ্জ রাজশাহী নাটোর নওগাঁ পাবনা বগুড়া সিরাজগঞ্জ রংপুর দিনাজপুর কুড়িগ্রাম খুলনা যশোর সাতক্ষীরা কুষ্টিয়া ঝিনাইদহ "
             "মাগুরা নড়াইল বাগেরহাট বরিশাল ভোলা পটুয়াখালী ময়মনসিংহ জামালপুর নেত্রকোণা কিশোরগঞ্জ রাঙ্গামাটি বান্দরবান মুন্সীগঞ্জ নরসিংদী "
             "মানিকগঞ্জ শরীয়তপুর মাদারীপুর গোপালগঞ্জ রাজবাড়ী লক্ষ্মীপুর ব্রাহ্মণবাড়িয়া").split()


def h(*parts):
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest(), 16)


def pick(options, *key):
    return options[h(*key) % len(options)]


def clean(t):
    t = t.replace("\u200b", "").replace("\u200d\u200c", "").replace("\ufeff", "").replace("৷", "।").replace("\xa0", " ")
    t = re.sub("(?<!\u09cd)\u200c", "", t)
    t = re.sub(r"ওয়েব্যাক মেশিনে আর্কাইভকৃত [^।\n]{0,40}তারিখে", "", t)
    t = re.sub(r"\[[^\]\n]{0,80}\]", "", t)
    for _ in range(2):  # brackets that hold no Bengali digits/letters worth reading
        t = re.sub(r"\(([^()\n]*)\)", _bracket, t)
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r" +([,;।)])", r"\1", t).replace("( ", "(").strip()


def _bracket(m):
    s = m.group(1).strip(" ;,")
    if not s or re.search(r"[\u0250-\u02ff\u0370-\u03ff\u0590-\u08ff\u0900-\u097f\u3040-\u9fff]|আ-ধ্ব-ব|উচ্চারণ|শুনুন|সাহায্য", s):
        return ""
    return f"({s})"


def sentences(par):
    return [s.strip() for s in re.findall(r"[^।?!]+[।?!]", par)]


def good(s):
    letters = [c for c in s if c.isalpha()]
    bn = sum("\u0980" <= c <= "\u09ff" for c in letters)
    return (20 <= len(s) <= 380 and len(s.split()) >= 4 and letters and bn / len(letters) > .72
            and s.count("(") == s.count(")") and s.count('"') % 2 == 0
            and s.count("“") == s.count("”") and not re.search(r"https?:|www\.|\\|[{}\[\]=|<>•]|\.\.\.|…| - .* - ", s)
            and s.count("'") % 2 == 0 and s.count("‘") == s.count("’") and not (RATE.search(s) and not YEAR.search(s))
            and not STALE.search(s) and not SENSITIVE.search(s) and s.endswith("।")
            and not re.search(r"(নিম্নরূপ|নিচে|নিম্নে|নিম্নলিখিত|যথা|হলো ?[-:])", s))


def parse(text):
    """-> lead paragraphs, [(heading, paragraphs)]"""
    blocks = re.split(r"\n\s*\n\s*\n", text)
    lead = [clean(p) for p in blocks[0].split("\n") if p.strip()]
    sections = []
    for b in blocks[1:]:
        lines = [l for l in b.split("\n") if l.strip()]
        if len(lines) < 2 or "।" in lines[0] or not 2 <= len(lines[0].strip()) <= 45:
            continue
        sections.append((clean(lines[0]).strip(" :"), [clean(l) for l in lines[1:]]))
    return lead, sections


def take(par, limit=MAX_ANSWER, most=3):
    """Leading run of good sentences from a paragraph, stopping at the first bad one."""
    out = []
    for i, s in enumerate(sentences(par)):
        if not good(s) or (i == 0 and OPENER.search(s)) or len(out) == most:
            break
        if len(" ".join(out + [s])) > limit:
            break
        out.append(s)
    while out and re.search(r"(ভাগ|ভাগে|শ্রেণিতে|শ্রেণীতে|প্রকার|ধরনের|প্রকারের|যেমন|কয়েকটি|কতগুলি) ?(ভাগ করা যায়|ভাগ করা হয়|বিভক্ত|হতে পারে|রয়েছে|আছে)?।$", out[-1]):
        out.pop()  # announces a list that is not included
    return " ".join(out)


TYPES = [
    ("river", re.compile("নদী$|(^| )নদ$")),
    ("place", re.compile("(ইউনিয়ন|উপজেলা|জেলা|থানা|বিভাগ|পৌরসভা)$")),
    ("org", re.compile("(ব্যাংক|বিশ্ববিদ্যালয়|কলেজ|মাদ্রাসা|মাদরাসা|ইনস্টিটিউট|অধিদপ্তর|কমিশন|সংস্থা|জাদুঘর|কর্পোরেশন|কর্তৃপক্ষ|একাডেমি|ফাউন্ডেশন|কাউন্সিল|বোর্ড|বিদ্যালয়|লিমিটেড)$")),
]


def kind(name, first):
    if PERSON.search(first):
        return "person"
    for k, rx in TYPES:
        if rx.search(name):
            return k
    return "thing"


# attribute: (kinds, sentence pattern, question forms, "not in passage" wording, stems that must be absent, needs one year)
ATTRS = {
    "founded": ({"org", "thing"}, r"(প্রতিষ্ঠিত হয়|প্রতিষ্ঠা করা হয়|প্রতিষ্ঠা লাভ করে|স্থাপিত হয়|প্রতিষ্ঠিত[ ,]|যাত্রা শুরু)",
                ["{t} কত সালে প্রতিষ্ঠিত হয়?", "{t} কবে প্রতিষ্ঠিত হয়েছিল?", "{t}-এর প্রতিষ্ঠা কত সালে?"],
                "{t} কবে প্রতিষ্ঠিত হয়েছিল", "প্রতিষ্ঠ|স্থাপ|যাত্রা|চালু|গঠ|শুরু|[১২][০-৯]{3}", True),
    "length": ({"river"}, r"দৈর্ঘ্য [^।]*[০-৯][^।]*(কিলোমিটার|কিমি|মাইল)",
               ["{t}-এর দৈর্ঘ্য কত?", "{t} কত দীর্ঘ?"], "{t}-এর দৈর্ঘ্য কত", "দৈর্ঘ্য|দীর্ঘ|কিলোমিটার|কিমি|মাইল", False),
    "area": ({"place"}, r"আয়তন [^।]*[০-৯]", ["{t}-এর আয়তন কত?", "{t}-এর মোট আয়তন কত?"],
             "{t}-এর আয়তন কত", "আয়তন|একর|বর্গ|কিমি|মাইল|মা২", False),
    "people": ({"place"}, r"(জনসংখ্যা|লোকসংখ্যা) [^।]*[০-৯]", ["{t}-এর জনসংখ্যা কত?", "{t}-এর লোকসংখ্যা কত?"],
               "{t}-এর জনসংখ্যা কত", "জনসংখ্যা|লোকসংখ্যা|জন ", False),
    "hq": ({"org", "thing"}, r"(সদর ?দপ্তর|প্রধান কার্যালয়)[^।]*(অবস্থিত|ঢাকা|শহরে)", ["{t}-এর সদর দপ্তর কোথায়?", "{t}-এর প্রধান কার্যালয় কোথায় অবস্থিত?"],
           "{t}-এর সদর দপ্তর কোথায়", "সদর|কার্যালয়|অবস্থিত", False),
    "aka": ({"org", "thing", "river", "person", "place"}, r"^(?!.*(যা |যে |যার |যাকে |যেটি |কোথাও |প্রতীক |প্রথমে |পূর্বে |আগে |হলেও ))[^।]*নামেও? (সমধিক |অধিক |বেশি )?(পরিচিত|ডাকা হয়|অভিহিত)", ["{t} আর কী নামে পরিচিত?", "{t}-এর অন্য নাম কী?"],
            None, None, False),
    "aim": ({"org", "thing"}, r"(উদ্দেশ্য|লক্ষ্য) (হলো|হল|হচ্ছে|ছিল)", ["{t}-এর উদ্দেশ্য কী?", "{t} কী উদ্দেশ্যে কাজ করে?"],
            None, None, False),
}
# Questions whose answer is missing: (kinds, question, what is missing, stems that must be absent from the passage)
MISSING = [
    ({"place"}, "{t}-এর সাক্ষরতার হার কত?", "সাক্ষরতার হার", "সাক্ষর|শিক্ষার হার"),
    ({"place"}, "{t}-এ কয়টি গ্রাম আছে?", "গ্রামের সংখ্যা", "গ্রাম"),
    ({"river"}, "{t}-এর গভীরতা কত?", "নদীর গভীরতা", "গভীর"),
    ({"river"}, "{t}-এর ওপর কয়টি সেতু আছে?", "সেতুর সংখ্যা", "সেতু|ব্রিজ"),
    ({"org"}, "{t}-এর প্রতিষ্ঠাতা কে?", "প্রতিষ্ঠাতার নাম", "প্রতিষ্ঠাতা|উদ্যোগে|কর্তৃক|প্রতিষ্ঠা কর|হাতে"),
    ({"org"}, "{t}-এ কতজন কাজ করেন?", "কর্মীর সংখ্যা", "জন |কর্মী|কর্মচারী|কর্মকর্তা|শিক্ষক"),
    ({"person"}, "{t}-এর বাবার নাম কী?", "বাবার নাম", "বাবা|পিতা|পুত্র|ছেলে|সন্তান|মেয়ে|কন্যা"),
    ({"person"}, "{t} কোথায় পড়াশোনা করেছেন?", "পড়াশোনার কথা", "পড়|শিক্ষা|বিশ্ববিদ্যালয়|কলেজ|স্কুল|স্নাতক|ডিগ্রি|অধ্যয়ন"),
]
NO_ANSWER = [
    "অনুচ্ছেদে {m} উল্লেখ নেই, তাই এখান থেকে উত্তর দেওয়া যাচ্ছে না।", "এই অংশে {m} দেওয়া নেই।", "দেওয়া লেখায় {m} পাওয়া যায়নি। অনুমান করে বলা ঠিক হবে না।",
    "এখান থেকে তা বলা যায় না, কারণ লেখাটিতে {m} নেই।", "দুঃখিত, এই অনুচ্ছেদে {m} বলা হয়নি। অন্য নির্ভরযোগ্য উৎস দেখতে পারেন।", "লেখাটিতে {m} নেই। এর বাইরে থেকে কিছু ধরে নিচ্ছি না।"]
# Section headings that make a clear question, and what would count as an answer to it
MISSING_HEADINGS = {"নামকরণ": ("নামটি কীভাবে এসেছে, সে কথা", "নাম"), "ব্যুৎপত্তি": ("শব্দটির উৎপত্তি", "শব্দ|থেকে এসে|উৎপত্তি"), "প্রকারভেদ": ("প্রকারভেদ", "প্রকার|ধরন|ভাগ|রকম|শ্রেণি|শ্রেণী"),
                    "কারণ": ("কারণ", "কারণ|ফলে|জন্য|দরুন|কারনে|যখন"), "প্রতিরোধ": ("প্রতিরোধের উপায়", "প্রতিরোধ|এড়া|রোধ|সতর্ক|রক্ষা"), "লক্ষণ": ("লক্ষণ", "লক্ষণ|উপসর্গ|অনুভ|দেখা দেয়|ব্যথা|জ্বর"),
                    "অর্থনীতি": ("অর্থনীতির কথা", "অর্থ|কৃষি|ব্যবসা|শিল্প|আয়|পেশা"), "ক্যাম্পাস": ("ক্যাম্পাসের বিবরণ", "ক্যাম্পাস|একর|ভবন|অবস্থিত"), "প্রবাহ": ("নদীর গতিপথ", "প্রবাহ|উৎপ|পতিত|মিশে|জেলা"),
                    "ব্যবহার": ("ব্যবহারের কথা", "ব্যবহ|কাজে|জন্য")}
HEADING_Q = {
    "ইতিহাস": ["{t}-এর ইতিহাস সংক্ষেপে বলুন।", "{t}-এর শুরুর ইতিহাস কী?", "{t} কীভাবে শুরু হয়েছিল?"],
    "পটভূমি": ["{t}-এর পটভূমি কী?"], "প্রেক্ষাপট": ["{t}-এর প্রেক্ষাপট কী?"],
    "অবস্থান": ["{t} কোথায় অবস্থিত?", "{t}-এর অবস্থান কোথায়?"],
    "অবস্থান ও আয়তন": ["{t}-এর অবস্থান ও আয়তন সম্পর্কে বলুন।"], "অবস্থান ও সীমানা": ["{t}-এর অবস্থান ও সীমানা কী?"],
    "নামকরণ": ["{t} নামটি কীভাবে এসেছে?", "{t}-এর নামকরণ কীভাবে হয়?"], "ব্যুৎপত্তি": ["‘{t}’ শব্দটির উৎপত্তি কোথা থেকে?"],
    "উৎপত্তি": ["{t}-এর উৎপত্তি কীভাবে?"], "সংজ্ঞা": ["{t}-এর সংজ্ঞা কী?"], "প্রকারভেদ": ["{t} কত ধরনের হয়?"],
    "গুরুত্ব": ["{t} কেন গুরুত্বপূর্ণ?"], "উদ্দেশ্য": ["{t}-এর উদ্দেশ্য কী?"], "লক্ষ্য": ["{t}-এর লক্ষ্য কী?"],
    "কারণ": ["{t}-এর কারণ কী?"], "প্রতিরোধ": ["{t} কীভাবে প্রতিরোধ করা যায়?"], "প্রভাব": ["{t}-এর প্রভাব কী?"],
    "লক্ষণ": ["{t}-এর লক্ষণ কী কী?"], "ব্যবহার": ["{t} কী কাজে ব্যবহৃত হয়?"], "বৈশিষ্ট্য": ["{t}-এর বৈশিষ্ট্য কী?"],
    "কার্যক্রম": ["{t} কী ধরনের কাজ করে?", "{t}-এর কার্যক্রম কী?"], "কার্যাবলি": ["{t}-এর কাজ কী?"], "কার্যাবলী": ["{t}-এর কাজ কী?"],
    "প্রবাহ": ["{t} কোন পথে প্রবাহিত হয়?"], "অর্থনীতি": ["{t}-এর অর্থনীতি কেমন?"],
    "ক্যাম্পাস": ["{t}-এর ক্যাম্পাস সম্পর্কে বলুন।"],
}


def genitive(name):
    c = name[-1]
    if "\u0995" <= c <= "\u09b9" or c in "\u09dc\u09dd\u09df\u09bc":
        return name + "ের"
    return name + ("র" if c in "ািীুূেো" else "-এর")


def locative(name):
    c = name[-1]
    if "\u0995" <= c <= "\u09b9" or c in "\u09dc\u09dd\u09df\u09bc":
        return name + "ে"
    return name + ("য়" if c == "া" else "তে" if c in "িীুূেো" else "-এ")


def fill(q, name):
    return q.replace("{t}-এর", genitive(name)).replace("{t}", name)


def title_ok(t):
    return not re.search("তালিকা|দ্ব্যর্থতা|রূপরেখা", t)


def about(name, s, k):
    """The sentence with its subject named, or None when its subject is not clearly the article's."""
    if s.startswith(name):
        return s
    if re.match(r"(এটি|ইহা) ", s):
        return re.sub(r"^\S+ ", name + " ", s)
    nouns = {"river": "নদী|নদ", "org": "ব্যাংক|প্রতিষ্ঠান|কলেজ|বিশ্ববিদ্যালয়|সংস্থা|মাদ্রাসা|বিদ্যালয়|ইনস্টিটিউট",
             "place": "ইউনিয়ন|উপজেলা|জেলা|পৌরসভা"}.get(k)
    if nouns and re.match(f"({nouns})টি ", s):
        return re.sub(r"^\S+ ", name + " ", s)
    if nouns and re.match(f"({nouns})টির ", s):
        return re.sub(r"^\S+ ", genitive(name) + " ", s)
    if nouns and re.match(f"[০-৯]{{4}} (সালে|খ্রিস্টাব্দে) (এটি|(এই |এ )?({nouns})(টি)?) ", s):
        return re.sub(f"(এটি|(এই |এ )?({nouns})(টি)?) ", name + " ", s, count=1)
    return None


def article_rows(rec, topic):
    title = rec["split_group"]
    name = re.sub(r"\s*\([^)]*\)$", "", title).strip()
    # Keep a distinguishing note, such as which river of that name, unless it only says the country
    shown = name if re.search(r"\((বাংলাদেশ|যুক্তরাষ্ট্র)\)$", title) else title
    if not title_ok(title):
        return
    lead, sections = parse(rec["text"])
    if not lead:
        return
    first = take(lead[0], most=1)
    k = kind(name, lead[0][:400])
    if k != "person" and re.search(r"\([^)]*(জন্ম|মৃত্যু) ?[:ঃ—–-]", lead[0][:200]):
        k = "person"
    facts = []   # (question, answer, passage, question type)

    # 1. What / who / where is it
    intro = take(lead[0], most=1 + h(title) % 2)
    core = name.split()[0]
    if intro and core in intro.split("।")[0]:
        if k == "person":
            qs = ["{t} কে ছিলেন?", "{t} কে ছিলেন, সংক্ষেপে বলুন।"] if "ছিলেন" in first else ["{t} কে?", "{t}-এর পরিচয় দিন।"]
        elif k in ("place", "river") and re.search("অবস্থিত|অন্তর্গত|জেলার|অঞ্চলের|প্রবাহিত", first):
            qs = ["{t} কোথায়?", "{t} কোথায় অবস্থিত?"]
        elif "বলতে" in first:
            qs = ["{t} বলতে কী বোঝায়?"] + (["{t} কাকে বলে?"] if len(name.split()) == 1 else [])
        elif not re.search(r"^[^।]* (হল|হলো|হচ্ছে|বলা হয়|বোঝায়|বুঝায়|একটি|একপ্রকার|এক ধরনের|এক প্রকার)[ ,।]", first) or not first.startswith(core):
            qs = ["{t} সম্পর্কে সংক্ষেপে বলুন।", "{t} সম্পর্কে জানতে চাই।"]
        else:
            qs = ["{t} কী?", "{t} সম্পর্কে সংক্ষেপে বলুন।", "{t} কী, সংক্ষেপে বলুন।", "{t} সম্পর্কে জানতে চাই।"]
        facts.append((pick(qs, title, 1), intro, lead[0], "intro"))

    # 2. Single facts stated about the article's subject
    done = set()
    paras = [(p, True) for p in lead] + [(p, False) for hd, ps in sections if not SKIP_HEADINGS.search(hd) for p in ps]
    for par, is_lead in paras:
        for i, s in enumerate(sentences(par)):
            # Further down, "এটি" and even the title's own words can mean a part or another thing
            if not good(s) or not (is_lead or k == "place" and s.startswith(name)):
                continue
            ans = about(name, s, k)
            if not ans:
                continue
            if shown != name:
                ans = re.sub("^" + re.escape(name) + r"(ের|র)?(?= )", lambda m: genitive(shown) if m[1] else shown, ans)
            for a, (kinds, rx, qs, _, _, one_year) in ATTRS.items():
                m = re.search(rx, s)
                if a in done or k not in kinds or not m:
                    continue
                years = YEAR.findall(s)
                if one_year and (len(years) != 1 or abs(s.find(years[0]) - m.start()) > 45):
                    continue
                if a == "founded" and re.search("অধীন|আগে|পর |পূর্বে|শাখা|বিভাগ", s):
                    continue
                done.add(a)
                facts.append((pick(qs, title, a), ans, par, "fact_" + a))

    # 3. Sections, asked about by name
    n = 0
    for hd, ps in sections:
        if n >= 4 or SKIP_HEADINGS.search(hd) or re.search(r"[০-৯0-9]{3}|^[A-Za-z]", hd):
            continue
        if PLACES.search(hd) or re.search("চিকিৎসা|ঔষধ|ওষুধ|মাত্রা", hd) and topic in ("T19", "T20", "T21", "T22"):
            continue
        par = next((p for p in ps if "।" in p), "")
        ans = take(par)
        if len(ans) < 60 or (len(ps) > 2 and len(ans) < 130 and len(sentences(par)) == 1):  # fragment or bullet
            continue
        keys = [w[:4] for w in re.findall(r"[\u0980-\u09ff]{3,}", hd)] + [core[:4]]
        if not any(w in ans for w in keys):  # opening sentences wander off the heading
            continue
        if hd in name:
            continue
        # A definition or a law's make-up under some other heading does not answer a question about that heading
        if hd != "সংজ্ঞা" and re.match(re.escape(name) + r" (হলো|হল|হচ্ছে|বলতে) ", ans):
            continue
        if hd in HEADING_Q:
            q = pick(HEADING_Q[hd], title, hd)
            if hd == "ইতিহাস" and not YEAR.search(ans) and not BEGAN.search(ans):
                continue
            if hd == "ইতিহাস" and not BEGAN.search(ans):
                q = HEADING_Q[hd][0]
        elif re.fullmatch("বিবরণ|বর্ণনা|পরিচিতি|সারাংশ|বিস্তারিত|ভূমিকা|সংক্ষিপ্ত বিবরণ|পরিচয়", hd):
            q = "{t} সম্পর্কে আরও বিস্তারিত বলুন।"
        elif core in hd or k == "person" or len(hd.split()) > 4:
            continue
        else:
            q = pick(["{t}-এর ক্ষেত্রে ‘%s’ বিষয়ে কী জানা যায়?", "{t} প্রসঙ্গে ‘%s’ সম্পর্কে বলুন।"], title, hd) % hd
        facts.append((q, ans, par, "section"))
        n += 1

    seen = set()
    for q, ans, par, qt in facts:
        if ans in seen:
            continue
        seen.add(ans)
        q = fill(q, shown)
        yield q, ans, qt, ans
        # 4. Same kind of question, answered from a supplied passage that holds more than the answer
        passage = head(par, MAX_PASSAGE - 300)
        others = [p for p, _ in paras if p != par and len(head(p, 300)) > 60]
        if others:  # so the answer is not always at the start
            extra = head(pick(others, title, q, "o"), 300)
            passage = (extra + "\n" + passage) if h(title, q, "first") % 3 else (passage + "\n" + extra)
        src = re.sub("^" + re.escape(shown) + r"(ের|র|-এর)? ", "", ans)
        usable = len(passage) > len(ans) + 80 and src[:60] in passage and not SENSITIVE.search(passage) and not re.search(r"[\\{}|=]|https?:", passage)
        if usable and h(title, q, "p") % 100 < 60:
            yield grounded(passage, q, title), ans, "grounded", ans
        # 5. Right and wrong years
        if qt == "fact_founded":
            y = YEAR.findall(ans)[0]
            off = pick([-12, -7, -4, -3, 3, 5, 8, 11], title, "off")
            wrong = str(int(y.translate(TO_EN)) + off).translate(TO_BN)
            truth = h(title, "truth") % 3 == 0
            cq = f"{shown} কি {y if truth else wrong} সালে প্রতিষ্ঠিত হয়েছিল?"
            ca = ("হ্যাঁ। " if truth else f"না, {wrong} সালে নয়। ") + ans
            yield (grounded(passage, cq, title) if usable and h(title, "cp") % 2 else cq), ca, "true_premise" if truth else "false_premise", ans

        # Right and wrong lengths / areas
        elif qt in ("fact_length", "fact_area"):
            num = re.search(r"[০-৯]+(?=[^০-৯]{0,4}(কিলোমিটার|কিমি|মাইল|একর|বর্গ))", ans)
            if num and "," not in ans[:num.start() + 1][-2:] and ans[max(0, num.start() - 1)] not in ".,":
                v = int(num.group().translate(TO_EN))
                wrong = str(v + max(3, v // pick([3, 4, 5], title, "w"))).translate(TO_BN)
                cq = f"{genitive(shown)} {'দৈর্ঘ্য' if qt == 'fact_length' else 'আয়তন'} কি {wrong} {num.group(1)}?"
                if num.group(1) != "বর্গ":
                    yield (grounded(passage, cq, title) if usable else cq), f"না, {wrong} {num.group(1)} নয়। {ans}", "false_premise", ans

    # Right and wrong districts
    ds = re.findall(r"([\u0980-\u09ff]+) জেলা(?:র|য়)", first)
    if k in ("place", "org") and len(ds) == 1 and ds[0] in DISTRICTS and "জেলা" not in name and first.startswith(name):
        truth = h(title, "dt") % 3 == 0
        d = ds[0] if truth else pick([x for x in DISTRICTS if x != ds[0]], title, "d")
        cq = f"{shown} কি {d} জেলায় অবস্থিত?"
        ca = f"হ্যাঁ। {first}" if truth else f"না, {d} জেলায় নয়। {first}"
        body = head(lead[0], MAX_PASSAGE)
        yield (grounded(body, cq, title) if h(title, "dp") % 2 and len(body) > len(first) + 60 else cq), ca, "true_premise" if truth else "false_premise", first

    # 6. The passage does not hold the answer
    passage = take(lead[0], MAX_PASSAGE, 5)
    if len(passage) > 90:
        for a, (kinds, _, qs, missing, stems, _) in ATTRS.items():
            if missing and k in kinds and k != "thing" and not re.search(stems, passage):
                q = fill(pick(qs, title, a), shown)
                no = pick(["দেওয়া অনুচ্ছেদে বলা নেই {m}।", "{m}, তা এই অনুচ্ছেদ থেকে জানা যায় না।", "অনুচ্ছেদটিতে এ তথ্য নেই। {m}, তা জানতে অন্য নির্ভরযোগ্য উৎস দেখতে হবে।"], title, a)
                yield grounded(passage, q, title), no.format(m=fill(missing, shown)), "not_in_passage", ""
                break
        found = [(fill(q, shown).replace(shown + "-এ ", locative(shown) + " "), what) for kinds, q, what, stems in MISSING if k in kinds and not re.search(stems, passage)]
        for hd, _ in sections:
            if hd in MISSING_HEADINGS and not re.search(MISSING_HEADINGS[hd][1], passage.replace(name, "")):
                found.append((fill(pick(HEADING_Q[hd], title, hd), shown), MISSING_HEADINGS[hd][0]))
        for q, what in sorted(found, key=lambda x: h(title, x[0]))[:2]:
            yield grounded(passage, q, title), pick(NO_ANSWER, title, q).format(m=what), "not_in_passage", ""


def head(par, limit):
    out = ""
    for s in sentences(par):
        if len(out) + len(s) > limit:
            break
        out = (out + " " + s).strip()
    return out


def grounded(passage, q, key):
    return pick([f"নিচের অনুচ্ছেদ থেকে উত্তর দিন।\n\n{passage}\n\nপ্রশ্ন: {q}",
                 f"অনুচ্ছেদ: {passage}\n\nএই অনুচ্ছেদ অনুযায়ী উত্তর দিন: {q}",
                 f"{q}\n\nশুধু এই তথ্য ব্যবহার করুন:\n{passage}"], key, q)


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def grams(t, n=8):
    w = re.findall(r"[\u0980-\u09ff]+", t)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reserved", default=str(ROOT / "training_data" / "reserved_groups.json"),
                    help="JSON object or list naming the articles kept for testing")
    args = ap.parse_args()
    topics = json.load(open(ROOT / "training_data" / "article_topics.json", encoding="utf-8"))
    corpus = read(ROOT / "corpus" / "validated.jsonl")
    for f in sorted(glob.glob(str(ROOT / "corpus" / "additions" / "*.jsonl"))):
        for r in read(f):
            topics.setdefault(r["split_group"], r["topic_id"])
            corpus.append(r)
    split = {s: {r["split_group"] for r in read(ROOT / "instructions" / f"{s}.jsonl")} for s in ("train", "validation", "test")}
    heldout = {r["split_group"] for r in read(ROOT / "evaluation" / "heldout.jsonl")}
    reserved = heldout | split["test"]
    if args.reserved:
        def walk(x):
            if isinstance(x, str): yield x
            elif isinstance(x, dict): yield from (y for v in x.values() for y in walk(v))
            elif isinstance(x, list): yield from (y for v in x for y in walk(v))
        reserved |= set(walk(json.load(open(args.reserved, encoding="utf-8"))))

    # Articles that share a large part of their wording with a reserved one under another title
    owner = collections.defaultdict(set)
    for r in corpus:
        if r["split_group"] in reserved:
            for g in grams(r["text"]):
                owner[g].add(r["split_group"])
    near = {}
    for r in corpus:
        if r["split_group"] in reserved or not topics.get(r["split_group"]):
            continue
        gs = grams(r["text"])
        hit = collections.Counter(o for g in gs for o in owner.get(g, ()))
        if hit and hit.most_common(1)[0][1] / max(1, len(gs)) > .2:
            near[r["split_group"]] = hit.most_common(1)[0][0]

    rej = ROOT / "training_data" / "rejected.json"
    rejected = json.load(open(rej, encoding="utf-8")) if rej.exists() else {}
    rows, seen_q, seen_a, used = {"train": [], "validation": []}, set(), set(), set()
    for r in corpus:
        g = r["split_group"]
        if not topics.get(g) or g in reserved or g in near or g in used:
            continue
        used.add(g)
        sp = "validation" if g in split["validation"] or (g not in split["train"] and h(g, "split") % 8 == 0) else "train"
        for q, a, qt, ev in article_rows(r, topics[g]):
            rid = "WIKI-" + hashlib.sha256((q + a).encode()).hexdigest()[:12]
            if ev and any(ev == x or x in a for x in rejected):
                continue
            if q in seen_q or (qt in ("intro", "section") and a in seen_a):
                continue
            seen_q.add(q); seen_a.add(a)
            rows[sp].append({
                "id": rid,
                "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}],
                "topic_id": topics[g], "question_type": qt, "split_group": g, "evidence": ev,
                "source_url": r["source_url"], "source_revision": r["revision_or_version"],
                "license": LICENSE, "license_url": LICENSE_URL,
                "attribution": "Bengali Wikipedia contributors",
                "changes": "Sentences selected and lightly cleaned; questions added"})
    OUT.mkdir(parents=True, exist_ok=True)
    for s, rs in rows.items():
        with open(OUT / f"{s}.jsonl", "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rs)
    allr = rows["train"] + rows["validation"]
    rep = {"rows": {s: len(rs) for s, rs in rows.items()}, "articles": {s: len({x["split_group"] for x in rs}) for s, rs in rows.items()},
           "by_type": dict(collections.Counter(x["question_type"] for x in allr).most_common()),
           "by_topic": dict(sorted(collections.Counter(x["topic_id"] for x in allr).items())),
           "topics_without_rows": [f"T{i:02d}" for i in range(1, 51) if f"T{i:02d}" not in {x["topic_id"] for x in allr}],
           "reserved_groups": len(reserved), "near_copies_removed": near,
           "off_topic_articles_removed": sum(v is None for v in topics.values())}
    json.dump(rep, open(OUT / "report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
