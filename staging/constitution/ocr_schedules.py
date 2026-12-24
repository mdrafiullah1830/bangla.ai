#!/usr/bin/env python3
"""OCR only: candidates require page-by-page review; never used by ingestion."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json,os,subprocess
root=Path(__file__).resolve().parent
images=sorted(Path('/tmp').glob('bangla-schedule-ocr-*.png'))
assert len(images)==18,len(images)
def run(image):
    dest=root/'ocr'/image.stem
    subprocess.run(['tesseract',str(image.resolve()),str(dest),'-l','ben+eng','--psm','3','txt','tsv'],check=True,capture_output=True,env={**os.environ,'OMP_THREAD_LIMIT':'1'})
    return {'page':int(image.stem.rsplit('-',1)[1]),'text_path':str(dest.with_suffix('.txt').relative_to(root)), 'status':'ocr_unverified','excluded_from_training':True}
with ThreadPoolExecutor(max_workers=3) as pool: pages=list(pool.map(run,images))
(root/'schedules-ocr-unverified.txt').write_text('OCR খসড়া — মূল পৃষ্ঠার সঙ্গে যাচাই হয়নি; প্রশিক্ষণে ব্যবহারযোগ্য নয়।\n\n'+'\n\n'.join(f"--- PDF page {p['page']} ---\n"+(root/p['text_path']).read_text() for p in pages))
(root/'ocr/manifest.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2)+'\n')
print('OCR pages:',len(pages))
