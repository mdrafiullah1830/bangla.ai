#!/usr/bin/env python3
"""QLoRA fine-tune of a ready-made ~4B chat model on one GPU (16 GB is enough).

python train_qlora.py --data build/data --out build/adapter
Add --steps 20 for a short trial, --no-4bit for CPU/tiny-model checks.
Re-running with the same --out resumes from the last checkpoint.
"""
import argparse, json
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import (AutoConfig, AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig,
                          Trainer, TrainingArguments)
from transformers.trainer_utils import get_last_checkpoint


def encode(tok, messages, limit):
    """Token ids with labels only on the assistant's answer."""
    def ids(msgs, **kw):
        return tok.apply_chat_template(msgs, tokenize=True, return_dict=True, **kw)["input_ids"]
    prompt = ids(messages[:-1], add_generation_prompt=True)
    full = ids(messages)
    if full[:len(prompt)] != prompt:
        raise ValueError("chat template: the prompt is not a prefix of the full text")
    if len(full) > limit:
        return None
    return {"input_ids": full, "labels": [-100] * len(prompt) + full[len(prompt):]}


def load(path, tok, limit):
    rows = [json.loads(l)["messages"] for l in Path(path).read_text("utf-8").splitlines() if l.strip()]
    enc = [e for e in (encode(tok, r, limit) for r in rows) if e]
    print(f"{path}: {len(enc)} of {len(rows)} rows fit in {limit} tokens")
    return enc


def collate(pad):
    def f(batch):
        n = max(len(b["input_ids"]) for b in batch)
        fill = lambda key, v: torch.tensor([b[key] + [v] * (n - len(b[key])) for b in batch])
        mask = torch.tensor([[1] * len(b["input_ids"]) + [0] * (n - len(b["input_ids"])) for b in batch])
        return {"input_ids": fill("input_ids", pad), "labels": fill("labels", -100), "attention_mask": mask}
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-4B-Instruct-2507")
    ap.add_argument("--revision")
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=2)
    ap.add_argument("--steps", type=int, default=-1)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--accum", type=int, default=8)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--eval-rows", type=int, default=100)
    ap.add_argument("--eval-every", type=int, default=50)
    ap.add_argument("--no-4bit", action="store_true")
    a = ap.parse_args()

    tok = AutoTokenizer.from_pretrained(a.model, revision=a.revision)
    train, valid = (load(Path(a.data) / f"{n}.jsonl", tok, a.max_tokens) for n in ("train", "valid"))
    valid = valid[:a.eval_rows]
    gpu = torch.cuda.is_available()
    # Gemma overflows in fp16, so it uses bf16 even where the GPU only emulates it (T4).
    gemma = "gemma" in AutoConfig.from_pretrained(a.model, revision=a.revision).model_type
    bf16 = gpu and (gemma or torch.cuda.is_bf16_supported(including_emulation=False))
    kw = {"revision": a.revision, "dtype": (torch.bfloat16 if bf16 else torch.float16) if gpu else torch.float32}
    if not a.no_4bit:
        kw["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=kw["dtype"])
        kw["device_map"] = {"": 0}
    model = AutoModelForCausalLM.from_pretrained(a.model, **kw)
    model.config.use_cache = False
    if gemma:  # the usual helper would turn Gemma's 6 GB embedding table into 12 GB
        for p in model.parameters():
            p.requires_grad = False
        model.enable_input_require_grads()
    elif not a.no_4bit:
        model = prepare_model_for_kbit_training(model)
    model = get_peft_model(model, LoraConfig(
        r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
        # text layers only, in case the model also has vision or audio parts
        target_modules=r"^(?!.*(vision|audio)).*\.(q|k|v|o|gate|up|down)_proj$"))
    for p in model.parameters():  # fp16 loss scaling needs full-precision trainable weights
        if p.requires_grad:
            p.data = p.data.float()
    model.print_trainable_parameters()

    args = TrainingArguments(
        output_dir=a.out, num_train_epochs=a.epochs, max_steps=a.steps, learning_rate=a.lr,
        per_device_train_batch_size=a.batch, per_device_eval_batch_size=1,
        gradient_accumulation_steps=a.accum, gradient_checkpointing=gpu, gradient_checkpointing_kwargs={"use_reentrant": False},
        lr_scheduler_type="cosine", warmup_steps=10, max_grad_norm=1.0,
        logging_steps=5, eval_strategy="steps" if valid else "no", eval_steps=a.eval_every,
        save_steps=a.eval_every, save_total_limit=3, bf16=bf16, fp16=gpu and not bf16,
        load_best_model_at_end=bool(valid) and a.steps < 0, metric_for_best_model="eval_loss",
        remove_unused_columns=False, report_to=[], seed=7)
    trainer = Trainer(model=model, args=args, train_dataset=train, eval_dataset=valid or None,
                      data_collator=collate(tok.pad_token_id))
    trainer.train(resume_from_checkpoint=get_last_checkpoint(a.out) if Path(a.out).is_dir() else None)
    final = Path(a.out) / "final"
    trainer.save_model(final)
    tok.save_pretrained(final)
    (final / "run.json").write_text(json.dumps({**vars(a), "log": trainer.state.log_history}, indent=1))
    print("saved", final, "best valid loss", trainer.state.best_metric)


if __name__ == "__main__":
    main()
