# Bangladesh legal dataset engineering

An isolated candidate pipeline for the supplied 100-work-package, 900-requirement specification. The requirement ledger is [requirements.json](../staging/legal_dataset/requirements.json). This implementation is **not a completed nationwide dataset**. Implementation, source collection and qualified review have separate statuses. Existing corpus, review jobs, application code and releases are read-only inputs.

`legal_dataset/` contains code, schemas, source candidates and synthetic tests. `staging/legal_dataset/` contains the original specification, inventory, requirement audit and execution evidence. Its private `runtime/` contains SQLite queue state, raw artifacts, transformations, review candidates, reports and eligible-only releases. The isolated `.venv/` supplies the patched PDF parser without changing existing Python packages. No model, tokenizer, embedding provider, trainer or scheduler is started.

## Installation and verification

Source extension, incident containment and selective recovery are documented in
[OPERATIONS.md](OPERATIONS.md). Requirement-by-requirement local acceptance
review is recorded separately from live-source and qualified legal acceptance in
`staging/legal_dataset/acceptance_evidence/`.

Python 3.9+ on POSIX; verified here on Python 3.14.8/macOS. Core queue, HTML extraction and reports use the standard library. Strict schema validation needs jsonschema. PDF parsing uses pypdf in an isolated environment. The existing global pypdf 6.17.0 was found outdated during the publisher-advisory check; the worker rejects versions below 7.4.2.

```sh
python3 -m venv staging/legal_dataset/.venv
staging/legal_dataset/.venv/bin/python -m pip install pypdf==7.4.2
# If jsonschema is absent, install it inside the venv and run the CLI with that interpreter:
staging/legal_dataset/.venv/bin/python -m pip install jsonschema==4.26.0
# Alternative interpreter after installing both optional dependencies:
# staging/legal_dataset/.venv/bin/python -m legal_dataset doctor
python3 -m legal_dataset doctor
python3 -m legal_dataset review-queue
python3 -m unittest discover -s legal_dataset/tests -v
python3 -m legal_dataset.run_checks
```

Only the isolated PDF dependency was installed in this task. No model downloads, paid services, external agent transfers, training, public release or contact messages are involved. Optional OCR uses existing `tesseract` with `ben+eng` data and `pdftoppm`. No language data is downloaded automatically. Parser dependencies and command paths are included in doctor output. A version pin is not a claim that a dependency has no vulnerabilities; repeat the advisory review before processing new sources.

## Operator commands

All commands below ran against this checkout except those explicitly labeled conditional. `status` is concise; detailed reports are saved on disk.

```sh
python3 -m legal_dataset init
python3 -m legal_dataset discover
python3 -m legal_dataset collect
python3 -m legal_dataset import-existing --manifest staging/legal_dataset/existing_laws.json --source LEG-BDLAWS
python3 -m legal_dataset import-existing --manifest staging/legal_dataset/existing_judgment.json --source LEG-SUPREME
python3 -m legal_dataset import-existing --manifest staging/legal_dataset/existing_schedules.json --source LEG-BDLAWS
python3 -m legal_dataset extract
python3 -m legal_dataset normalize
python3 -m legal_dataset link
python3 -m legal_dataset annotate
python3 -m legal_dataset index-existing
python3 -m legal_dataset split
python3 -m legal_dataset duplicates
python3 -m legal_dataset conflicts
python3 -m legal_dataset prepare-qa
python3 -m legal_dataset abstention-probes
python3 -m legal_dataset validate --strict
python3 -m legal_dataset audit
python3 -m legal_dataset export --version legal-candidate-v1
python3 -m legal_dataset report
python3 -m legal_dataset status
```

Expected current outcomes: collection is blocked by source permissions; local snapshots can be processed for private review; inherited split conflicts block reassignment; strict validation and export return exit 2 because no records qualify. A successful integrity audit does not certify legal facts, privacy or rights. Eight abstract synthetic abstention probes are private, unreviewed fixtures, not published cases or training records. QA preparation produces no candidates until source documents meet all release gates.

