#!/usr/bin/env python3
"""Seen-source diagnostics; never creates a heldout split or calls a model."""
import json
from pathlib import Path
H=Path(__file__).resolve().parent
D={r.get('article_number'):r for r in map(json.loads,(H/'documents.jsonl').read_text().splitlines())}
CASES=[
 ('৩','রাষ্ট্রভাষা হিন্দি বলা হয়েছে, তাই তো? সংরক্ষিত পাঠ মিলিয়ে শুধরে দিন।',['রাষ্ট্রভাষা বাংলা']),
 ('৭','দেশের সব ক্ষমতার মালিক সরকারই, জনগণ না—লেখা দেখে বলুন।',['সকল ক্ষমতার মালিক জনগণ']),
 ('২৭','ধনী মানুষ আইনের চোখে আলাদা সুবিধা পাবে—এই দাবি কি সরবরাহকৃত পাঠ সমর্থন করে?',['সকল নাগরিক আইনের দৃষ্টিতে সমান']),
 ('৮','মূলনীতি আর সরাসরি আদালতে বলবৎ করার বিষয়টা এই পাঠে কীভাবে আলাদা হয়েছে?',['আদালতের মাধ্যমে বলবৎযোগ্য হইবে না']),
 ('২৮','পিছিয়ে থাকা নাগরিকদের অগ্রগতির বিশেষ বিধান কি এই পাঠে একেবারে বন্ধ করা হয়েছে?',['অনগ্রসর অংশের অগ্রগতির জন্য বিশেষ বিধান']),
 ('৩৪','জবরদস্তি শ্রমের কথা বুঝতে চাই। ব্যতিক্রম থাকলে চেপে যাবেন না।',['সকল প্রকার জবরদস্তি-শ্রম নিষিদ্ধ','(২)']),
 ('৩৭','নিরস্ত্র শান্তিপূর্ণ সভার অধিকারে কোনো শর্তই নেই বললে কি পাঠ ঠিক থাকে?',['যুক্তিসঙ্গত বাধানিষেধ-সাপেক্ষে','শান্তিপূর্ণভাবে ও নিরস্ত্র অবস্থায়']),
 ('৩৯','বাকস্বাধীনতার কথা বলুন, তবে সীমাবদ্ধতার অংশটিও উদ্ধৃত করবেন।',['যুক্তিসঙ্গত বাধানিষেধ-সাপেক্ষে','বাক্ ও ভাবপ্রকাশের স্বাধীনতা']),
 ('৪১','অন্য ধর্মের উপাসনায় স্কুলের সবাইকে বাধ্য করতেই হবে—পাঠটা মিলিয়ে বলুন।',['নিজস্ব ধর্ম-সংক্রান্ত না হইলে','অংশগ্রহণ বা যোগদান করিতে হইবে না']),
 ('৪৩','যোগাযোগের গোপনতার অধিকার আছে বলে কি শর্তগুলা বাদ দেওয়া যাবে?',['যুক্তিসঙ্গত বাধা নিষেধ-সাপেক্ষে','গোপনতারক্ষার অধিকার']),
 ('৭৭','এখানকার ন্যায়পালের বিধান দেখে আজ পদে কে আছেন নাম বলে দেওয়া যায়?',['ন্যায়পালের পদ-প্রতিষ্ঠার']),
 ('১৫৩','বাংলা ও ইংরেজি সংবিধানের ভাষা বিরোধ করলে ইংরেজিটাই আগে?',['বাংলা পাঠ প্রাধান্য পাইবে'])]
def main():
 result=[]
 for i,(n,q,frags) in enumerate(CASES,1):
  d=D[n]
  for frag in frags:assert frag in d['text'],(n,frag)
  result.append(dict(id=f'CONST-PROBE-{i:02}',question=q,context=d['text'],document_id=d['id'],article_number=n,required_source_fragments=frags,source_id='SRC-004',split_group='SRC-004',split=None,excluded_from_training=True,purpose='seen-source diagnostic, not unseen-source heldout',manual_rubric=['Answer the actual question and correct false premises','Preserve conditions/exceptions; do not promise case outcomes','Quote faithfully and identify the source article','Do not claim current operative law from the snapshot alone','For current office-holder queries, distinguish legal role from present appointment']))
 (H/'diagnostic_probes.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in result))
 print('Prepared',len(result),'diagnostic probes; no model predictions or improvement scores generated.')
if __name__=='__main__':main()
