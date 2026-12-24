#!/usr/bin/env python3
"""Create explicit-user-authorized private pilot inputs without modifying quarantine."""
import hashlib,json
from pathlib import Path
from transformers import AutoTokenizer
H=Path(__file__).resolve().parent
MAX_LENGTH=768

def main():
 t=AutoTokenizer.from_pretrained(str(H/'model'),local_files_only=True,trust_remote_code=False)
 candidates=[json.loads(l) for l in (H.parent/'sft_expanded_candidates.jsonl').read_text().splitlines()]
 data=H/'data';data.mkdir(exist_ok=True)
 selected=[];omitted=[];metadata=[]
 for r in candidates:
  if r.get('legal_review_flags') or r['kind'] in ['currentness','multi_article_explanation']:
   omitted.append(dict(id=r['id'],reason='Currentness-sensitive or multi-article drafting requires separate review'));continue
  messages=[dict(m) for m in r['messages']]
  messages[0]['content']='Answer in Bengali using the saved Constitution text. Preserve conditions and exceptions. Ask when unclear. Do not claim it is verified current law.'
  tokens=t.apply_chat_template(messages,tokenize=True,return_dict=False)
  offset=len(t.apply_chat_template(messages[:-1],tokenize=True,add_generation_prompt=True,return_dict=False))
  if len(tokens)>MAX_LENGTH:
   omitted.append(dict(id=r['id'],reason='Exceeds pilot context; no legal text silently truncated',tokens=len(tokens)));continue
  assert offset<len(tokens)
  selected.append(dict(messages=messages))
  metadata.append(dict(candidate_id=r['id'],document_id=r.get('document_id'),kind=r['kind'],tokens=len(tokens),answer_tokens=len(tokens)-offset,source_id='SRC-004',split_group='SRC-004',experimental_use='private_local_pilot_authorized_by_latest_user_instruction',release_eligible=False,license='needs_review',independent_factual_verification='pending'))
 assert len(selected)>=8
 (data/'train.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in selected))
 (H/'data_manifest.json').write_text(json.dumps(dict(source_candidates_sha256=hashlib.sha256((H.parent/'sft_expanded_candidates.jsonl').read_bytes()).hexdigest(),training_jsonl_sha256=hashlib.sha256((data/'train.jsonl').read_bytes()).hexdigest(),tokenizer_local_path=str(H/'model'),selected_records=len(selected),max_sequence_tokens=max(r['tokens'] for r in metadata),total_example_tokens=sum(r['tokens'] for r in metadata),total_answer_tokens=sum(r['answer_tokens'] for r in metadata),max_seq_length=MAX_LENGTH,selected=metadata,omitted=omitted,source_split_policy='All SRC-004 material remains one group; no source-disjoint heldout claims or random article split. Existing dataset splits unchanged.',rights_and_release='Private experimental training was explicitly requested; this does not clear data rights or certify current legal text. Original quarantine candidates are unchanged.',validation_policy='No independent validation source available; no misleading train/test split created. Compare before/after on seen-source diagnostics.',training_jsonl_contains_only_messages=True),ensure_ascii=False,indent=2)+'\n')
 print('Selected',len(selected),'complete examples; omitted',len(omitted),'without truncation; longest',max(r['tokens'] for r in metadata),'tokens')
if __name__=='__main__':main()
