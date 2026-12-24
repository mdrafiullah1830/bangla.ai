#!/usr/bin/env python3
import json,hashlib
from pathlib import Path
from transformers import AutoTokenizer
H=Path(__file__).resolve().parent
SYSTEM='Answer in Bengali using the saved Constitution text. Preserve conditions and exceptions. Ask when unclear. Do not claim it is verified current law.'
def main():
 d=H/'refined';(d/'data').mkdir(parents=True,exist_ok=True)
 docs={r.get('article_number'):r for r in map(json.loads,(H.parent/'documents.jsonl').read_text().splitlines())}
 answers=json.loads((H/'refined_answers.json').read_text());seeds=json.loads((H.parent/'qa_seeds.json').read_text())
 t=AutoTokenizer.from_pretrained(str(H/'model'),local_files_only=True,trust_remote_code=False)
 records=[];meta=[]
 def add(q,ans,num=None,kind='grounded_concise'):
  messages=[dict(role='system',content=SYSTEM),dict(role='user',content=q),dict(role='assistant',content=ans)]
  tokens=t.apply_chat_template(messages,tokenize=True,return_dict=False)
  assert len(tokens)<=768,(q,len(tokens))
  records.append(dict(messages=messages))
  meta.append(dict(id=f'REFINED-{len(records):03}',article_number=num,kind=kind,question=q,answer=ans,tokens=len(tokens),evidence_text=docs[num]['text'] if num else None,source_id='SRC-004',split_group='SRC-004',release_eligible=False,license='needs_review',independent_review='pending'))
 for seed in seeds:
  n=seed['article']
  if n not in answers:continue
  for q in seed['queries']:add(q,answers[n],n)
 # Additional natural negative-premise examples, distinct from diagnostic prompts.
 for n,q in [('৭','সংবিধানে কি বলা আছে দেশের ক্ষমতার মালিক শুধু মন্ত্রীরা?'),('২৭','টাকা বেশি থাকলে আইনের দৃষ্টিতে বেশি অধিকার, এমন কথা কি আছে?'),('৩৭','মিটিংয়ে অস্ত্র নিয়েও যাওয়া যায় আর কোনো শর্ত নেই, তাই না?'),('৩৯','সংবিধান মানে মত প্রকাশে কোনো আইনগত সীমা নেই, ঠিক বললাম?')]:
  add(q,'না। '+answers[n],n,'false_premise_correction')
 for seed in json.loads((H.parent/'behavior_seeds.json').read_text()):
  if seed['kind']!='currentness':add(seed['question'],seed['answer'],kind=seed['kind'])
 # A few full-context examples retain paragraph interpretation with no truncation.
 for n,q in [('৩','এই লেখায় রাষ্ট্রভাষা কোনটি বলেছে?'),('২৭','এই অনুচ্ছেদে কি ধনী গরিবের জন্য আলাদা আইনের কথা বলা হয়েছে?'),('৩৭','এই অনুচ্ছেদে সমাবেশের শর্তগুলো কী?')]:
  add(q+'\n\nসরবরাহকৃত পাঠ:\n'+docs[n]['text'],answers[n],n,'paragraph_qa')
 (d/'data/train.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records))
 (d/'data_manifest.json').write_text(json.dumps(dict(records=len(records),article_groups=len(answers),max_tokens=max(r['tokens'] for r in meta),total_tokens=sum(r['tokens'] for r in meta),method='Automated editorial concise paraphrases grounded in saved article text; conditions and exceptions preserved, independent verification pending',source_split='One SRC-004 group, no new heldout split',license='needs_review',release_eligible=False,examples=meta),ensure_ascii=False,indent=2)+'\n')
 print('Refined',len(records),'examples;',max(r['tokens'] for r in meta),'max tokens;',sum(r['tokens'] for r in meta),'total tokens')
if __name__=='__main__':main()
