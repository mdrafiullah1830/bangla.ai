#!/usr/bin/env python3
"""Bounded offline M1 QLoRA pilot, with local metrics and before/after outputs."""
import os
os.environ['HF_HUB_OFFLINE']='1'
os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
os.environ['TOKENIZERS_PARALLELISM']='false'
import datetime,fcntl,hashlib,json,time,traceback,types
from pathlib import Path
import mlx.core as mx
import numpy as np
from mlx.utils import tree_flatten
from mlx_lm import load,generate
from mlx_lm.sample_utils import make_sampler
from mlx_lm.lora import train_model,CONFIG_DEFAULTS
from mlx_lm.tuner.datasets import ChatDataset
from mlx_lm.tuner.callbacks import TrainingCallback
H=Path(__file__).resolve().parent
SYSTEM='Answer in Bengali using the saved Constitution text. Preserve conditions and exceptions. Ask when unclear. Do not claim it is verified current law.'
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def write(name,r):
 p=H/name;tmp=p.with_suffix(p.suffix+'.tmp');tmp.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');tmp.replace(p)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
class Callback(TrainingCallback):
 def on_train_loss_report(self,info):
  with (H/'metrics.jsonl').open('a') as f:f.write(json.dumps(dict(info,timestamp_utc=utc()))+'\n')
  write('state.json',dict(status='training',pid=os.getpid(),latest=info,updated_at_utc=utc()))
  print('METRIC',json.dumps(info),flush=True)
  if not np.isfinite(info['train_loss']):raise RuntimeError('Non-finite training loss')
def probe(model,tokenizer,stage):
 model.eval();path=H/f'{stage}_outputs.jsonl'
 cases=[json.loads(l) for l in (H.parent/'diagnostic_probes.jsonl').read_text().splitlines()]
 with path.open('w') as f:
  for case in cases:
   messages=[dict(role='system',content=SYSTEM),dict(role='user',content=case['question']+'\n\nসংরক্ষিত পাঠ:\n'+case['context']+'\n\nসংক্ষিপ্ত উত্তর দিন এবং প্রয়োজনীয় মূল শব্দ উদ্ধৃত করুন।')]
   prompt=tokenizer.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
   start=time.monotonic();answer=generate(model,tokenizer,prompt=prompt,max_tokens=160,sampler=make_sampler(temp=0),verbose=False)
   record=dict(id=case['id'],stage=stage,question=case['question'],provided_document_id=case['document_id'],answer=answer,elapsed_seconds=time.monotonic()-start,max_new_tokens=160,purpose='seen-source diagnostic; not independent heldout',missing_source_fragments=[v for v in case['required_source_fragments'] if v not in answer])
   f.write(json.dumps(record,ensure_ascii=False)+'\n');f.flush();print(stage,case['id'],'saved',flush=True)
   write('state.json',dict(status=stage,pid=os.getpid(),last_probe_id=case['id'],updated_at_utc=utc()));mx.clear_cache()
 return cases

def main():
 lock=(H/'run.lock').open('w')
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (H/'adapter/adapters.safetensors').exists():raise RuntimeError('Existing adapter retained: inspect before another training run')
 start=time.monotonic()
 try:
  write('state.json',dict(status='loading_model',pid=os.getpid(),started_at_utc=utc()))
  if not mx.metal.is_available():raise RuntimeError('Metal GPU unavailable')
  mx.set_memory_limit(5_200_000_000);mx.set_cache_limit(128_000_000)
  model,tokenizer=load(str(H/'model'),trust_remote_code=False)
  print('Loaded pinned 4-bit 4B model. Active memory:',mx.get_active_memory(),flush=True)
  probe(model,tokenizer,'baseline')
  mx.clear_cache()
  samples=[json.loads(l) for l in (H/'data/train.jsonl').read_text().splitlines()]
  config=dict(CONFIG_DEFAULTS)
  config.update(model=str(H/'model'),train=True,data=str(H/'data'),fine_tune_type='lora',optimizer='adam',num_layers=4,batch_size=1,iters=len(samples),val_batches=0,learning_rate=2e-5,steps_per_report=1,steps_per_eval=100000,adapter_path=str(H/'adapter'),save_every=10,test=False,max_seq_length=768,grad_checkpoint=True,mask_prompt=True,seed=42,report_to=None,trust_remote_code=False,lora_parameters=dict(rank=8,scale=16,dropout=0.0,keys=['self_attn.q_proj','self_attn.v_proj']))
  write('run_config.json',config)
  # One full source-example pass; no random article train/test split.
  np.random.seed(42)
  write('state.json',dict(status='training_initializing',pid=os.getpid(),updated_at_utc=utc(),planned_iterations=len(samples)))
  train_model(types.SimpleNamespace(**config),model,ChatDataset(samples,tokenizer,mask_prompt=True),[],Callback())
  mx.clear_cache()
  adapter=H/'adapter/adapters.safetensors'
  assert adapter.exists() and adapter.stat().st_size>0
  arrays=mx.load(str(adapter)); b=[a for name,a in arrays.items() if 'lora_b' in name]
  assert b and any(mx.any(a!=0).item() for a in b),'No nonzero trained adapter weights'
  write('trained_checkpoint.json',dict(status='training_completed',iterations=len(samples),adapter_sha256=sha(adapter),adapter_bytes=adapter.stat().st_size,nonzero_lora_b_confirmed=True,peak_gpu_memory_bytes=mx.get_peak_memory(),elapsed_seconds=time.monotonic()-start,completed_at_utc=utc(),cost_usd=0,release_eligible=False))
  probe(model,tokenizer,'adapter')
  before=[json.loads(l) for l in (H/'baseline_outputs.jsonl').read_text().splitlines()]
  after=[json.loads(l) for l in (H/'adapter_outputs.jsonl').read_text().splitlines()]
  write('comparison.json',dict(probes=len(before),baseline_all_required_fragments=sum(not r['missing_source_fragments'] for r in before),adapter_all_required_fragments=sum(not r['missing_source_fragments'] for r in after),limitations=['Exact-fragment coverage is not semantic correctness','Same source was trained: not unseen-source evaluation','160-token response cap may truncate answers','Independent legal/text/rights review pending','Pilot is not a verified legal assistant or a full Constitution training curriculum'],improvement_claim='No broad improvement claim; inspect raw paired outputs'))
  write('state.json',dict(status='completed',pid=os.getpid(),completed_at_utc=utc(),elapsed_seconds=time.monotonic()-start,training_iterations=len(samples),paid_compute_used=False,published=False))
  print('PILOT COMPLETED; adapter saved and paired outputs retained.',flush=True)
 except BaseException as e:
  write('state.json',dict(status='failed',pid=os.getpid(),error_type=type(e).__name__,error=str(e),updated_at_utc=utc(),elapsed_seconds=time.monotonic()-start));traceback.print_exc();raise
if __name__=='__main__':main()
