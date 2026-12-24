"""Visible index adapters, verified filter partitions, durable inventory/template history."""
import json
import re
from datetime import date
from urllib.parse import urljoin,urlsplit,urlunsplit,parse_qsl,urlencode

from .policy import digest,now,stable_id

PROFILES={
 'bdlaws':dict(document=r'act-(?:print-|details-)?\d+\.html',year_names=['year'],category_names=['type']),
 'bdcode':dict(document=r'(?:code|volume|act)[^?#]*\.(?:html|pdf)',year_names=['year'],category_names=['volume']),
 'supreme':dict(document=r'(?:resources/documents/|judgment).*\.pdf',year_names=['year'],category_names=['division','court']),
 'scob':dict(document=r'(?:scob|bulletin|resources).*\.pdf',year_names=['year'],category_names=['division']),
 'subordinate':dict(document=r'(?:decision|judgment|order).*\.pdf',year_names=['year'],category_names=['district','court']),
 'gazette':dict(document=r'\.pdf(?:\?|$)',year_names=['year'],category_names=['category','series']),
 'ministry':dict(document=r'\.pdf(?:\?|$)|act-(?:print-)?\d+',year_names=['year'],category_names=['category']),
 'directory':dict(document=r'\.pdf(?:\?|$)',year_names=['year'],category_names=['district']),
 'tribunal':dict(document=r'\.pdf(?:\?|$)',year_names=['year'],category_names=['tribunal']),
 'statistics':dict(document=r'\.pdf(?:\?|$)',year_names=['year'],category_names=['report']),
 'status':dict(document=r'\.pdf(?:\?|$)',year_names=['year'],category_names=['court'])}


def parse_page(data,source,url):
    from .extract import DOM,Node,normalize
    dom=DOM(data.decode('utf-8-sig',errors='replace'));nodes=list(dom.root.walk())
    profile=PROFILES[source.adapter];links=[];next_pages=[];seen=set();forms=[];total=None
    shape=[]
    for n in nodes:
        shape.append((n.tag,tuple(sorted(n.attrs.get('class','').split())),n.attrs.get('id')))
        if n.tag=='a' and n.attrs.get('href'):
            try:target=source.allows(urljoin(url,n.attrs['href']))
            except ValueError:continue
            if target in seen or target==url:continue
            seen.add(target);label=normalize(n.text())
            nav=n.attrs.get('rel')=='next' or bool(re.fullmatch(r'(?i)(next|পরবর্তী|[০-৯0-9]+|[›»])',label))
            if nav:next_pages.append(target)
            if re.search(profile['document'],target,re.I):
                year=n.attrs.get('data-publication-year');category=n.attrs.get('data-category')
                # HTML claims are untrusted. Only explicit published year attributes are candidates.
                links.append(dict(url=target,label=label,year=int(year) if year and re.fullmatch(r'(18|19|20)\d{2}',year) else None,
                                  category=category,metadata_verified=False))
        if n.attrs.get('data-total-count','').isdigit():total=int(n.attrs['data-total-count'])
        if n.tag=='form' and n.attrs.get('method','get').lower()=='get':
            try:action=source.allows(urljoin(url,n.attrs.get('action',url)))
            except ValueError:continue
            fields={};dates={};invalid=False
            for c in n.walk():
                if c.tag=='input' and c.attrs.get('type','').lower()=='password':invalid=True
                if c.tag=='select' and c.attrs.get('name'):
                    fields[c.attrs['name']]=[o.attrs.get('value') for o in c.walk() if o.tag=='option' and o.attrs.get('value')]
                if c.tag=='input' and c.attrs.get('type')=='date' and c.attrs.get('name'):
                    dates[c.attrs['name']]={k:c.attrs.get(k) for k in ('min','max')}
            if not invalid:forms.append(dict(action=action,fields=fields,date_fields=dates,method='get',review_status='pending'))
    if total is None:
        visible=normalize(dom.root.text()).translate(str.maketrans('০১২৩৪৫৬৭৮৯','0123456789'))
        m=re.search(r'(?i)(?:total\s+(?:records|results|judgments)|মোট)\s*[:：]?\s*(\d+)',visible)
        if m:total=int(m[1])
    return dict(links=links,next_pages=sorted(set(next_pages)),forms=forms,total_count=total,
                template_hash=digest(json.dumps(shape,separators=(',',':'))),body_hash=digest(data),
                adapter=source.adapter,adapter_version='visible-index-v2',publication_inventory_verified=False)


