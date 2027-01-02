# Fine-tune and test the BanglaBot model

We adapt a ready-made model, `Qwen/Qwen3-4B-Instruct-2507` (Apache-2.0), with QLoRA.
The data must be approved first; these scripts do not check facts or licenses.

```sh
pip install torch transformers peft accelerate bitsandbytes

# 1. Check rows, keep test sources out, write train/valid
python training/prepare.py --rows approved.jsonl --tests testset.json \
  --reserved reserved_groups.json --out build/data --tokenizer Qwen/Qwen3-4B-Instruct-2507

# 2. Short trial, then the full run (one 16 GB GPU)
python training/train_qlora.py --data build/data --out build/trial --steps 20
python training/train_qlora.py --data build/data --out build/adapter

# 3. Same questions to the ready-made and the tuned model
python training/answer.py --tests testset.json --out base.jsonl
python training/answer.py --tests testset.json --out tuned.jsonl --adapter build/adapter/final
python training/score.py --tests testset.json base.jsonl tuned.jsonl --show
```

`testset.json` and `reserved_groups.json` are kept out of this public repository so the
questions do not end up in someone's training data. They hold 99 questions in six
kinds: answer in the passage, false premise, answer missing from the passage, law with
conditions, general knowledge, and careful behaviour (emergencies, fraud, live prices).

The score is a keyword check. Read the failures and a sample of the passes before
deciding that a model is good enough. The tuned model should beat the ready-made one
overall and must not lose on `law`, `missing` or `care`.
