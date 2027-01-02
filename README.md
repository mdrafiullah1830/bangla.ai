# BanglaBot Bengali Dataset Project

Bangladesh-focused Bengali assistance dataset for adapting a ~4B multilingual model.
Hardware: MacBook M1, minimal budget. Two separate free local Constitution QLoRA training runs completed; the final candidate still failed a legal-condition canary and is available only for experimental inspection; see [pilot status and usage](staging/constitution/training/README.md). No external publishing or paid compute was used. The existing Chat UI backend remains separate from this local adapter.

## Status
- Phase 1 complete: workspace inspected, directory structure created, taxonomy built (50 topics x 5 subtopics).
- Phase 2 in progress: source registry and ingestion pipeline.
- Source-review candidates remain excluded from release. The latest user-authorized private Constitution pilot trained on 82 selected examples; this does not certify a production dataset or current legal accuracy. The old 25-QA schema demo remains historical.

## Running the Chat UI

The React chat client is in `ui-client/`; the Express API is in `backend/`.
For local development, create `backend/.env` from `.env.example` and set
`GPT_API_KEY` or `BANGLABOT_ENDPOINT`. Then run the backend and frontend in separate terminals:

```sh
cd backend
npm install
npm run dev
```

```sh
cd ui-client
npm install
npm run dev
```

To try the interface without the backend or an API key, run `npm run demo` in
`ui-client/` instead. It answers with built-in sample replies and is marked "ডেমো".

Open the Vite URL shown in the frontend terminal. The Vite development server
proxies `/api` requests to `http://localhost:5001`. Chat, Bengali browser speech
recognition (where supported), and text file attachments up to 50 KB are
available. The backend does not train a model.

### How an answer is made

1. `backend/src/knowledge.ts` searches the collected articles (`corpus/validated.jsonl` and, when present, `corpus/additions/`) for the question. Small talk, writing tasks and weak matches get no article.
2. Up to three passages go to the model with the question, in the same form the model is trained on (`backend/src/prompt.ts`).
3. The page shows links to the articles under the answer.

`BANGLABOT_ENDPOINT` points to BanglaBot's own model on any server with an OpenAI-style chat API (vLLM, llama.cpp, Ollama). Do not use llama-cpp-python 0.3.38: it was seen to drop long Bangla words, which can reverse a sentence. Without an own model, GPT answers. `cd backend && npm test` runs the tests.

Questions typed in English letters ("padma setur doirgho koto?") are matched to Bangla words first. With `SEMANTIC_DIR` set, search also compares meaning with `multilingual-e5-small` (MIT, 118 MB); the first start reads every article and takes several minutes.

### Running everything on your own computer
With `llama-server` (llama.cpp) and a `.gguf` model file:

```bash
MODEL_FILE=/path/to/model.gguf scripts/run_local.sh
```

Then open http://localhost:5001. `LAW_DIR` can point to a `staging/` folder with law text, which is not in this repository.

### Putting it online

The `Dockerfile` builds one image with the page, the API and the articles (about 200 MB of memory):

```sh
docker build -t banglabot .
docker run -p 5001:5001 --env-file backend/.env banglabot
```

The model itself runs elsewhere. Set `TRUST_PROXY=1` behind a host's proxy, and choose `REQUESTS_PER_MINUTE` and `REQUESTS_PER_DAY` to cap the cost. The counts are in memory, so they restart with the server.

## Directory Structure
```
bangla.ai/
├── taxonomy.json              # 50 topics x 5 subtopics (250 subtopics)
├── source_registry.jsonl      # Authoritative sources with license/attribution
├── DATASET_CARD.md            # Dataset documentation (pending)
├── ATTRIBUTION.md             # License notices and attributions (pending)
├── coverage_report.csv        # Per-topic coverage (pending)
├── validation_report.json     # Quality validation results (pending)
├── corpus/                    # Licensed Bengali text corpus (*.jsonl)
├── instructions/              # train/validation/test.jsonl instruction data
├── rag/                       # Versioned RAG knowledge records (*.jsonl)
├── evaluation/                # Held-out evaluation dataset (*.jsonl)
├── quarantine/                # Rejected records with reasons (*.jsonl)
├── scripts/                   # Collection/build/validation scripts
│   └── build_taxonomy.py
├── checkpoints/               # Resumable pipeline state
├── logs/                      # Failure logs
└── archives/                  # Versioned release archive + checksums
```

## Taxonomy Summary (50 topics)
Each topic has `name_en`, `name_bn`, and exactly 5 `subtopics`.

