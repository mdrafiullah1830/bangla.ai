# Command-driven collection and future cloud training

From the repository root (Python 3.9+, no dependencies):

```sh
python3 automation/pipeline.py collect --url 'https://YOUR-SITE.org/article' --keyword 'ইতিহাস' --keyword 'বাংলা' --max-pages 10
python3 automation/pipeline.py status
python3 automation/pipeline.py training-plan
```

Replace the example URL with an authorized public article URL. Keywords use OR matching, not AI relevance classification. The command visits up to the selected number of pages (maximum 96), follows same-origin links, and saves candidate paragraphs and status under a new `staging/web_collection/<run-id>/`. It does not alter existing review jobs, corpus, evaluation or releases. Each run is independent; deduplication is exact and within-run only. No command has been scheduled; run the command when collection is wanted.

HTTPS only; no authentication, cookies, query URLs, cross-origin links, redirects, proxy, paywall bypass or JavaScript execution. Redirecting URLs must be replaced with their canonical URL. Public DNS addresses are checked; this local CLI is not a hardened multi-user network service and must not be exposed as a public URL-fetching endpoint. robots.txt must be readable and allow each page (missing robots fails closed). Two-second minimum delay, server crawl-delay/request-rate respected, 20-second timeout, 2 MB/page bound. A denied page/error is recorded without retry loops.

Paragraph extraction and contact-pattern rejection are conservative heuristics. They can miss personal information and include irrelevant content. All candidates retain privacy/editorial/factual/license/heldout review gates and training exclusion. Source URLs and text may themselves contain personal information; review before sharing. Licensing is never inferred from public availability or robots permission. Unknown taxonomy and source split remain null. Future deduplication and heldout checks must cover the existing corpus before assigning new splits; never reassign existing source groups.

Collection is implemented. Cloud training is deliberately not yet connected: the user plans to select cloud infrastructure later. `cloud_training.example.json` is a plan, not an executable trainer. After model, provider and budget selection, implement a trainer adapter against an approved immutable dataset, then evaluate the candidate before release. Raw collected pages are not instruction/answer pairs, and this command does not fabricate QA or teach the deployed bot automatically.

Progress is persisted after each attempted page. Interrupted runs retain their records and are marked interrupted on handled termination; hard kills may leave collecting state. Do not interpret this state as a live process. There is no resume/scheduler or dashboard connection in this version; use `status` to read collection progress. The existing dashboard continues to show its original review metrics.

Tests (offline, fixture pages; no website contacted):

```sh
python3 -m unittest discover -s automation/tests -v
```
