#!/usr/bin/env python3
"""Additional paired checks where the initial 160-token cap cut legal quotations."""
import os
os.environ['HF_HUB_OFFLINE']='1';os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
import json,time
from pathlib import Path
import mlx.core as mx
from mlx_lm import load,generate
from mlx_lm.sample_utils import make_sampler
from mlx_lm.tuner.utils import load_adapters
H=Path(__file__).resolve().parent
IDS={'CONST-PROBE-03','CONST-PROBE-04','CONST-PROBE-07','CONST-PROBE-08'}
def main():
 assert json.loads((H/'state.json').read_text())['status']=='completed'
 mx.set_memory_limit(5_200_000_000);mx.set_cache_limit(128_000_000)
 m,t=load(str(H/'model'),trust_remote_code=False)
 cases=[r for r in map(json.loads,(H.parent/'diagnostic_probes.jsonl').read_text().splitlines()) if r['id'] in IDS]
 results=[]
 for stage in ['baseline','adapter']:
  if stage=='adapter':load_adapters(m,str(H/'adapter'))
  m.eval()
  for c in cases:
   messages=[dict(role='system',content='Answer in Bengali using only the supplied saved Constitution text. Use at most two sentences and quote only the terms needed to answer. Preserve conditions and exceptions. Do not claim independently verified current law.'),dict(role='user',content=c['question']+'\n\nসংরক্ষিত পাঠ:\n'+c['context'])]
   prompt=t.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
   start=time.monotonic();ans=generate(m,t,prompt=prompt,max_tokens=384,sampler=make_sampler(temp=0),verbose=False)
   r=dict(stage=stage,id=c['id'],question=c['question'],answer=ans,max_new_tokens=384,answer_tokens=len(t.encode(ans)),elapsed_seconds=time.monotonic()-start,missing_source_fragments=[f for f in c['required_source_fragments'] if f not in ans],purpose='Longer-cap check prompted by initial truncation; same-source diagnostic, not independent heldout')
   results.append(r)
   (H/'longer_answer_checks.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in results))
   print(stage,c['id'],'longer check saved',flush=True);mx.clear_cache()
if __name__=='__main__':main()
