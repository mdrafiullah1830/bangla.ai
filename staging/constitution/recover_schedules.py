#!/usr/bin/env python3
"""Recover legacy-font PDF text offline; retain glyph evidence and explicit edits."""
import hashlib,json,re,sys
from pathlib import Path
import pdfplumber
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'vendor'))
from bijoy_unicode import to_unicode

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def recover(page, margin=False):
    chars=[c for c in page.chars if abs(c['matrix'][1])<.01]
    if margin:
        marginal=[c for c in chars if c['x0']<195 and c['size']>=8.8 and c['size']<10 and c['matrix'][5]>180]
        if marginal:
            ids={id(c) for c in marginal}
            bodychars=[c for c in chars if id(c) not in ids]
            class CharPage:
                def __init__(self,cs): self.chars=cs
            body=recover(CharPage(bodychars))
            captions=recover(CharPage(marginal))
            blocks=[]
            for line in captions:
                if blocks and blocks[-1].get('baseline_end',blocks[-1]['baseline'])-line['baseline']<22:
                    blocks[-1]['text']+=' '+line['text'];blocks[-1]['raw']+=' '+line['raw']
                    blocks[-1]['baseline_end']=line['baseline']
                else:blocks.append(dict(line))
            # Emit each complete caption before its corresponding body paragraph.
            for line in body:
                for caption in blocks:
                    if not caption.get('emitted') and caption['baseline']>=line['baseline']-3:
                        caption['emitted']=True
                        line.setdefault('captions',[]).append(caption)
            output=[]
            for line in body:
                output.extend(line.pop('captions',[]));output.append(line)
            assert all(c.get('emitted') for c in blocks)
            return output
    # Baselines from full-size glyphs; superscript markers belong to the nearest
    # baseline below. Retain PDF content-stream order inside each line: sorting
    # individual glyphs by x scrambles pre-base vowel/ligature components.
    baselines=[]
    for c in chars:
        y=c['matrix'][5]
        if c['size']>=8.8 and not any(abs(y-b)<1.5 for b in baselines):baselines.append(y)
    groups={b:[] for b in baselines}
    for c in chars:
        y=c['matrix'][5]
        candidates=[b for b in baselines if abs(y-b)<1.5 or (c['size']<8.8 and 0<=y-b<8)]
        if not candidates:
            baselines.append(y);groups[y]=[];candidates=[y]
        b=min(candidates,key=lambda b:abs(y-b))
        groups[b].append(c)
    result=[]
    for b in sorted(groups,reverse=True):
        runs=[]
        for c in groups[b]:
            legacy='SutonnyMJ' in c['fontname']
            if not runs or runs[-1]['legacy']!=legacy:runs.append(dict(legacy=legacy,raw=''))
            runs[-1]['raw']+=c['text']
        raw=''.join(r['raw'] for r in runs)
        text=''.join(to_unicode(r['raw']) if r['legacy'] else r['raw'] for r in runs)
        if text.strip():result.append(dict(baseline=b,raw=raw,text=re.sub(r' +',' ',text).strip(),runs=runs))
    return result

def main():
    dest=HERE/'font_recovery';dest.mkdir(exist_ok=True)
    corrections=json.loads((HERE/'schedule_corrections.json').read_text()) if (HERE/'schedule_corrections.json').exists() else []
    reviews=json.loads((HERE/'schedule_page_review.json').read_text()) if (HERE/'schedule_page_review.json').exists() else []
    allpages=[];manifest=[]
    with pdfplumber.open(HERE/'source/schedules-official.pdf') as pdf:
        assert len(pdf.pages)==18
        for i,page in enumerate(pdf.pages,1):
            lines=recover(page, margin=7<=i<=12)
            raw='\n'.join(x['text'] for x in lines)+'\n'
            (dest/f'page-{i:02}.raw.json').write_text(json.dumps(lines,ensure_ascii=False,indent=2)+'\n')
            (dest/f'page-{i:02}.converted.txt').write_text(raw)
            corrected=raw
            for edit in corrections:
                if edit['page']!=i:continue
                assert corrected.count(edit['before'])==edit['count'],edit
                corrected=corrected.replace(edit['before'],edit['after'])
            (dest/f'page-{i:02}.corrected.txt').write_text(corrected)
            allpages.append(f'\n\n[সরকারি তফসিল PDF: পৃষ্ঠা {i}; মুদ্রিত পৃষ্ঠা {i+61}]\n\n'+corrected)
            manifest.append(dict(page=i,printed_page=i+61,converted_sha256=sha(dest/f'page-{i:02}.converted.txt'),corrected_sha256=sha(dest/f'page-{i:02}.corrected.txt'),automated_visual_review=next((r for r in reviews if r['page']==i),None),excluded_from_training=True))
    (HERE/'schedules-corrected.txt').write_text('তফসিল: সরকারি PDF-এর পুরোনো ফন্ট থেকে উদ্ধারকৃত পাঠ। স্বয়ংক্রিয় পর্যালোচনা; স্বাধীন যাচাই ও ব্যবহারাধিকার পর্যালোচনা বাকি। training থেকে বাদ।\n'+''.join(allpages))
    (dest/'manifest.json').write_text(json.dumps(dict(source_sha256=sha(HERE/'source/schedules-official.pdf'),method='PDF content-stream glyph order; font-aware Bijoy conversion; explicit page corrections',pages=manifest,training_eligible=0),ensure_ascii=False,indent=2)+'\n')
    print('Recovered 18 pages; applied',len(corrections),'explicit correction rules; training eligibility remains zero.')
if __name__=='__main__':main()
