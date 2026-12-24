#!/usr/bin/env python3
"""One bounded corrective pilot, preserving the original failed candidate."""
import os
os.environ['HF_HUB_OFFLINE']='1';os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1';os.environ['TOKENIZERS_PARALLELISM']='false'
import datetime,fcntl,hashlib,json,time,traceback,types
from pathlib import Path
import numpy as np
import mlx.core as mx
from mlx_lm import load
from mlx_lm.lora import train_model,CONFIG_DEFAULTS
from mlx_lm.tuner.datasets import ChatDataset
from mlx_lm.tuner.callbacks import TrainingCallback
H=Path(__file__).resolve().parent;R=H/'refined'
def write(name,obj):(R/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
class Callback(TrainingCallback):
 def on_train_loss_report(self,info):
  with (R/'metrics.jsonl').open('a') as f:f.write(json.dumps(dict(info,timestamp_utc=utc()))+'\n')
  write('state.json',dict(status='training',pid=os.getpid(),latest=info,updated_at_utc=utc()));print('METRIC',json.dumps(info),flush=True)
  if not np.isfinite(info['train_loss']):raise RuntimeError('Nonfinite loss')
def main():
 lock=(H/'run.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if (R/'adapter/adapters.safetensors').exists():raise RuntimeError('Refined checkpoint exists; inspect before retrying')
 start=time.monotonic();write('state.json',dict(status='loading_model',pid=os.getpid(),started_at_utc=utc()))
 try:
  mx.set_memory_limit(5_200_000_000);mx.set_cache_limit(128_000_000)
  model,t=load(str(H/'model'),trust_remote_code=False)
  samples=[json.loads(l) for l in (R/'data/train.jsonl').read_text().splitlines()]
  iterations=4*((len(samples)+3)//4)
  config=dict(CONFIG_DEFAULTS)
  config.update(model=str(H/'model'),train=True,data=str(R/'data'),fine_tune_type='lora',optimizer='adam',num_layers=4,batch_size=1,grad_accumulation_steps=4,iters=iterations,val_batches=0,learning_rate=5e-6,steps_per_report=4,steps_per_eval=100000,adapter_path=str(R/'adapter'),save_every=20,test=False,max_seq_length=768,grad_checkpoint=True,mask_prompt=True,seed=43,report_to=None,trust_remote_code=False,lora_parameters=dict(rank=8,scale=8,dropout=0.0,keys=['self_attn.q_proj','self_attn.v_proj']))
  write('run_config.json',config)
  write('state.json',dict(status='training_initializing',pid=os.getpid(),examples=len(samples),planned_microsteps=iterations,planned_optimizer_updates=iterations//4,repeat_to_finish_accumulation=iterations-len(samples)))
  np.random.seed(43)
  train_model(types.SimpleNamespace(**config),model,ChatDataset(samples,t,mask_prompt=True),[],Callback())
  p=R/'adapter/adapters.safetensors';arrays=mx.load(str(p));assert any(mx.any(a!=0).item() for k,a in arrays.items() if 'lora_b' in k)
  with p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
  result=dict(status='training_completed_pending_fresh_reload_checks',examples=len(samples),microsteps=iterations,optimizer_updates=iterations//4,additional_microsteps_to_complete_accumulation=iterations-len(samples),adapter_sha256=digest,adapter_bytes=p.stat().st_size,nonzero_lora_b_confirmed=True,peak_gpu_memory_bytes=mx.get_peak_memory(),elapsed_seconds=time.monotonic()-start,completed_at_utc=utc(),cost_usd=0,release_eligible=False)
  write('trained_checkpoint.json',result);write('state.json',result);print('REFINED TRAINING COMPLETED',json.dumps(result),flush=True)
 except BaseException as e:
  write('state.json',dict(status='failed',error=str(e),error_type=type(e).__name__,updated_at_utc=utc()));traceback.print_exc();raise
if __name__=='__main__':main()
