# Source extension and incident recovery

These procedures apply to the isolated legal candidate pipeline. They authorize
neither collection nor release. Commands run from the project root. Existing
corpus, evaluation, release and parallel-job files are read-only inputs.

## Add an authorized source

1. Record publisher identity, exact HTTPS hosts/paths, publication categories and
   source-native identifiers in a new entry in `config/sources.json`. Keep access
   and reuse rights `needs_review` until actual evidence supports their scope.
   Access evidence must cover retrieval and raw retention; training and
   redistribution are independent decisions. Never copy credentials into config.
2. Describe the actual public listing/document templates using permitted saved
   fixtures. Distinguish unknown publication dates/counts from verified metadata.
   A new publication system is not proven compatible by a generic HTML fixture.
3. Prefer an existing adapter only after comparing its expected DOM against the
   saved source. Otherwise extend the adapter dispatch in `extract.py` and visible
   discovery controls in `inventory.py`. Preserve the common document schema and
   original evidence; document any schema change separately. A reviewed GET form
   profile must name fields/options actually present on the saved page.
4. Add independent fixtures covering pagination end/loops, missing totals,
   changed templates, restricted URLs, source structure and exact Bangla text.
   Verify rights failure prevents transport calls and export. Do not create
   fabricated legal cases or use a fixture as live compatibility evidence.
5. Run `python3 -m unittest discover -s legal_dataset/tests -v` and
   `python3 -m legal_dataset doctor`. Review the config validation result before
   any permitted network run. Use a separate state beneath
   `staging/legal_dataset/` for adapter trials.
6. Only after scoped acquisition approval, run bounded discovery/collection with
   `--source SOURCE_ID`, inspect saved traversal and raw hashes, and reconcile
   against a source-backed inventory. An HTTP failure is not an inventory end.
   No source becomes training eligible through this procedure.

## Contain and recover an ingestion incident

1. Create `staging/legal_dataset/runtime/PAUSE` to prevent new requests. Record the
   source/artifact IDs and controlled reason code without copying source text,
   private URLs, credentials or personal details into shared diagnostics.
   Inspect live process ownership before retrying; do not start a second writer.
2. Run `python3 -m legal_dataset audit` and
   `python3 -m legal_dataset status`. Preserve suspect originals privately and
   compare their hashes with capture metadata. A hash mismatch blocks reuse;
   never edit bytes to make the check pass. Revoke the source's acquisition
   approval if its access scope is uncertain. Do not clear rights/review holds.
3. For a parser/template incident, reproduce with a permitted fixture, fix the
   adapter and rerun its regression tests. Use `extract --artifact ARTIFACT_ID
   --rerun` only after the fix; prior transformations remain in history. A hard
   resource-isolation failure requires supported isolation, not a review override.
4. For network pressure/denial, inspect queue reason codes and `not_before`.
   Respect persisted backoff and leases. Do not bypass CAPTCHA, denied robots,
   restricted endpoints or source time windows. Permission retries require actual
   corrected evidence, not a change made merely to resume collection.
5. If metadata recovery is needed, use `backup`, then
   `restore --backup BACKUP_ID` for a dry run. Verify backup checksum/schema and
   scope before explicit `--apply`. A restore does not repair corrupt raw bytes.
   Source withdrawal/removal uses `retention-plan` then a reviewed dry-run `purge`;
   immutable-release/dependency/backup blockers must remain visible.
6. Repeat integrity, schema, review and split checks. Record affected IDs,
   correction reason and evidence in the coordinator's edit record. Remove
   `PAUSE` only after the incident cause is resolved and source access remains
   authorized. Resume with the existing queue, not a full rebuild. Suspect or
   unreviewed outputs remain excluded; no incident procedure approves publication.

## Local versus production operation

SQLite, a single writer per state and bounded flat-file shards support local
review. Worker budgets use physical capacity rather than current free memory;
they do not enforce a PDF heap limit. Unknown capacity selects serial extraction.
This host lacks supported hard PDF memory isolation, so its PDF candidates retain
that hold. Production acceptance additionally needs representative source/load
tests, permissions, a complete inventory, qualified review and isolated parsing.
No paid service, remote worker, embedding provider or model is assumed.
