#!/usr/bin/env python3
"""Bounded public-page ingestion. Standard library only; staging writes only."""
import argparse
import hashlib
import ipaddress
import json
import re
import socket
import time
import uuid
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'staging/web_collection'
AGENT = 'BanglaBotResearch/0.1'
LIMIT = 2_000_000

def now():
    return datetime.now(timezone.utc).isoformat()

def save(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(path)

def public_url(url, origin=None):
    p = urlsplit(url)
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Only public HTTPS URLs without credentials are supported')
    if p.query:
        raise ValueError('Query URLs are excluded; provide public article URLs')
    if origin and p.netloc.lower() != origin:
        raise ValueError('Cross-origin URLs are excluded')
    addresses = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('Non-public address excluded')
    return urlunsplit((p.scheme, p.netloc.lower(), p.path or '/', '', ''))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def fetch(url):
    # Redirects and environment proxies are disabled; no cookies or authentication.
    public_url(url)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(Request(url, headers={'User-Agent': AGENT}), timeout=20) as response:
        mime = response.headers.get_content_type()
        if mime not in ('text/html', 'text/plain'):
            raise ValueError('Unsupported content type')
        data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError('Page exceeds 2 MB limit')
        return data.decode(response.headers.get_content_charset() or 'utf-8', errors='replace'), mime

class Article(HTMLParser):
    """Extract paragraphs/headings only; scripts, forms and navigation excluded."""
    BLOCKED = {'script', 'style', 'nav', 'footer', 'header', 'form', 'aside', 'noscript'}
    VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    def __init__(self):
        super().__init__()
        self.stack, self.parts, self.links = [], [], []
    def handle_starttag(self, tag, attrs):
        if tag not in self.VOID:
            self.stack.append(tag)
        if not self.BLOCKED.intersection(self.stack) and tag == 'a':
            self.links.extend(v for k,v in attrs if k == 'href' and v)
        if tag in {'p','h1','h2','h3','li'}:
            self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in self.stack:
            del self.stack[len(self.stack)-1-self.stack[::-1].index(tag):]
    def handle_data(self, data):
        if not self.BLOCKED.intersection(self.stack) and set(self.stack).intersection({'p','h1','h2','h3','li'}):
            self.parts.append(data)
    def text(self):
        return '\n'.join(' '.join(line.split()) for line in ''.join(self.parts).splitlines() if line.strip())

def candidate(text, keywords):
    if len(text) < 150:
        return 'too_short'
    if not any(k.casefold() in text.casefold() for k in keywords):
        return 'off_topic'
    # Conservative heuristic, not a guarantee of privacy. Human review remains mandatory.
    if re.search(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:\+?\d[\s()-]*){9,}', text):
        return 'possible_personal_contact'
    return None

def collect(args):
    seed = public_url(args.url)
    origin = urlsplit(seed).netloc
    robots_url = f'https://{origin}/robots.txt'
    body, _ = fetch(robots_url)  # Fail closed if robots is unavailable, even a 404.
    robots = RobotFileParser(robots_url)
    robots.parse(body.splitlines())
    delay = max(2, robots.crawl_delay(AGENT) or 0)
    rate = robots.request_rate(AGENT)
    if rate and rate.requests:
        delay = max(delay, rate.seconds / rate.requests)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]
    folder = BASE / run_id
    folder.mkdir(parents=True)
    status = dict(run_id=run_id, state='collecting', started_at=now(), source=seed,
                  keywords=args.keyword, max_pages=args.max_pages, visited=0, accepted=0,
                  excluded_from_training=True, training_status='not_configured', events=[])
    queue, seen, hashes = [seed], set(), set()
    save(folder/'status.json', status)
    try:
        with (folder/'candidates.jsonl').open('x', encoding='utf-8') as output:
            while queue and status['visited'] < args.max_pages:
                url = queue.pop(0)
                if url in seen:
                    continue
                seen.add(url)
                status['visited'] += 1
                try:
                    time.sleep(delay)
                    url = public_url(url, origin)
                    if not robots.can_fetch(AGENT, url):
                        raise ValueError('robots.txt disallows this page')
                    raw, mime = fetch(url)
                    parser = Article()
                    if mime == 'text/html':
                        parser.feed(raw)
                        text = parser.text()
                    else:
                        text = raw.strip()
                    for link in parser.links:
                        target = urljoin(url, link).split('#')[0]
                        p = urlsplit(target)
                        if p.scheme == 'https' and p.netloc == origin and not p.query and target not in seen and target not in queue and len(queue) < 500:
                            queue.append(target)
                    reason = candidate(text, args.keyword)
                    fingerprint = hashlib.sha256(text.encode()).hexdigest()
                    if fingerprint in hashes:
                        reason = 'duplicate'
                    if reason:
                        status['events'].append(dict(url=url, outcome=reason))
                    else:
                        hashes.add(fingerprint)
                        record = dict(id=fingerprint, source_url=url, collected_at=now(), text=text,
                                      topic_keywords=args.keyword, topic_id=None, subtopic_id=None,
                                      inherited_split=None, source_group=origin, sha256=fingerprint,
                                      factual_verification='pending', license_status='needs_review',
                                      privacy_review='pending', editorial_status='pending',
                                      heldout_overlap_check='pending', excluded_from_training=True)
                        output.write(json.dumps(record, ensure_ascii=False)+'\n')
                        output.flush()
                        status['accepted'] += 1
                        status['events'].append(dict(url=url, outcome='staged_for_review'))
                except (OSError, ValueError) as exc:
                    status['events'].append(dict(url=url, outcome='skipped', reason=str(exc)))
                status['updated_at'] = now()
                save(folder/'status.json', status)
        status['state'] = 'awaiting_review'
    except BaseException:
        status['state'] = 'interrupted'
        raise
    finally:
        status['updated_at'] = now()
        save(folder/'status.json', status)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    print(f'Artifacts: {folder}')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    c = commands.add_parser('collect')
    c.add_argument('--url', required=True)
    c.add_argument('--keyword', action='append', required=True)
    c.add_argument('--max-pages', type=int, choices=range(1,97), default=10, metavar='1..96')
    commands.add_parser('status')
    commands.add_parser('training-plan')
    args = parser.parse_args()
    if args.command == 'collect':
        if any(not k.strip() for k in args.keyword):
            parser.error('Keywords cannot be empty')
        collect(args)
    elif args.command == 'status':
        for p in sorted(BASE.glob('*/status.json')):
            print(p.read_text())
    else:
        print((Path(__file__).parent/'cloud_training.example.json').read_text())

if __name__ == '__main__':
    main()
