"""Local, read-only project dashboard. No model or external API calls."""
import argparse
import hashlib
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
UI = Path(__file__).with_name('index.html')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def snapshot(root=ROOT):
    base = root / 'staging/parallel'
    warnings = []
    def read(path):
        try:
            value = json.loads(path.read_text())
            if not isinstance(value, dict):
                raise ValueError('Expected object')
            return value
        except (OSError, ValueError):
            warnings.append(str(path.relative_to(root)))
            return {}
    manifest = read(base / 'manifest.json')
    jobs = []
    for item in manifest.get('jobs', []):
        folder = base / 'jobs' / item['job_id']
        run = read(folder / 'run.json')
        validation = read(folder / 'validation.json')
        try:
            current = (validation.get('valid') is True and
                       item.get('input_sha256') == digest(folder / 'input.json') and
                       validation.get('response_sha256') == digest(folder / 'response.json') and
                       validation.get('results_sha256') == digest(folder / 'results.jsonl'))
        except OSError:
            current = False
        jobs.append(dict(id=item['job_id'], agent=item.get('assigned_agent'),
                         topics=item.get('topic_ids', []), documents=item.get('documents', 0),
                         checked=bool(current), status='schema checked' if current else run.get('status', 'waiting'),
                         records=validation.get('records', 0) if current else 0))
    summary = read(base / 'release_summary.json')
    total = sum(j['documents'] for j in jobs)
    reviewed = sum(j['records'] for j in jobs)
    return dict(jobs=jobs, total=total, reviewed=reviewed,
                percent=round(reviewed / total * 100, 1) if total else None,
                merged=summary.get('schema_validated_records'),
                editorial=summary.get('editorial_pending_records'),
                eligible=summary.get('training_eligible_records'), warnings=warnings,
                checkpoint=(root / 'PHASE1_STATUS.md').read_text() if (root / 'PHASE1_STATUS.md').exists() else 'Checkpoint unavailable')

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/api/status':
            try:
                body = json.dumps(snapshot(), ensure_ascii=False).encode()
            except Exception:
                self.send_error(503, 'Project files are temporarily unavailable')
                return
            mime = 'application/json; charset=utf-8'
        elif self.path in ('/', '/index.html'):
            body, mime = UI.read_bytes(), 'text/html; charset=utf-8'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    print(f'BanglaBot dashboard: http://127.0.0.1:{args.port}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
