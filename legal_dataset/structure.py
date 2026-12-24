"""Explicit source structure, conservative table geometry and exact-offset children."""
import re
from collections import Counter

from .policy import stable_id,digest
import json


def corpus_view_hash(document):
    return digest(json.dumps([(s['id'],s.get('corpus_text',s['text'])) for s in document['segments']],ensure_ascii=False,separators=(',',':')))


def list_tree(node):
    from .extract import Node,normalize
    result=[]
    for child in node.children:
        if not isinstance(child,Node):continue
        if child.tag in ('ol','ul'):
            entries=[]
            for index,li in enumerate([x for x in child.children if isinstance(x,Node) and x.tag=='li'],1):
                own=''.join(x.text() if isinstance(x,Node) and x.tag not in ('ol','ul') else x if isinstance(x,str) else '' for x in li.children)
                entries.append(dict(ordinal=index,label=li.attrs.get('value'),text=normalize(own),children=list_tree(li)))
            result.append(dict(kind=child.tag,start=child.attrs.get('start'),marker_style=child.attrs.get('type'),items=entries))
        else:result.extend(list_tree(child))
    return result


def table_geometry(rows):
    grid={};cells=[];flags=[];max_col=0
    if len(rows)>1000:return dict(cells=[],grid=[],flags=['table_row_limit'],verified=False)
    for r,row in enumerate(rows):
        col=0
        for cell in row:
            while (r,col) in grid:col+=1
            try:rs=int(cell['rowspan']);cs=int(cell['colspan'])
            except (ValueError,KeyError,TypeError):flags.append('invalid_span');continue
            if not 1<=rs<=100 or not 1<=cs<=100 or r+rs>len(rows) or col+cs>1000:
                flags.append('invalid_span');continue
            cid=f'r{r+1}c{col+1}'
            cells.append(dict(id=cid,row=r,column=col,rowspan=rs,colspan=cs,header=cell['header'],text=cell['text']))
            for rr in range(r,r+rs):
                for cc in range(col,col+cs):
                    if (rr,cc) in grid:flags.append('overlapping_spans')
                    grid[(rr,cc)]=cid
            max_col=max(max_col,col+cs);col+=cs
    matrix=[[grid.get((r,c)) for c in range(max_col)] for r in range(len(rows))]
    if any(v is None for row in matrix for v in row):flags.append('ragged_or_missing_cells')
    headers={}
    for cell in cells:
        if cell['header']:continue
        headers[cell['id']]=[h['id'] for h in cells if h['header'] and h['row']<cell['row'] and
                              h['column']<=cell['column']<h['column']+h['colspan']]
    return dict(cells=cells,grid=matrix,column_header_paths=headers,flags=sorted(set(flags)),
                verified=False,meaning='Source geometry only; semantic table review remains pending.')


def enrich_segments(segments):
    """Candidates keep exact offsets and full parent context; do not discard exceptions."""
    for seg in segments:
        text=seg['text'];children=[]
        pattern=re.compile(r'(?m)^(?P<label>\([০-৯0-9ক-হA-Za-z]+\)|[০-৯0-9]+[ক-হA-Za-z]?[।.])\s*')
        matches=list(pattern.finditer(text))
        for i,m in enumerate(matches):
            end=matches[i+1].start() if i+1<len(matches) else len(text)
            children.append(dict(id=stable_id('struct',seg.get('locator'),m.start(),end),label=m['label'],
                                 kind='subsection_or_clause_candidate',start=m.start(),end=end,text=text[m.start():end],
                                 parent_locator=seg['locator'],review_status='pending'))
        seg['children']=children
        if seg.get('label'):seg.setdefault('hierarchy',[]).append(dict(kind=seg['kind'],label=seg['label']))
    return segments


def language_runs(root):
    """Separate only explicit DOM language boundaries; never infer a translation relationship."""
    from .extract import Node,normalize
    result=[]
    def walk(n,inherited=None):
        lang=n.attrs.get('lang',inherited)
        if n.tag in ('script','style','nav','header','footer','form'):return
        nested=any(x is not n and x.attrs.get('lang') and x.attrs['lang']!=lang for x in n.walk())
        if lang and not nested:
            text=normalize(n.text())
            if text:result.append(dict(language=lang,text=text,locator=n.attrs.get('id'),translation_of=None,relationship_verified=False))
            return
        for c in n.children:
            if isinstance(c,Node):walk(c,lang)
            elif lang and normalize(c):result.append(dict(language=lang,text=normalize(c),locator=n.attrs.get('id'),translation_of=None,relationship_verified=False))
    walk(root)
    return result


def page_views(pages):
    """Keep page evidence intact; propose a separate boilerplate-free corpus view."""
    counts=Counter()
    for p in pages:
        lines=p['text'].splitlines()
        counts.update(set(x.strip() for x in lines[:2]+lines[-2:] if x.strip()))
    repeated={x for x,n in counts.items() if len(pages)>=3 and n>=max(3,len(pages)*.6)}
    for p in pages:
        p['corpus_text']='\n'.join(line for i,line in enumerate(p['text'].splitlines())
                                  if not (line.strip() in repeated and (i<2 or i>=len(p['text'].splitlines())-2)))
        p['removed_boilerplate_lines']=[x for i,x in enumerate(p['text'].splitlines()) if x.strip() in repeated and (i<2 or i>=len(p['text'].splitlines())-2)]
    return pages


def paragraph_spans(pages):
    """Propose paragraphs across pages, retaining each exact page fragment and its offsets."""
    result=[];current=[]
    for p in pages:
        for m in re.finditer(r'\S[\s\S]*?(?=\n\s*\n|\Z)',p['text']):
            fragment=dict(page=p['number'],start=m.start(),end=m.end(),text=m.group())
            current.append(fragment)
            if re.search(r'[।.!?]\s*$',m.group()):
                result.append(dict(fragments=current,page_start=current[0]['page'],page_end=current[-1]['page'],
                                   review_status='pending',text='\n'.join(f['text'] for f in current)))
                current=[]
    if current:result.append(dict(fragments=current,page_start=current[0]['page'],page_end=current[-1]['page'],review_status='pending',text='\n'.join(f['text'] for f in current)))
    return result