def filter_urls(page,source,year=None,category=None,date_start=None,date_end=None):
    """Submit only a reviewed, visible GET form with exact published option values."""
    profile=source.listing_profile or {}
    if not profile.get('reviewed') or not profile.get('evidence'):return []
    result=[]
    for value in (date_start,date_end):
        if value:date.fromisoformat(value)
    if date_start and date_end and date_start>date_end:raise ValueError('invalid_filter_date_interval')
    for form in page['forms']:
        if form['action']!=profile.get('action'):continue
        parameters=dict(parse_qsl(urlsplit(form['action']).query,keep_blank_values=True));valid=True
        for kind,value in [('year',year),('category',category)]:
            if value is None:continue
            name=profile.get(kind+'_field')
            if not name or str(value) not in form['fields'].get(name,[]):valid=False;break
            parameters[name]=str(value)
        for kind,value in [('date_start',date_start),('date_end',date_end)]:
            if value is None:continue
            name=profile.get(kind+'_field');field=form.get('date_fields',{}).get(name)
            if not field or field.get('min') and value<field['min'] or field.get('max') and value>field['max']:
                valid=False;break
            parameters[name]=value
        if valid:
            p=urlsplit(form['action']);result.append(source.allows(urlunsplit((p.scheme,p.netloc,p.path,urlencode(parameters),''))))
    return sorted(set(result))


def remember(store,source,url,page):
    previous=store.db.execute('SELECT * FROM listing_history WHERE source_id=? AND url=? ORDER BY observed_at DESC,rowid DESC LIMIT 1',
                              (source.source_id,url)).fetchone()
    drift=bool(previous and previous['template_hash']!=page['template_hash'])
    content_drift=bool(previous and previous['body_hash']!=page['body_hash'])
    sequence=store.db.execute('SELECT COALESCE(MAX(sequence),0)+1 FROM listing_history WHERE source_id=?',(source.source_id,)).fetchone()[0]
    lid=stable_id('listing',source.source_id,url,page['body_hash'])
    summary=dict(next_pages=page['next_pages'],adapter=page['adapter'],template_drift=drift,content_drift=content_drift,
                 page_kind=page.get('page_kind','listing'),boundary_recheck=bool(previous),review_status='required' if drift else 'pending')
    # Do not store labels or unnecessary source text in the inventory audit.
    with store.db:
        store.db.execute('INSERT OR IGNORE INTO listing_history VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                         (lid,source.source_id,url,page['body_hash'],page['template_hash'],sequence,len(page['links']),page['total_count'],
                          int(not page['next_pages']),now(),json.dumps(summary)))
    if drift:store.event('discover','template_drift_requires_adapter_review',source.source_id,lid)
    return summary


def boundary_urls(store,source_id):
    rows=[r for r in store.db.execute('SELECT url,data FROM listing_history WHERE source_id=? ORDER BY sequence',(source_id,))
          if json.loads(r['data']).get('page_kind')=='listing']
    return sorted({r[0] for r in (rows[:1]+rows[-1:])})


def import_partitions(store,sources,entries):
    if not isinstance(entries,list):raise ValueError('inventory_array_required')
    plans=[]
    for e in entries:
        if set(e)!={'source_id','url','publication_year','category','evidence_document_id','evidence_text','reviewer_category','review_status'}:
            raise ValueError('invalid_inventory_entry')
        source=sources[e['source_id']];url=source.allows(e['url'])
        if type(e['publication_year']) is not int or not 1800<=e['publication_year']<=2100 or not isinstance(e['category'],str) or not e['category']:
            raise ValueError('invalid_inventory_partition')
        if e['reviewer_category']!='qualified_legal' or e['review_status']!='accept':raise ValueError('inventory_review_required')
        row=store.db.execute('SELECT data FROM documents WHERE id=?',(e['evidence_document_id'],)).fetchone()
        d=json.loads(row[0]) if row else None
        if not d or d['source_id']!=source.source_id or not e['evidence_text'] or e['evidence_text'] not in d['text']:
            raise ValueError('inventory_evidence_mismatch')
        published=set()
        for link in d.get('links',[]):
            try:published.add(source.allows(urljoin(d['source_url'],link['href'])))
            except ValueError:continue
        if url not in published:
            raise ValueError('inventory_link_not_in_source')
        plans.append((source,url,e))
    for source,url,e in plans:
        store.enqueue(source,url,year=e['publication_year'],category=e['category'],parent=e['evidence_document_id'])
    return len(plans)