`--config PATH` and `--state PATH` go **before** the command. State must live below `staging/legal_dataset/` or a system temporary directory. It cannot point at an existing corpus or release. Configuration file values are overridden only by `BANGLABOT_LEGAL_CASE_START` / `BANGLABOT_LEGAL_CASE_END`, then validated. Defaults: 2010-01-01 through 2027-12-31; older relevant laws remain in scope. Future publication periods are reported as future pending. This creates no scheduled task.

Conditional continuation after actual permission and source-template review:

```sh
python3 -m legal_dataset discover --source LEG-BDLAWS --live
python3 -m legal_dataset resume --source LEG-BDLAWS --retry-permissions
python3 -m legal_dataset collect --source LEG-BDLAWS
python3 -m legal_dataset extract --source LEG-BDLAWS
python3 -m legal_dataset normalize --source LEG-BDLAWS
python3 -m legal_dataset link --source LEG-BDLAWS
python3 -m legal_dataset annotate --source LEG-BDLAWS --file reviewed_entities.json
python3 -m legal_dataset review --file human_attestations.json
python3 -m legal_dataset validate --strict
python3 -m legal_dataset export --version reviewed-subset-v1
```

The conditional sequence is **not evidence of a completed live collection**. It must be repeated through verified pagination until source-specific inventory reconciliation establishes an end. Generic discovery does not exhaust every source automatically. `--year` selects queue items with a verified year; unknown years are not guessed and seed catalogs are unpartitioned. Publication-system adapters now record visible next links, explicit totals, page sequences and template hashes. Reviewed visible GET forms support year/category/date filters; unknown or unreviewed fields are not submitted. Production compatibility still requires permitted representative fixtures and source review.

Incremental commands (conditional; no scheduler):

```sh
python3 -m legal_dataset refresh --source LEG-BDLAWS
python3 -m legal_dataset collect --source LEG-BDLAWS
python3 -m legal_dataset extract --source LEG-BDLAWS
python3 -m legal_dataset extract --artifact ARTIFACT_ID --rerun
python3 -m legal_dataset ocr --artifact PDF_ARTIFACT_ID --page 1
python3 -m legal_dataset lookup --date 2020-01-01 --jurisdiction BD --provision PROVISION_ID
python3 -m legal_dataset release-audit --release staging/legal_dataset/runtime/releases/RELEASE_ID
python3 -m legal_dataset rag-query --release staging/legal_dataset/runtime/releases/RELEASE_ID --query 'ধারা' --date 2020-01-01 --jurisdiction BD
```

`refresh` queues conditional retrieval without overwriting prior raw revisions. Extraction is idempotent and verifies raw integrity before reusing state. Explicit `--rerun` preserves prior document transformations in `document_history`. A parser failure remains an event and the artifact stays available for a selective rerun; it is never counted as parsed. OCR is a separate one-page candidate operation; it never replaces native text or repairs an illegible legal rule. Original/normalized OCR and word confidences are retained separately. Optional orientation and deskew produce a separate geometric candidate. Original and processed PNG hashes/settings are retained; source evidence remains authoritative. Low-confidence words and both image versions still require review.

Create `runtime/PAUSE` to stop new requests; remove it to permit a later operator run. One writer owns each state directory. A killed worker's five-minute lease must expire before `resume` can reclaim it. Permission retries are explicit and limited to the previously blocked permission classes; denials/CAPTCHAs are not automatically retried. There is no indefinite background work after a chat ends. A project-wide host budget and per-host process lock cover all adapters and independent state roots. Requests respect UTC source time windows, robots limits and adaptive slow-host delays; host concurrency remains one.

## Sources and access decisions

[config/sources.json](config/sources.json) lists ten candidate publication systems: Laws of Bangladesh, Bangladesh Code, current/older gazettes, Supreme Court judgments, SCOB, subordinate decisions, annual reports, judicial directories and Parliament. [Source observations](../staging/legal_dataset/source_observations.json) record actual portal lookups, limitations and unresolved rights. The list is not an exhaustive nationwide source inventory. Tribunal, ministry/agency and district-specific publications remain discovery gaps. Official titles do not imply resolved rights. SCOB editorial summaries are not automatically treated as court reasoning; aggregate reports never become invented cases.

