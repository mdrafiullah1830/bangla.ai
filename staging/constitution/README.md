# বাংলাদেশ সংবিধান: প্রস্তুতির বর্তমান checkpoint

মূল সরকারি HTML ও তফসিলের ১৮ পৃষ্ঠা মিলিয়ে একটি পাঠযোগ্য বাংলা snapshot প্রস্তুত হয়েছে। তফসিলের সব পৃষ্ঠা rendered PDF-এর সঙ্গে স্বয়ংক্রিয়ভাবে তুলনা করা হয়েছে; ২৫টি পৃষ্ঠাভিত্তিক correction rule-এ ৩২টি occurrence সংশোধিত। এটি স্বাধীন পাঠ/আইনি যাচাই বা বর্তমান কার্যকর আইনের certified edition নয়। পৃথক user-authorized বিনামূল্যের স্থানীয় QLoRA-র দুইটি training run সম্পন্ন হয়েছে। প্রথম run-এর সমস্যা দেখে দ্বিতীয়টি ৮২টি উদাহরণে ৮৪ microstep/২১ optimizer update দিয়ে করা হয়। দ্বিতীয়টিতেও সমাবেশের শর্ত বোঝার canary ব্যর্থ হয়েছে; সাধারণ ব্যবহারের জন্য কোনো adapter সুপারিশ করা হয়নি। `training/README.md`, `training/refined/trained_checkpoint.json` ও `training/refined/check_review.json` দেখুন। Experimental source-context inspection-এর command আছে। Publication বা app integration হয়নি। Parallel review jobs এই কাজে চালানো বা পরিবর্তন করা হয়নি।

## প্রধান ফাইল

- `../../snapshots/constitution-bn-with-schedules.txt`: মূলপাঠ, সংশোধনী টীকা এবং সব ১৮ পৃষ্ঠার তফসিল একত্রিত পাঠ। শুরুতে verification সীমা আছে।
- `../../snapshots/constitution-bn.txt`: আগের পরিষ্কার মূল HTML পাঠ; প্রস্তাবনা, ১৭০টি অনুচ্ছেদ-এন্ট্রি ও ১০৭টি সংশোধনী টীকা। মূল নম্বর ১–১৫৩, অতিরিক্ত ও বিলুপ্ত এন্ট্রিসহ।
- `source/`: অপরিবর্তিত মূল সরকারি HTML, সূচি, ১৮ পৃষ্ঠার তফসিল ও ১৯৬ পৃষ্ঠার পরিশিষ্ট। পরিশিষ্ট raw reference হিসেবে আছে; তার ঐতিহাসিক/ইংরেজি দলিলকে বর্তমান বাংলা মূল বিধানের সঙ্গে মেশানো হয়নি।
- `schedules-corrected.txt`, `font_recovery/page-*.corrected.txt`: তফসিলের উদ্ধার ও সংশোধিত পাঠ। মূলের পুরোনো বানান এবং দৃশ্যমান source typo নিজে থেকে আধুনিকীকরণ করা হয়নি।
- `font_recovery/page-*.raw.json`, `*.converted.txt`: পৃষ্ঠার original glyph runs ও correction-পূর্ব Unicode রূপান্তর। `schedule_corrections.json`-এ পৃষ্ঠা, before/after, occurrence ও কারণ আছে। `schedule_page_review.json`-এ সব পৃষ্ঠার automated review ও render fingerprint আছে।
- `schedules-ocr-unverified.txt`, `ocr/`: আগের ভুলসহ raw OCR অক্ষত। এটি corrected text-এর উৎস হিসেবে স্বয়ংক্রিয়ভাবে ব্যবহার করা হয়নি।
- `documents.jsonl`: মূলপাঠের ১৭১টি পূর্ণ record। `schedule_documents.jsonl`: তফসিলের ১৮টি page record, PDF page/printed page ও schedule reference-সহ।
- `retrieval_candidates.jsonl`: মূলপাঠের ১৮২টি source-linked chunk; production search index নয়।
- `sft_candidates.jsonl`: আগের ১৭টি seed। `sft_expanded_candidates.jsonl`: নতুন ৯৯টি draft—৩০টি অনুচ্ছেদ-গ্রুপের ৯০টি formal/কথ্য/বানানভুল/প্রসঙ্গভিত্তিক প্রশ্ন, ৮টি clarification/সীমাবদ্ধতা শেখানোর উদাহরণ এবং ১টি দুই-অনুচ্ছেদের ব্যাখ্যা। ৯৯টি আলাদা নতুন আইনগত তথ্য নয়; প্রশ্নের ভাষার বৈচিত্র্য। আগের seed-এর সঙ্গে অন্ধভাবে concatenate করা যাবে না।
- `qa_seeds.json`, `behavior_seeds.json`: মানুষের পড়ার উপযোগী প্রশ্ন-উৎস। আইনি উত্তরে পূর্ণ অনুচ্ছেদ রাখা হয়েছে, যাতে শর্ত ও ব্যতিক্রম হারিয়ে না যায়। অধিকাংশ উত্তর এখনও উদ্ধৃতিভিত্তিক; আরও স্বাভাবিক সংক্ষিপ্ত ব্যাখ্যা/ভাষাবোধের স্বাধীন review প্রয়োজন।
- `diagnostic_probes.jsonl`: ভুল premise, শর্ত বাদ দেওয়া, উদ্ধৃতি ও না-জানা অবস্থার আচরণের ১২টি পরীক্ষা। এগুলো একই সংবিধান-উৎসের diagnostic; unseen-source heldout নয়।
- `training_readiness.json`, `hardware_profile.json`: Mac M1/৮ GiB মেমরি অনুযায়ী প্রস্তুতির অবস্থা; নির্দিষ্ট মডেল/revision, tokenizer দিয়ে token count ও সম্পন্ন pilot-এর configuration `training/`-এ আছে।
- `validation.json`, `integrity_report.json`, `protected_hashes.json`: যান্ত্রিক যাচাই, source fingerprint ও আগের ২৭৪০টি সুরক্ষিত ফাইল অপরিবর্তিত থাকার পরীক্ষা।

