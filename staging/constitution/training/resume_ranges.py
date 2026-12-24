#!/usr/bin/env python3
"""Resume one pinned public weight file, verifying range lengths and publisher hash."""
import concurrent.futures,hashlib,json,re,subprocess
from pathlib import Path
from download_model import H,REPO,REV,main as finish
TOTAL=2263022417
EXPECTED='2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f'
def main():
 p=H/'model/model.safetensors.part';start=p.stat().st_size
 plan=H/'model/range_plan.json'
 if plan.exists():
  info=json.loads(plan.read_text());assert info['prefix_bytes']==start
 else:
  step=(TOTAL-start+3)//4
  info=dict(prefix_bytes=start,ranges=[(a,min(TOTAL-1,a+step-1)) for a in range(start,TOTAL,step)])
  plan.write_text(json.dumps(info))
 def get(pair):
  a,b=pair;dest=H/f'model/range-{a}-{b}.part';headers=dest.with_suffix('.headers')
  if dest.exists() and dest.stat().st_size==b-a+1:return dest
  print('Fetching range',a,b,flush=True)
  subprocess.run(['curl','-L','--fail','--retry','2','--silent','--show-error','--range',f'{a}-{b}','--dump-header',str(headers),f'https://huggingface.co/{REPO}/resolve/{REV}/model.safetensors?range_start={a}','-o',str(dest)],check=True)
  assert re.search(rf'content-range: bytes {a}-{b}/{TOTAL}',headers.read_text(),re.I),headers
  assert dest.stat().st_size==b-a+1
  print('Range complete',a,b,flush=True);return dest
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:parts=list(pool.map(get,info['ranges']))
 with p.open('ab') as target:
  for part in parts:
   with part.open('rb') as source:
    while block:=source.read(4*1024*1024):target.write(block)
 assert p.stat().st_size==TOTAL
 with p.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
 assert actual==EXPECTED,(actual,EXPECTED)
 p.rename(H/'model/model.safetensors')
 for part in parts:part.unlink();part.with_suffix('.headers').unlink(missing_ok=True)
 plan.unlink()
 print('Publisher SHA-256 matched.',flush=True);finish()
if __name__=='__main__':main()