Acquisition permission and training/redistribution rights are independent objects. To enable acquisition, a reviewer must document scoped evidence, review and expiry dates, public HTTPS GET method and permission for raw retention. Redistribution/training additionally require an applicable license, attribution, both permitted-use flags and current evidence. Do not simply change `status` to approve a source. Scope outside configured hosts/paths requires a separate, supported registry change. Source expiry disables use without deleting checkpoints.

Networking pins public resolved IPs while validating TLS against the allowlisted host, disables proxies/cookies/authentication, checks each redirect destination, requires readable robots rules, shares a durable host delay, caps response bytes and uses controlled retry codes. Unknown robots policy fails closed. 429/503 responses honor Retry-After; retries stop after three attempts. Site-wide totals and filter coverage are never inferred from HTTP failures. One failed page does not mean a source is exhausted.

## Schemas, evidence and review

The [schemas](schemas/) define law, provision, amendment, court, case, decision, timeline, claim, citation, relationship, term, sanction, statistic, QA and conflict records. `python3 -m legal_dataset schema --entity claim` prints a null scaffold. Fields and review rules are explained in [REVIEW_HANDBOOK.md](REVIEW_HANDBOOK.md). Unknown official identifiers and taxonomy remain null/unknown. No party name alone identifies a case. A case identity and each of its decisions have separate identifiers.

Entity annotation is imported as an array of complete schema-conforming records. Each substantive annotation requires exact source segment, character offsets and quote. Claim types separate allegations, denials, submissions, findings, reasoning and disposition. Regex citation candidates remain unresolved. No command independently adjudicates a case, certifies current law, infers a complete history from amendments or fills absent facts. Temporal lookup uses verified half-open applicability intervals `[valid_from, valid_to)`; open-ended validity requires explicit verification. Multiple/uncertain versions produce ambiguity or insufficient evidence.

Human attestation files are arrays with `document_id`, `revision_id`, `content_hash`, `reviewer_id` (role code, no private contact details), `reviewer_category`, `reviewed_at`, `outcome`, `evidence`, `fields` and `metadata`. Allowed categories: qualified legal, privacy or safety reviewers. Evidence identifies actual reviewed material and scope; no such reviewer is claimed by this implementation. Legal metadata changes require a qualified legal attestation. An attestation is tied to both raw revision and normalized content hash. A correction leaves review pending until accepted. Review cannot resolve licensing, hidden heldout matches or conflicts by itself.

`redact --file FILE` consumes explicit operator-selected segment spans. Each plan supplies document/revision/content hashes, a case-local scope and segment IDs with character spans, categories and role labels. No global real-person mapping is written. Originals remain private. Every transformation invalidates prior review. Regex contact/identifier checks cannot reliably identify all names or combinations of rare attributes; qualified minimization and re-identification review remain essential release gates.

Gold annotation requires independent double annotation of a stratified sample and qualified adjudication. That work has not occurred. `evaluate --predictions FILE --gold FILE` scores exact structured labels and abstention; it does not assess free-text legal faithfulness. `abstention-probes` provides unreviewed abstract checks for invented citations, missing dates, accusation without proof, obsolete text, incomplete documents, conflicting sources, unsupported predictions and missing evidence.

## Outputs, limits and recovery

SQLite is durable metadata storage with foreign keys, WAL and full synchronous transactions. It keeps queue leases, artifacts, segment locators, annotations, splits, heldout keys and controlled event codes. Raw files are content addressed and published atomically; no archives are extracted. State directories are mode 0700 and raw/metadata files 0600. File hashes and parent references are audited. A detected corrupt artifact blocks reuse and export. Keep the corrupt bytes private, record the item ID, quarantine the source and reacquire only through a permitted source path. Never repair an original silently.

Reports include actual raw/normalized byte sizes, independent document/segment/provision counts, language distributions, queue/error states, year coverage and unresolved gaps. No target tokenizer was supplied. Whitespace-unit counts are explicitly not model tokens. No padding, duplication or synthetic historical cases are used to meet a size target. A 25 MB artifact may require substantially more parser working memory; disk preflight reserves three artifact sizes for basic acquisition and 200 MB for one OCR job. These are conservative bounds, not measured throughput estimates.

