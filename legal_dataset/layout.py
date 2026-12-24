"""Conservative two-column reading-order candidates with original layout retained."""
import re


def order_columns(layout):
    lines=layout.splitlines();width=max((len(x) for x in lines),default=0)
    votes={}
    for i,line in enumerate(lines):
        for m in re.finditer(r' {4,}',line):
            if not line[:m.start()].strip() or not line[m.end():].strip():continue
            if m.start()<width*.15 or m.end()>width*.9:continue
            for cut in range(m.start()+1,m.end()):votes.setdefault(cut,set()).add(i)
    if not votes:return dict(text=layout,layout_text=layout,reading_order='layout_preserving_requires_review',gutter=None)
    cut,support=max(votes.items(),key=lambda pair:(len(pair[1]),-abs(pair[0]-width/2)))
    if len(support)<3:return dict(text=layout,layout_text=layout,reading_order='layout_preserving_requires_review',gutter=None)
    first,last=min(support),max(support);left=[];right=[]
    for line in lines[first:last+1]:
        if len(line)>cut and line[cut:cut+1].strip():
            return dict(text=layout,layout_text=layout,reading_order='ambiguous_columns_requires_review',gutter=cut)
        a=line[:cut].strip();b=line[cut:].strip()
        if a:left.append(a)
        if b:right.append(b)
    text='\n'.join(lines[:first]+left+right+lines[last+1:])
    return dict(text=text,layout_text=layout,reading_order='two_column_candidate_requires_review',gutter=cut)
