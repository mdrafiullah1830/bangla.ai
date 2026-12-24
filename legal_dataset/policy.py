"""Typed configuration and boundaries. No network or project mutation on import."""
import hashlib
import ipaddress
import json
import os
import re
import socket
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE = ROOT / 'staging/legal_dataset/runtime'
DEFAULT_CONFIG = Path(__file__).parent / 'config/sources.json'
VERSION = 'legal-v1'


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode('utf-8')).hexdigest()


def stable_id(kind, *parts):
    return kind + '-' + digest(json.dumps(parts, ensure_ascii=False, separators=(',', ':')))[:24]


def atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = path.with_name(path.name + '.tmp-' + os.urandom(6).hex())
    try:
        with temp.open('x', encoding='utf-8') as f:
            os.chmod(temp, 0o600)
            f.write(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + '\n')
            f.flush()
            os.fsync(f.fileno())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def contained(base, relative):
    base = Path(base).resolve()
    p = (base / relative).resolve()
    if p == base or base not in p.parents:
        raise ValueError('path_outside_state')
    return p


def canonical_url(url):
    if not isinstance(url, str) or len(url) > 4096 or re.search(r'[\s\x00-\x1f\\]', url):
        raise ValueError('invalid_url')
    p = urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise ValueError('https_public_no_credentials_required')
    host = p.hostname.encode('idna').decode('ascii').lower()
    # Decode to catch encoded traversal / separators before allowlist matching.
    path = p.path or '/'
    decoded = path
    for _ in range(4):
        new = unquote(decoded)
        if new == decoded:
            break
        decoded = new
    if '%' in decoded or '\\' in decoded or any(x in ('.', '..') for x in decoded.split('/')) or re.search(r'[\x00-\x20]', decoded):
        raise ValueError('unsafe_url_path')
    # Preserve query order and values: filters may be semantically distinct.
    for key in re.split('[&;]', p.query):
        if re.match(r'(?i)(?:token|key|password|secret|auth|session|email)=', unquote(key)):
            raise ValueError('sensitive_query_excluded')
    return urlunsplit(('https', host, quote(decoded, safe='/~!$&\'()*+,;=:@-._'), p.query, ''))


