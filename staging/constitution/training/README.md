# Free local Constitution adapter pilot

Two free local training runs completed. The first used 69 examples/69 steps and was not selected because fresh-load checks found malformed responses and an incorrect unrestricted-assembly answer. It is retained in `adapter/` with its original outputs. A corrective run in `refined/` used 82 examples from 23 article groups, 84 microsteps/21 optimizer updates, lower learning rate and accumulated gradients; its adapter is 1,312,448 bytes and peak GPU memory was about 3.22 GB. Actual weight updates were verified in both runs. Read `candidate_selection.json` for the current local-use decision. This does not establish broad improvement or legal reliability.

The user's latest instruction explicitly authorizes free local model download and training. This is a separate experimental pilot, beyond the earlier source-review-only scope. Existing corpus, releases, parallel jobs, split assignments and original excluded candidates remain unchanged. No paid service, credentials, browser sign-in, upload or publication is involved.

Selected base: `mlx-community/Qwen3-4B-Instruct-2507-4bit`, pinned revision `50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b`. Base license Apache-2.0; saved in `model/LICENSE.base-model`. Publisher weight SHA-256 is checked after download. MLX LM runs in `.venv/` using Apple Metal on M1 with 8 GiB memory.

`prepare_pilot.py` selects 69 complete chat examples from 26 article groups plus editorial behavior examples. It uses the exact local tokenizer, a shorter internal system prompt and a 768-token ceiling, without silently truncating legal text. Currentness-flagged and oversized examples are omitted and logged. Existing source-candidate exclusions and unresolved rights/factual-review metadata are retained; user authorization does not imply third-party rights clearance. This is a private experiment, not an approved dataset/model release or current-law certification.

`run_pilot.py` is bounded to one pass through the selected examples, batch size 1, rank-8 QLoRA on query/value projections of the last four layers. It keeps the 4-bit base weights frozen, masks prompt loss, enables gradient checkpointing and records per-step loss/memory. It saves the adapter separately, without a duplicate full model. Twelve same-source diagnostic prompts are generated before and after training with identical settings. Those probes are not an independent unseen-source test, and fragment coverage is not semantic correctness.

Runtime state lives in `state.json`, `metrics.jsonl`, `run_config.json`, `trained_checkpoint.json`, `baseline_outputs.jsonl`, `adapter_outputs.jsonl` and `comparison.json`. An existing adapter is never silently overwritten by a second run. `run.lock` prevents concurrent pilots. Inspect live PID and saved state before resuming after an interruption.

Reproduction, after inspecting current state and making sure no existing pilot is active:

```sh
staging/constitution/training/.venv/bin/python staging/constitution/training/prepare_pilot.py
staging/constitution/training/.venv/bin/python staging/constitution/training/run_pilot.py
```

This pilot does not cover every Constitution article or establish general language improvement. Broader adaptation requires a reviewed curriculum, adequate evaluation and separate source/current-law/rights decisions. Exact run status must be read from the state files; preparation is not evidence that training completed.

## Ask using the trained adapter

From the project root, with saved Article 27 supplied as context:

```sh
staging/constitution/training/.venv/bin/python staging/constitution/training/ask.py "আইনের দৃষ্টিতে সবাই কি সমান?" --article 27 --experimental
```

The final corrective candidate also failed the predeclared assembly-condition canary. No candidate is recommended for general legal Q&A. `--experimental` explicitly opens the saved candidate for source-context inspection and prints the source before the model answer. Use `--base` to compare the original frozen model. Use `--context-file /path/to/paragraph.txt` instead of `--article` to ask about a supplied UTF-8 paragraph. The CLI loads only local model files and requires no API key. It loads only the adapter selected in `candidate_selection.json`; if no candidate has passed local checks, it refuses an implicit fallback. It selects the recommended adapter automatically and does not perform further training. The existing web Chat UI is separate.

## Corrective run and quality gate

`refined_answers.json` contains concise automated editorial paraphrases linked to full source evidence in `refined/data_manifest.json`. Exact quoted spans were checked against the source, but independent factual/legal/rights review remains pending. Four negative-premise cases and three paragraph cases were added. The dataset contains 82 examples; 84 microsteps finish 21 accumulated-gradient updates, so two samples repeat to complete the last accumulation. This is recorded rather than called exactly one epoch.

The correction uses learning rate 5e-6, LoRA scale 8/rank 8, gradient accumulation 4 and batch size 1. It starts again from the unchanged pinned base, not the rejected adapter. `refined/check_protocol.json` predates the final six fresh-load canaries. Selection is an automated editorial decision for local experimentation only, never release approval or an independent benchmark result. No additional training starts automatically.

## Final observed outcome

Both training runs finished and their saved weights changed. The first candidate had empty/malformed answers and other regressions. The corrective candidate had six nonempty responses without replacement characters, but still incorrectly agreed with the claim that the assembly right had no conditions. Thus the critical gate failed; `recommended_adapter` stays null. Five other narrow canaries were acceptable under automated editorial review, which is not a benchmark accuracy score.

A source-first prompt made the model identify the restrictions on this one failing question, but that output hit the token cap and ended mid-quotation. This is a limited prompt-mitigation observation, not proof the training fixed the reasoning problem. Raw outputs remain in `refined/guarded_check.json`. The CLI uses a shorter source-first prompt and always shows the source in experimental mode; this remains unverified legal Q&A.

No further training, scheduler, publication or paid service is running. The trained files are usable as experimental artifacts; they are not certified current-law models.