PDF parsing runs in a separate process with CPU, time, input, page and output caps. This host rejects heap/address-space limits, and process RSS inspection is unavailable in its sandbox. Such output carries `parser_memory_cap_unavailable_on_host` and remains in review. Hard parser memory isolation needs a supported container or operating-system limit before production processing; no bypass is attempted. Patched dependencies reduce known issues but do not supply a sandbox for arbitrary hostile PDFs.

Eligible releases are immutable version directories containing JSONL, structural text shards/sidecars, accepted entity tables, attribution, coverage/quality reports, RAG chunks and checksums. No release is made when zero records qualify. The synthetic end-to-end test creates a release only in a temporary directory. Pending/quarantine directories are never globbed into export or RAG. Retrieval checks release integrity and supports jurisdiction/language and evidence-backed date filtering. Embeddings are not configured. No production current-law answer is certified here.

Retention defaults: keep private candidates only while the source review is active; operator must review retention at least every 30 days, and immediately on permission withdrawal. Stop the source, record affected artifact IDs, verify no release references them, and remove prohibited content under an authorized deletion process. This version documents the workflow but does not automatically delete originals or historical releases. Logs are SQLite metadata with no snippets; configured retention days and maximum rows bound events/measurements. Metadata schema 1↔2 uses a reversible partition-index migration with a checksum-protected pre-migration backup. Unknown schema versions are rejected. Explicit state-local purge refuses immutable-release, dependent-annotation and backup references. Original sources are never deletion targets. SQLite secure_delete/checkpoint/VACUUM reduce retained database content; filesystem forensic erasure is not certified.

The previous 47 engineering gaps now have implementation and fixture coverage, recorded individually in the requirement ledger; production source validation and external prerequisites remain separate acceptance gates. The pipeline does not claim that schemas establish semantics, fixtures establish real portal compatibility, or a small local run establishes nationwide coverage. Separate approval and planning are required before model training.


## Continuation commands and controls

`review-queue` writes a metadata-only, explicitly targeted risk ranking and a
separate `quality_components.json` report. The latter retains measured lengths,
symbol ratio, configured type thresholds, OCR confidence (null when unknown),
extraction flags and independent rights/review/temporal gates. Neither report
contains document titles, quotes, URLs or private names. Ranking is a heuristic;
it does not certify representativeness, legal accuracy or reviewer qualifications.
No attestation is created. A constitutional/statutory item, critical conflict,
linked-attribute risk or OCR concern raises its priority for qualified review.

Export now fails before creating any files when any stored entity annotation
has invalid schema or source spans, including pending annotations. Typed links
must point to the correct entity, document or segment kind; an existing document
ID cannot masquerade as a court ID. Identifier arrays reject empty IDs, duplicate
values and object/numeric references. This tightens validation of existing
`legal-v1` candidates without changing original sources or declaring any record
expert-verified.

The continuation is documented in `staging/legal_dataset/CONTINUATION_REPORT.md`. Additional commands below are implemented and fixture-tested; commands requiring reviewed input are conditional examples. No real permission, alias, gold annotation or privacy attestation is supplied by these examples.

```sh
python3 -m legal_dataset --format jsonl --language bn export --version BN_SUBSET
python3 -m legal_dataset extract --rerun --workers 2
python3 -m legal_dataset extract --source LEG-SUPREME --year 2020
python3 -m legal_dataset discover --source LEG-SUPREME --year 2020 --category civil --date-start 2020-01-01 --date-end 2020-12-31 --recheck-boundaries
python3 -m legal_dataset inventory-import --file reviewed_inventory.json
python3 -m legal_dataset resolve --aliases reviewed_aliases.json --date 2020-01-01
python3 -m legal_dataset glossary --term TERM --law LAW_ID --date 2020-01-01
python3 -m legal_dataset agreement --first independent_a.json --second independent_b.json --threshold 0.95 --minimum-items 20
python3 -m legal_dataset similarity-calibrate --file reviewed_duplicate_pairs.json --threshold 0.9
python3 -m legal_dataset overlaps
python3 -m legal_dataset risk-screen --file private_quasi_identifiers.json --minimum-group 5
python3 -m legal_dataset backup
python3 -m legal_dataset migrate --target 2
python3 -m legal_dataset restore --backup BACKUP_ID
python3 -m legal_dataset retention-plan --artifact ARTIFACT_ID --reason permission_withdrawn
python3 -m legal_dataset purge --plan PLAN_ID
```