def public_addresses(host):
    addresses = sorted({r[4][0] for r in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
    if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
        raise ValueError('non_public_network_destination')
    return addresses


@dataclass(frozen=True)
class Source:
    source_id: str
    publisher: str
    source_type: str
    authority_tier: str
    seeds: list
    hosts: list
    path_prefixes: list
    adapter: str
    languages: list
    permission: dict
    rights: dict
    max_bytes: int = 25000000
    delay_seconds: float = 3.0
    concurrency: int = 1
    timeout_seconds: int = 20
    enabled: bool = True
    terms_url: str = None
    reviewed_at: str = None
    available_start: str = None
    available_end: str = None
    contact_url: str = None
    health: str = 'not_checked'
    jurisdiction: str = 'BD'
    adapter_version: str = VERSION
    inventory_count: int = None
    time_windows: list = None
    latency_threshold_seconds: float = 5.0
    listing_profile: dict = None

    def allows(self, url, robots=False):
        u = canonical_url(url)
        p = urlsplit(u)
        if p.hostname not in self.hosts:
            raise ValueError('host_not_approved')
        if not robots and not any(p.path.startswith(x) for x in self.path_prefixes):
            raise ValueError('path_not_approved')
        return u

    def require_permission(self):
        if not self.enabled:
            raise ValueError('source_disabled')
        p = self.permission
        if p.get('status') != 'approved' or not p.get('evidence') or not p.get('reviewed_at'):
            raise ValueError('acquisition_permission_needs_review')
        if p.get('raw_retention') is not True or p.get('method') != 'public_https_get':
            raise ValueError('raw_retention_or_method_not_approved')
        if not p.get('expires_at') or date.fromisoformat(p['expires_at']) < date.today():
            raise ValueError('acquisition_permission_expired_or_undated')

    def export_allowed(self):
        if not self.enabled:
            return False
        r = self.rights
        return (r.get('status') == 'approved' and bool(r.get('evidence')) and
                bool(r.get('reviewed_at')) and bool(r.get('license')) and
                bool(r.get('attribution')) and r.get('training') is True and
                r.get('redistribution') is True and bool(r.get('expires_at')) and
                date.fromisoformat(r['expires_at']) >= date.today())


def load_config(path=DEFAULT_CONFIG):
    obj = json.loads(Path(path).read_text(encoding='utf-8'))
    if set(obj) != {'schema_version', 'settings', 'sources'} or obj['schema_version'] != VERSION:
        raise ValueError('invalid_config_schema')
    settings = obj['settings']
    expected = {'case_start', 'case_end', 'include_older_laws', 'max_items', 'max_frontier', 'split_seed', 'split_ratios'}
    from .resources import DEFAULTS
    if not expected.issubset(settings) or set(settings)-expected-set(DEFAULTS):
        raise ValueError('invalid_settings')
    settings={**DEFAULTS,**settings}
    if (not isinstance(settings['output_formats'],list) or not settings['output_formats'] or
            any(x not in ('jsonl','text') for x in settings['output_formats']) or
            not isinstance(settings['languages'],list) or not settings['languages'] or
            any(x not in ('bn','en','mixed','und') for x in settings['languages'])):
        raise ValueError('invalid_output_or_language_options')
    for key,low,high in [('shard_segments',1,100000),('extraction_workers',1,4),('worker_memory_mb',256,1024),
                         ('min_free_bytes',10000000,100000000000),('log_retention_days',1,3650),('max_log_events',100,1000000)]:
        if type(settings[key]) is not int or not low<=settings[key]<=high:raise ValueError('invalid_resource_setting')
    thresholds=settings['quality_thresholds']
    if not isinstance(thresholds,dict) or 'default' not in thresholds:raise ValueError('invalid_quality_thresholds')
    for value in thresholds.values():
        if (not isinstance(value,dict) or set(value)!={'min_chars','max_symbol_ratio','min_ocr_confidence'} or
                type(value['min_chars']) is not int or not 1<=value['min_chars']<=10000 or
                type(value['max_symbol_ratio']) not in (int,float) or not 0<value['max_symbol_ratio']<1 or
                type(value['min_ocr_confidence']) not in (int,float) or not 0<=value['min_ocr_confidence']<=100):
            raise ValueError('invalid_quality_thresholds')
    # Only documented safe overrides; credentials and arbitrary environment are never serialized.
    for key in ('case_start', 'case_end'):
        settings[key] = os.environ.get('BANGLABOT_LEGAL_' + key.upper(), settings[key])
        date.fromisoformat(settings[key])
    if settings['case_start'] > settings['case_end'] or type(settings['include_older_laws']) is not bool:
        raise ValueError('invalid_date_window')
    if any(type(settings[k]) is not int or not 1 <= settings[k] <= cap for k, cap in [('max_items', 96), ('max_frontier', 10000)]):
        raise ValueError('resource_cap_exceeded')
    ratios = settings['split_ratios']
    if (not isinstance(ratios, list) or len(ratios) != 3 or
            any(type(x) not in (int, float) or x <= 0 or x >= 1 for x in ratios) or abs(sum(ratios) - 1) > 1e-9):
        raise ValueError('invalid_split_ratios')
    if not isinstance(settings['split_seed'], str):
        raise ValueError('invalid_split_seed')
    sources = {}
    for raw in obj['sources']:
        try:
            s = Source(**raw)
        except TypeError as e:
            raise ValueError('invalid_source_fields') from e
        if (not re.fullmatch(r'[A-Z0-9_-]{2,50}', s.source_id) or s.source_id in sources or
                type(s.enabled) is not bool or type(s.concurrency) is not int or s.concurrency != 1 or
                type(s.max_bytes) is not int or not 1024 <= s.max_bytes <= 25000000 or
                type(s.delay_seconds) not in (int, float) or not 2 <= s.delay_seconds <= 60 or
                type(s.timeout_seconds) is not int or not 1 <= s.timeout_seconds <= 30):
            raise ValueError('invalid_source_limits_or_id')
        for key in ('publisher', 'source_type', 'authority_tier', 'adapter', 'jurisdiction', 'adapter_version'):
            if not isinstance(getattr(s, key), str) or not getattr(s, key):
                raise ValueError('invalid_source_identity')
        if s.adapter not in ('bdlaws', 'bdcode', 'gazette', 'supreme', 'scob', 'subordinate', 'ministry', 'directory', 'tribunal', 'statistics', 'status'):
            raise ValueError('unknown_adapter')
        for key in ('seeds', 'hosts', 'path_prefixes', 'languages'):
            if not isinstance(getattr(s, key), list) or not getattr(s, key) or any(not isinstance(x, str) or not x for x in getattr(s, key)):
                raise ValueError('invalid_source_lists')
        if any(not re.fullmatch(r'[a-z0-9.-]+', h) or '.' not in h for h in s.hosts):
            raise ValueError('invalid_host')
        if any(not p.startswith('/') for p in s.path_prefixes) or any(l not in ('bn', 'en') for l in s.languages):
            raise ValueError('invalid_path_or_language')
        for key in ('permission', 'rights'):
            d = getattr(s, key)
            if not isinstance(d, dict) or d.get('status') not in ('unknown', 'needs_review', 'requested', 'approved', 'denied'):
                raise ValueError('invalid_permission_state')
            for k in ('reviewed_at', 'expires_at'):
                if d.get(k):
                    date.fromisoformat(d[k])
            expected_keys = ({'status','evidence','reviewed_at','expires_at','method','raw_retention'} if key == 'permission'
                             else {'status','evidence','reviewed_at','expires_at','license','attribution','training','redistribution'})
            if set(d) != expected_keys:
                raise ValueError('invalid_permission_or_rights_fields')
            for k in ('raw_retention',) if key == 'permission' else ('training','redistribution'):
                if type(d[k]) is not bool:
                    raise ValueError('invalid_permission_boolean')
            if d.get('reviewed_at') and date.fromisoformat(d['reviewed_at']) > date.today():
                raise ValueError('future_permission_review_date')
        for u in s.seeds:
            s.allows(u)
        if type(s.latency_threshold_seconds) not in (int,float) or not 1<=s.latency_threshold_seconds<=30:
            raise ValueError('invalid_latency_threshold')
        if s.time_windows is not None:
            if not isinstance(s.time_windows,list):raise ValueError('invalid_source_time_windows')
            for w in s.time_windows:
                if (not isinstance(w,dict) or set(w)!={'start','end','weekdays'} or
                        any(not isinstance(w[k],str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',w[k]) for k in ('start','end')) or
                        w['start']>=w['end'] or not isinstance(w['weekdays'],list) or not w['weekdays'] or
                        any(type(d) is not int or not 0<=d<=6 for d in w['weekdays'])):
                    raise ValueError('invalid_source_time_windows')
        if s.listing_profile is not None:
            profile=s.listing_profile
            if (not isinstance(profile,dict) or not {'reviewed','evidence','action','year_field','category_field'}.issubset(profile) or
                    set(profile)-{'reviewed','evidence','action','year_field','category_field','date_start_field','date_end_field'} or
                    type(profile['reviewed']) is not bool or not isinstance(profile['evidence'],str) or
                    any(v is not None and not isinstance(v,str) for k,v in profile.items() if k.endswith('_field'))):
                raise ValueError('invalid_listing_profile')
            s.allows(profile['action'])
        for u in (s.terms_url, s.contact_url):
            if u:
                canonical_url(u)
        sources[s.source_id] = s
    return settings, sources