## বর্তমান আইনি অবস্থা ও ব্যবহারের অধিকার

সরকারি মূল উৎস:
https://bdlaws.minlaw.gov.bd/act-957.html
https://bdlaws.minlaw.gov.bd/act-print-957.html

সরকারি প্রকাশনা হওয়া এবং আজকের কার্যকর আইনের সম্পূর্ণ consolidated edition হওয়া এক বিষয় নয়। সুপ্রিম কোর্টের Writ Petitions 9935 ও 12431 of 2024-এর রায় সংরক্ষণ ও তার সিদ্ধান্তের অংশ পরীক্ষা করা হয়েছে। মুদ্রিত পৃষ্ঠা ১৩৬–১৩৮-এ ৭ক/৭খ, ৪৪(২), তত্ত্বাবধায়ক বিধান ও গণভোট-সম্পর্কিত সিদ্ধান্ত আছে। সংশ্লিষ্ট saved record-এ review flag দেওয়া হয়েছে। রায়ের ভিত্তিতে নিজেরা মূল সংবিধান পুনর্লিখন করা হয়নি; পরবর্তী appeal, stay, সংশোধন ও কার্যকারিতার তারিখ যাচাই এখনও বাকি। Flag না থাকা কোনো অনুচ্ছেদকে current-law clearance দেয় না।

Primary judgment:
https://www.supremecourt.gov.bd/resources/documents/2990353_WPNo9935and12431of2024.pdf

কপিরাইট আইন, ২০২৩-এর সরকারি পাঠ এবং সরকারি কর্ম/স্বত্ব/মেয়াদ/ব্যতিক্রম-সম্পর্কিত বিধান দেখা হয়েছে। শুধু public accessibility থেকে blanket training license বা public-domain status সিদ্ধান্ত নেওয়া হয়নি। প্রযোজ্য বিধি ও training ব্যবহার পর্যালোচনা বাকি। `legal_review.json` এবং `review_sources/manifest.json`-এ সীমা ও উৎস আছে।
https://bdlaws.minlaw.gov.bd/act-print-1452.html

সব candidate এখনও automated, factual_verification_pending, license=needs_review, split=null, split_group=SRC-004 এবং excluded_from_training=true। মূল source-review records-এর release hold বহাল আছে। পরবর্তী স্পষ্ট user instruction অনুযায়ী পৃথক private pilot export দিয়ে training করা হয়েছে; এতে স্বাধীন ব্যবহারাধিকার বা আইনি যাচাই সম্পন্ন বলে দাবি করা হয়নি। সংবিধানের সব প্রশ্নভাষা/তফসিল একই source group-এ থাকবে; অনুচ্ছেদ random train/test ভাগ করা যাবে না।

