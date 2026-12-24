#!/usr/bin/env python3
"""Download pinned public MLX weights; no accounts, tokens, telemetry or uploads."""
import hashlib,json,subprocess
from pathlib import Path
H=Path(__file__).resolve().parent
REPO='mlx-community/Qwen3-4B-Instruct-2507-4bit'
REV='50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b'
FILES=['README.md','added_tokens.json','chat_template.jinja','config.json','generation_config.json','merges.txt','model.safetensors.index.json','special_tokens_map.json','tokenizer.json','tokenizer_config.json','vocab.json','model.safetensors']
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
 d=H/'model';d.mkdir(exist_ok=True)
 for name in FILES:
  p=d/name
  if p.exists():continue
  part=p.with_name(p.name+'.part')
  print('Downloading',name,flush=True)
  subprocess.run(['curl','-L','--fail','--retry','2','--continue-at','-','--silent','--show-error',f'https://huggingface.co/{REPO}/resolve/{REV}/{name}','-o',str(part)],check=True)
  part.rename(p)
 subprocess.run(['curl','-L','--fail','--silent','--show-error','https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/resolve/main/LICENSE','-o',str(d/'LICENSE.base-model')],check=True)
 manifest=dict(repo=REPO,revision=REV,base_model='Qwen/Qwen3-4B-Instruct-2507',license='Apache-2.0',cost_usd=0,account_used=False,files={p.name:dict(bytes=p.stat().st_size,sha256=digest(p)) for p in d.iterdir() if p.is_file()})
 (H/'model_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');print('Pinned model download complete.',flush=True)
if __name__=='__main__':main()
