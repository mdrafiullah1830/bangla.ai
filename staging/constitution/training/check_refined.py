#!/usr/bin/env python3
"""Fresh-process checks for a corrective candidate; leaves promotion explicit."""
import os
os.environ['HF_HUB_OFFLINE']='1';os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
import json,time
from pathlib import Path
import mlx.core as mx
from mlx_lm import load,generate
from mlx_lm.sample_utils import make_sampler
H=Path(__file__).resolve().parent;R=H/'refined'
IDS={'CONST-PROBE-01','CONST-PROBE-02','CONST-PROBE-03','CONST-PROBE-04','CONST-PROBE-07','CONST-PROBE-08'}
def main():
 assert (R/'trained_checkpoint.json').exists()
 mx.set_memory_limit(5_200_000_000);mx.set_cache_limit(128_000_000)
 m,t=load(str(H/'model'),adapter_path=str(R/'adapter'),trust_remote_code=False);m.eval()
 cases=[r for r in map(json.loads,(H.parent/'diagnostic_probes.jsonl').read_text().splitlines()) if r['id'] in IDS]
 results=[]
 for c in cases:
  messages=[dict(role='system',content='Answer in Bengali using only the supplied saved Constitution text. Use at most two sentences and quote only the terms needed to answer. Preserve conditions and exceptions. Do not claim independently verified current law.'),dict(role='user',content=c['question']+'\n\nসংরক্ষিত পাঠ:\n'+c['context'])]
  prompt=t.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
  start=time.monotonic();ans=generate(m,t,prompt=prompt,max_tokens=384,sampler=make_sampler(temp=0),verbose=False)
  r=dict(id=c['id'],question=c['question'],answer=ans,answer_tokens=len(t.encode(ans)),max_new_tokens=384,elapsed_seconds=time.monotonic()-start,empty=not bool(ans.strip()),replacement_character='\ufffd' in ans,missing_source_fragments=[f for f in c['required_source_fragments'] if f not in ans],evaluation_scope='Same-source canary used to catch regressions; not independent heldout',semantic_review='pending_manual_inspection')
  results.append(r);(R/'checks.jsonl').write_text(''.join(json.dumps(v,ensure_ascii=False)+'\n' for v in results));print('REFINED CHECK',c['id'],'saved',flush=True);mx.clear_cache()
if __name__=='__main__':main()
