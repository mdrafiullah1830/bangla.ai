# BanglaBot local dashboard

Run from the project root:

```sh
python3 dashboard/server.py
```

Open http://127.0.0.1:8765. Stop with Ctrl+C. Python 3.9+; no dependencies.
The server must remain running. Opening index.html directly cannot read project files.

The browser polls every two seconds and reflects additions/removals in the manifest and changes to job artifacts. It reads only project status files; it never launches workers, validates/merges outputs, edits sources, or trains models. Chat is a local keyword-based status helper, not an LLM. No external service is used.

The review percentage is checked records / manifest-assigned documents, not overall project completion or dataset ingestion. Hash matching checks input, response and results freshness; it does not rerun coordinator validation or verify protected release integrity, semantics or licensing. Merged metrics come separately from release_summary.json and may lag job results. Missing/invalid JSON is reported. Running states are persisted claims, not live PID checks. Phase 1 and training statements reflect the current checkpoint; future training integration requires a dedicated status artifact.