| ID | Topic (EN) | Topic (BN) |
|----|------------|------------|
| T01 | History | ইতিহাস |
| T02 | Language Movement & Liberation War | ভাষা আন্দোলন ও মুক্তিযুদ্ধ |
| T03 | Geography | ভূগোল |
| T04 | Constitution | সংবিধান |
| T05 | Government & Local Administration | সরকার ও স্থানীয় প্রশাসন |
| T06 | Citizen Services | নাগরিক সেবা |
| T07 | Law & Legal Aid | আইন ও আইনি সহায়তা |
| T08 | Elections | নির্বাচন |
| T09 | Economy | অর্থনীতি |
| T10 | Banking & Personal Finance | ব্যাংকিং ও ব্যক্তিগত অর্থ ব্যবস্থাপনা |
| T11 | Digital Payments | ডিজিটাল পেমেন্ট |
| T12 | Tax & Customs | কর ও কাস্টমস |
| T13 | Entrepreneurship | উদ্যোক্তা |
| T14 | E-commerce | ই-কমার্স |
| T15 | Agriculture | কৃষি |
| T16 | Fisheries | মৎস্য |
| T17 | Livestock | পশুসম্পদ |
| T18 | Food & Nutrition | খাদ্য ও পুষ্টি |
| T19 | General Health | স্বাস্থ্য |
| T20 | Healthcare & Emergency Assistance | স্বাস্থ্যসেবা ও জরুরি সহায়তা |
| T21 | Maternal/Child/Adolescent Health | মাতৃ/শিশু/কিশোর স্বাস্থ্য |
| T22 | Mental Health | মানসিক স্বাস্থ্য |
| T23 | School Education | স্কুল শিক্ষা |
| T24 | Higher Education | উচ্চশিক্ষা |
| T25 | Vocational Skills | কর্মমুখী শিক্ষা ও দক্ষতা |
| T26 | Scholarships | বৃত্তি |
| T27 | Careers | ক্যারিয়ার |
| T28 | Labour Rights | শ্রম অধিকার |
| T29 | Migration | অভিবাসন |
| T30 | Bengali Language & Grammar | বাংলা ভাষা ও ব্যাকরণ |
| T31 | Bengali Literature | বাংলা সাহিত্য |
| T32 | Dialects/Banglish/Translation | উপভাষা/বাংলিশ/অনুবাদ |
| T33 | Culture & Heritage | সংস্কৃতি ও ঐতিহ্য |
| T34 | Religion & Harmony | ধর্ম ও সম্প্রীতি |
| T35 | Society & Communities | সমাজ ও সম্প্রদায় |
| T36 | Rights & Inclusion | অধিকার ও অন্তর্ভুক্তি |
| T37 | Tourism | পর্যটন |
| T38 | Transport | পরিবহন |
| T39 | Land & Housing | ভূমি ও আবাস |
| T40 | Energy | বিদ্যুৎ ও জ্বালানি |
| T41 | Water & Sanitation | পানি ও স্যানিটেশন |
| T42 | Environment & Biodiversity | পরিবেশ ও জৈববৈচিত্র্য |
| T43 | Climate & Disasters | জলবায়ু ও দুর্যোগ |
| T44 | Digital Literacy | ডিজিটাল সাক্ষরতা |
| T45 | Cybersecurity & Privacy | সাইবার নিরাপত্তা ও গোপনীয়তা |
| T46 | Software/AI/IoT | সফটওয়্যার/এআই/আইওটি |
| T47 | Industry | শিল্প |
| T48 | Science & Mathematics | বিজ্ঞান ও গণিত |
| T49 | Sports | খেলাধুলা |
| T50 | Media Literacy & Fact-checking | মিডিয়া সাক্ষরতা ও তথ্য যাচাই |

## Minimum Record Fields (all outputs)
`id, topic_id, subtopic, language, content_type, text OR messages, source_id, source_url, revision_or_version, source_published_at, source_updated_at, retrieved_at, license, license_url, attribution, modification_notice, evidence_locator, evidence_text_or_permitted_reference, generation_method, verification_status, reviewer_type, privacy_status, quality_flags, split_group, split, content_hash`

- `null` for unknown dates; no invented values.
- Evidence excerpts kept within source permissions.
- AI-generated/translated records labeled explicitly.

## Key Policies
- No fabricated facts, citations, licenses, dates, or verification.
- Automated checks are NOT labeled as human/expert verification.
- Factual confidence, license status, and review status are tracked separately.
- Splits made by source document and duplicate cluster BEFORE QA generation (no cross-split leakage).
- Health, law, finance, religion, and contested history use stronger sourcing and neutral wording.
- Target: 10,000 unique instruction records only if licensed evidence supports it. Not a guarantee.

## Next Steps
1. Create `source_registry.jsonl` with provenance, license, and access conditions.
2. Build resumable, rate-limited ingestion pipeline (caching, retries, checkpoints, failure logs).
3. Collect first 5-topic batch, validate, then expand to all 50.
4. Generate corpus, instructions (train/val/test), RAG records, evaluation set, quarantine records.
5. Write DATASET_CARD.md, ATTRIBUTION.md, coverage_report.csv, validation_report.json.
6. Produce checksums and versioned release archive.

## Existing Workspace Files (untouched)
- `/Users/mdrafiullah/datasets/bbs_yearbook/processed/bbs_crop_production.csv` — header only, no data rows.
- `/Users/mdrafiullah/datasets/bbs_yearbook/processed/bbs_crop_yield.csv` — header only, no data rows.
- Other project folders (medical.ai.bd, bangladesh-women-safety, papiya, etc.) left untouched.