## পুনরুৎপাদন ও পরীক্ষা

Project root থেকে offline build:

```sh
python3 staging/constitution/build_preparation.py
python3 staging/constitution/build_probes.py
python3 staging/constitution/check_artifacts.py
python3 -m unittest discover -s staging/constitution/tests -v
```

Python stdlib ছাড়াও PDF glyph recovery-তে আগে থেকে থাকা pdfplumber প্রয়োজন। `vendor/`-এ hash-সহ MIT-licensed bijoy-unicode 1.0.1-এর প্রয়োজনীয় ফাইল ও license রাখা হয়েছে; কোনো global package installation হয়নি। এটি ফন্ট converter, আইনগত কর্তৃপক্ষ নয়।
https://github.com/KovaPDF/bijoy-unicode

শুধু `scripts/ingest_constitution.py` চালালে মূল HTML artifacts পুনর্গঠিত হয় এবং continuation-এর review flag/report reset হয়। চূড়ান্ত প্রস্তুতি পুনরুৎপাদনের জন্য উপরকার সম্পূর্ণ build command ব্যবহার করুন।

Render পুনর্গঠন:

```sh
pdftoppm -r 180 -png staging/constitution/source/schedules-official.pdf /tmp/bangla-schedule-ocr
```

পুরোনো OCR আলাদা script; final build সেটি overwrite করে না।

মডেল থেকে পরে পাওয়া prediction JSONL মূল্যায়ন:

```sh
python3 staging/constitution/evaluate_predictions.py /path/to/predictions.jsonl --output /path/to/report.json
```

প্রতি prediction-এ `id`, `model_id`, `model_revision`, `answer`, `citations:[{document_id, quote}]` লাগবে। Checker expected context-এ উদ্ধৃতি আছে কি না এবং নির্দিষ্ট source fragment বাদ পড়েছে কি না পরীক্ষা করে। যথার্থ paraphrase-ও fragment test-এ fail করতে পারে; সব শব্দ থাকলেও ভুল অর্থের উত্তর pass করতে পারে। তাই এটি semantic correctness score নয়। `manual_rubric` ধরে আলাদা review চাই। `training/`-এ base ও adapter-এর আসল prediction সংরক্ষণ করা হচ্ছে; exact-fragment comparison semantic accuracy বা সাধারণ মানোন্নয়নের প্রমাণ নয়।

## Mac M1-এর পরের নির্ভরতা

Observed hardware Apple M1, arm64, ৮ GiB unified memory; workspace volume-এ প্রায় ১২ GiB খালি ছিল। ঠিক ৪ বিলিয়ন parameter হলে কেবল FP16 weights প্রায় ৮ বিলিয়ন byte; 4-bit raw weights প্রায় ২ বিলিয়ন byte। এগুলো quantization metadata, activations, cache, gradients, optimizer, framework ও macOS বাদ দেওয়া হিসাব—বাস্তব peak memory বা fit-এর প্রমাণ নয়।

MLX LM Apple Silicon-এ quantized low-rank adaptation সমর্থন করে। নির্দিষ্ট model architecture ও memory মাপা ছাড়া ৮ GiB M1-এ তা চলবে বলে প্রতিশ্রুতি দেওয়া হয়নি।
https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md

পরবর্তী নির্ভরতা: independent text/legal/rights এবং release review; বিস্তৃত curriculum ও স্বাধীন evaluation। Base model/revision, tokenizer, token budget এবং এই ছোট M1 pilot-এর peak memory এখন মাপা হয়েছে; বড় run-এর feasibility আলাদা করে দেখতে হবে। পর্যাপ্ত স্বাধীন unseen-source evaluation ছাড়া সাধারণ সক্ষমতা বেড়েছে দাবি করা যাবে না। Public base model download ও private local pilot সম্পন্ন; কোনো paid compute বা publication হয়নি।

Inference-এ নতুন paragraph দেওয়া model weights নিজে থেকে বদলায় না; সেটি context হিসেবে ব্যবহৃত হয়। স্থায়ী adaptation-এর জন্য আলাদা training run লাগে।

পুরোনো ভাঙা PDF workspace থেকে মুছে ফেলার রেকর্ড `deletion_record.json`-এ আছে; backup তৈরি হয়নি। বাইরের backup বা forensic erasure দাবি করা হয়নি। কোনো scheduler বা external worker এই কাজের জন্য চালু নেই।