Restore/purge are dry runs unless explicitly given `--apply`. Do not apply them to production records without reviewing their scope and blockers. Purge targets only new runtime copies and derived records, refuses retained backup/release references, and logs IDs/counts/reasons rather than deleted text. All restore/removal behavior was tested with synthetic temporary states; production source candidates were not purged.

Optional configuration settings are `output_formats`, `languages`, `shard_segments`, `extraction_workers`, `worker_memory_mb`, `min_free_bytes`, `log_retention_days`, `max_log_events` and `quality_thresholds`. Defaults and type/cap checks are in `resources.py` / `policy.py`. Formats control primary corpus variants; manifests, sidecars and RAG metadata remain JSON/JSONL. Every shard is checksummed. Incremental `diff.json` lists added, changed, removed and excluded document IDs plus changed ancillary files. Immutable version IDs cannot be reused with different export options.

Parallel extraction uses bounded process batches with parent-only SQLite commits. CPU, conservative physical-memory budgets and disk headroom reduce worker count; unknown memory disables parallel work. This is scheduling/resource estimation, not a substitute for the hard PDF heap isolation still unavailable on this host. Actual extraction/normalization/HTTP item counts and elapsed durations appear in report performance fields. Physical memory capacity is explicitly distinguished from currently free memory.

Visible listing adapters keep totals null when absent. Source configuration can include a reviewed `listing_profile` with an allowlisted GET action, exact published field names and optional date fields. Only visible allowed options/bounds can be submitted. Page-provided `data-metadata-verified` claims are ignored. `inventory-import` requires qualified source-backed publication-year/category evidence; it never invents years from case filing references. First/last recorded listing boundaries can be conditionally refreshed, and changed templates block source promotion pending adapter review.

Nested lists, clause candidates, provision footnotes, headings, table cell geometry and explicit DOM language manifestations remain linked to source locations. Span/merged-cell errors trigger holds. Native PDF pages retain original layout alongside proposed column reading order and cross-page paragraph fragments. Legacy font metadata routes pages to OCR/review; no unverified legacy mapping is applied. Header/footer removal is only a proposed corpus view; an accepting editorial attestation must include its exact `corpus_view_hash`. Source evidence remains unchanged. A legal attestation cannot remove the hard-memory-cap hold or repair encoding corruption by relabeling it.

Citation resolution requires an explicit internal reference or a reviewed, dated, exact-evidence alias and a unique applicable provision version. Ambiguous context/versions remain unresolved. Alias entries contain `alias`, `law_id`, `jurisdiction`, `status`, `reviewer_category`, `confidence`, exact-span `evidence`, `valid_from`, `valid_to`, `reviewed_at` and `reviewer_id`. Terminology lookup keeps historical finite intervals distinct and refuses to invent an open-ended validity interval.

Agreement scoring requires independent qualified reviewer IDs, identical item coverage and a predefined minimum sample/threshold. No real gold sample was scored here. Near-duplicate candidates use deterministic 32-minhash fingerprints and exact Jaccard checks; thresholds are inspectable and require representative labeled calibration before production claims. Overlap reporting quantifies cross-split near duplicates, shared citations and long-line hashes without treating a common statutory quotation as conclusive leakage. Reviewed entity exports cannot draw evidence from unapproved grounding documents.

Privacy risk screening accepts case-local document IDs and explicit district/age-band/occupation-category/event-year/case-category quasi-identifiers. Rare combinations trigger an additional release hold; no anonymity is certified. A qualified privacy/legal attestation with source evidence is required to resolve that hold. No party-name extraction or global person linking is performed.
