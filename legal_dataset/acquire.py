"""Pinned public HTTPS, robots, durable host pacing and bounded recovery."""
import http.client
import socket
import ssl
import time
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from .policy import canonical_url, public_addresses
from .scheduling import GLOBAL_BUDGET, HostLimiter, allowed_delay
from .resources import check_disk

AGENT = 'BanglaBotLegalResearch/0.1'


class FetchError(ValueError):
    def __init__(self, code, retry_seconds=None):
        super().__init__(code)
        self.code, self.retry_seconds = code, retry_seconds


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address, timeout):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        # DNS is resolved once, all addresses checked, TLS still verifies the original host.
        sock = socket.create_connection((self.address, 443), timeout=self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def retry_delay(value):
    if value:
        try:
            seconds = int(value)
        except ValueError:
            try:
                seconds = (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                seconds = 300
        return max(3, min(seconds, 7 * 86400))
    return 300


class Fetcher:
    def __init__(self, store, source, transport=None):
        self.store, self.source = store, source
        self.transport = transport or self._request
        self.robots = {}

    def _pace(self, host, delay):
        if delay>86400:raise FetchError('crawl_delay_deferred',delay)
        window_wait=allowed_delay(self.source.time_windows)
        if window_wait:raise FetchError('outside_source_time_window',window_wait)
        limiter=HostLimiter(GLOBAL_BUDGET)
        try:remaining=limiter.reserve(host,delay)
        finally:limiter.close()
        if remaining > 60:
            raise FetchError('crawl_delay_deferred', remaining)
        if remaining > 0:
            time.sleep(remaining)
        with self.store.db:
            self.store.db.execute('INSERT INTO host_budget VALUES(?,?) ON CONFLICT(host) DO UPDATE SET last_request=excluded.last_request', (host, time.time()))

    def _request(self, url, headers, limit):
        p = urlsplit(url)
        addresses = public_addresses(p.hostname)
        connection = PinnedHTTPS(p.hostname, addresses[0], self.source.timeout_seconds)
        try:
            connection.request('GET', p.path + ('?' + p.query if p.query else ''), headers=headers)
            response = connection.getresponse()
            metadata = {k.lower(): v for k, v in response.getheaders()}
            status = response.status
            if status != 200:
                return status, metadata, b''
            length = metadata.get('content-length')
            if length and (not length.isdigit() or int(length) > limit):
                raise FetchError('file_size_or_length_invalid')
            if metadata.get('content-encoding', 'identity').lower() not in ('identity', ''):
                raise FetchError('compressed_response_not_supported')
            buf, size = [], 0
            while True:
                check_disk(self.store.root,getattr(self.store,'settings',{}).get('min_free_bytes',200000000))
                chunk = response.read(min(65536, limit + 1 - size))
                if not chunk:
                    break
                buf.append(chunk)
                size += len(chunk)
                if size > limit:
                    raise FetchError('file_size_limit')
            data = b''.join(buf)
            if length and len(data) != int(length):
                raise FetchError('truncated_response')
            return status, metadata, data
        finally:
            connection.close()

    def _call(self, url, delay, headers=None, robots=False):
        url = self.source.allows(url, robots=robots)
        limiter=HostLimiter(GLOBAL_BUDGET);host=urlsplit(url).hostname
        try:
            with limiter.serial(host):
                self._pace(host,delay);started=time.monotonic()
                try:
                    return self.transport(url, {'User-Agent': AGENT, 'Accept-Encoding': 'identity', **(headers or {})},
                                          min(self.source.max_bytes,512000) if robots else self.source.max_bytes)
                finally:
                    elapsed=time.monotonic()-started;limiter.observe(host,elapsed,self.source.latency_threshold_seconds)
                    self.store.measure('http',1,elapsed,self.source.source_id)
        finally:limiter.close()

    def _robots(self, url):
        host = urlsplit(url).hostname
        if host in self.robots:
            return self.robots[host]
        robots_url = f'https://{host}/robots.txt'
        status, headers, data = self._call(robots_url, self.source.delay_seconds, robots=True)
        if status != 200 or not data or len(data) > 512000 or b'<html' in data[:1000].lower():
            raise FetchError('robots_unavailable_or_invalid')
        try:
            text = data.decode('utf-8-sig')
        except UnicodeDecodeError as e:
            raise FetchError('robots_encoding_invalid') from e
        if not re.search(r'(?mi)^\s*user-agent\s*:',text) or re.search(r'(?i)captcha|access denied|type=["\']password',text):
            raise FetchError('robots_unavailable_or_invalid')
        parser = RobotFileParser(robots_url)
        parser.parse(text.splitlines())
        delay = max(self.source.delay_seconds, parser.crawl_delay(AGENT) or 0)
        for value in re.findall(r'(?mi)^\s*crawl-delay\s*:\s*([^#\r\n]+)',text):
            if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?',value.strip()):raise FetchError('robots_schedule_invalid')
            delay=max(delay,float(value.strip()))
        rate = parser.request_rate(AGENT)
        if rate and rate.requests:
            delay = max(delay, rate.seconds / rate.requests)
        self.store.event('collect', 'robots_checked', self.source.source_id)
        self.robots[host] = parser, delay
        return parser, delay

    def get(self, url, conditional=None):
        self.source.require_permission()
        for _ in range(4):
            url = self.source.allows(url)
            robots, delay = self._robots(url)
            if not robots.can_fetch(AGENT, url):
                raise FetchError('robots_denied')
            status, headers, data = self._call(url, delay, conditional)
            if status in (301, 302, 303, 307, 308):
                # No cookies, referer, auth, or cross-host conditional metadata forwarded.
                url = self.source.allows(urljoin(url, headers.get('location', '')))
                conditional = None
                continue
            if status in (429, 503):
                raise FetchError('rate_limited', retry_delay(headers.get('retry-after')))
            if status == 304:
                return url, status, headers, None, None
            if status in (401, 403, 407):
                raise FetchError('access_denied')
            if status >= 500:
                raise FetchError('temporary_server_error', 60)
            if status != 200:
                raise FetchError('http_failure')
            mime = headers.get('content-type', '').split(';')[0].strip().lower()
            if mime == 'application/pdf':
                if not data.startswith(b'%PDF-'):
                    raise FetchError('pdf_signature_mismatch')
            elif mime in ('text/html', 'application/xhtml+xml'):
                if b'<' not in data[:2048] or data.startswith(b'%PDF'):
                    raise FetchError('html_signature_mismatch')
                sample = data[:100000].lower()
                if any(x in sample for x in (b'captcha', b'type="password"', b'type=\'password\'', b'cf-chl-', b'access denied')):
                    raise FetchError('login_or_captcha')
            elif mime == 'text/plain':
                if b'\x00' in data or data.startswith(b'%PDF'):
                    raise FetchError('text_signature_mismatch')
            else:
                raise FetchError('unsupported_media_type')
            return url, status, headers, data, mime
        raise FetchError('redirect_loop_or_limit')


def collect(store, sources, settings, source_id=None, year=None, item_id=None, transport=None,category=None):
    fetchers, count = {}, 0
    while count < settings['max_items']:
        if (store.root / 'PAUSE').exists():
            store.event('collect', 'operator_paused')
            break
        item = store.claim(source_id, year, item_id,category)
        if not item:
            break
        count += 1
        try:
            source = sources[item['source_id']]
            source.require_permission()
            import shutil
            if shutil.disk_usage(store.root).free < source.max_bytes * 3:
                raise FetchError('insufficient_disk')
            fetcher = fetchers.setdefault(source.source_id, Fetcher(store, source, transport))
            previous = store.db.execute('SELECT * FROM artifacts WHERE source_id=? AND url=? ORDER BY retrieved_at DESC LIMIT 1',
                                        (source.source_id, item['url'])).fetchone()
            conditional = {}
            if previous:
                store.artifact_bytes(previous)
                if previous['etag']:
                    conditional['If-None-Match'] = previous['etag']
                if previous['last_modified']:
                    conditional['If-Modified-Since'] = previous['last_modified']
            url, status, headers, data, mime = fetcher.get(item['url'], conditional)
            if status == 304:
                if not previous:
                    raise FetchError('unconditional_304')
                aid = previous['id']
            else:
                aid = store.add_artifact(source.source_id, url, data, mime, 'live', headers.get('etag'), headers.get('last-modified'))
                if mime in ('text/html','application/xhtml+xml'):
                    from .inventory import parse_page,remember
                    page=parse_page(data,source,url);page['page_kind']=item['kind']
                    observed=remember(store,source,url,page)
                    if observed['template_drift']:
                        store.finish(item['id'],'blocked','template_drift_requires_adapter_review',artifact_id=aid)
                        break
            store.finish(item['id'], 'completed', artifact_id=aid)
            store.event('collect', 'not_modified' if status == 304 else 'acquired', source.source_id, item['id'])
        except (OSError, ValueError, http.client.HTTPException) as exc:
            code = exc.code if isinstance(exc, FetchError) else str(exc) if type(exc) is ValueError else 'temporary_network_error'
            # Only our controlled ValueError codes may be logged.
            if not code.replace('_', '').isalnum() or len(code) > 80:
                code = 'acquisition_error'
            delay = getattr(exc, 'retry_seconds', None)
            if code in ('outside_source_time_window','crawl_delay_deferred','host_concurrency_deferred'):
                due=(datetime.now(timezone.utc)+timedelta(seconds=delay or 60)).isoformat()
                store.finish(item['id'],'pending',code,not_before=due)
                with store.db:store.db.execute('UPDATE queue SET attempts=MAX(0,attempts-1) WHERE id=?',(item['id'],))
                break
            retryable = delay is not None or code == 'temporary_network_error'
            if retryable and item['attempts'] < 2:
                delay = max(delay or 0, 30 * 2 ** item['attempts'])
                due = (datetime.now(timezone.utc) + timedelta(seconds=delay)).isoformat()
                store.finish(item['id'], 'pending', code, not_before=due)
            else:
                store.finish(item['id'], 'failed' if retryable else 'blocked', code)
            store.event('collect', code, item['source_id'], item['id'])
            # Pressure, denial and policy failures stop this source's run, preserving its queue.
            if source_id or code in ('rate_limited', 'login_or_captcha', 'access_denied', 'robots_denied'):
                break
    return count
