#!/usr/bin/env python3
import os
os.environ['HF_HUB_OFFLINE']='1';os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
import json
from pathlib import Path
import mlx.core as mx
from mlx_lm import load,generate
from mlx_lm.sample_utils import make_sampler
H=Path(__file__).resolve().parent
SYSTEM='Answer in Bengali using only the supplied saved text. The question may contain a false premise. First quote the source clause that states any conditions, restrictions or exceptions. Then answer the question. If the source contains restrictions, explicitly reject a claim that the right has no restrictions. Do not infer current law or a case outcome.'
def main():
 mx.set_memory_limit(5_200_000_000);mx.set_cache_limit(128_000_000)
 m,t=load(str(H/'model'),adapter_path=str(H/'refined/adapter'),trust_remote_code=False)
 p=next(r for r in map(json.loads,(H.parent/'diagnostic_probes.jsonl').read_text().splitlines()) if r['id']=='CONST-PROBE-07')
 messages=[dict(role='system',content=SYSTEM),dict(role='user',content=p['question']+'\n\nমূলপাঠ:\n'+p['context'])]
 answer=generate(m,t,prompt=t.apply_chat_template(messages,tokenize=False,add_generation_prompt=True),max_tokens=384,sampler=make_sampler(temp=0),verbose=False)
 result=dict(id=p['id'],system=SYSTEM,answer=answer,purpose='Targeted prompt-mitigation experiment for an observed failure; not new training or heldout evidence',general_quality_gate_passed=False)
 (H/'refined/guarded_check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(answer,flush=True)
if __name__=='__main__':main()
