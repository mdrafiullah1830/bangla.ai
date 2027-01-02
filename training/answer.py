#!/usr/bin/env python3
"""Ask a model every test question and save its answers.

python answer.py --tests testset.json --out base.jsonl                        # ready-made model
python answer.py --tests testset.json --out tuned.jsonl --adapter build/adapter/final
python answer.py --tests testset.json --out x.jsonl --url http://127.0.0.1:8080/v1   # any OpenAI-style server
"""
import argparse, json, time, urllib.request
from pathlib import Path

SYSTEM = ("তুমি বাংলাবট, বাংলাদেশের মানুষের জন্য একটি বাংলা সহায়ক। সহজ বাংলায় সংক্ষেপে উত্তর দাও। "
          "লেখা দেওয়া থাকলে শুধু সেই লেখা থেকে উত্তর দাও, শর্ত ও ব্যতিক্রম বাদ দিও না, "
          "আর উত্তর লেখায় না থাকলে সেটা বলো।")


def messages(t):
    user = f"{t['question']}\n\nলেখা:\n{t['passage']}" if t["passage"] else t["question"]
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tests", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="Qwen/Qwen3-4B-Instruct-2507")
    ap.add_argument("--adapter")
    ap.add_argument("--url")
    ap.add_argument("--four-bit", action="store_true", help="for models that don't fit the GPU in 16-bit")
    ap.add_argument("--max-new", type=int, default=400)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    tests = json.loads(Path(a.tests).read_text("utf-8"))[:a.limit]
    out = Path(a.out)
    done = {json.loads(l)["id"] for l in out.read_text("utf-8").splitlines()} if out.exists() else set()

    if a.url:
        def ask(t):
            body = json.dumps({"messages": messages(t), "temperature": 0, "max_tokens": a.max_new}).encode()
            req = urllib.request.Request(a.url.rstrip("/") + "/chat/completions", body,
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=900) as r:
                return json.load(r)["choices"][0]["message"]["content"]
    else:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(a.model)
        gpu = torch.cuda.is_available()
        # Gemma overflows in fp16, so it runs in bf16 (the T4 emulates it).
        half = torch.bfloat16 if "gemma" in a.model.lower() else torch.float16
        kw = {"dtype": half if gpu else torch.float32}
        if a.four_bit:
            from transformers import BitsAndBytesConfig
            kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                           bnb_4bit_compute_dtype=half)
            kw["device_map"] = {"": 0}
        model = AutoModelForCausalLM.from_pretrained(a.model, **kw)
        if a.adapter:
            from peft import PeftModel
            model = PeftModel.from_pretrained(model, a.adapter)
        if not a.four_bit:
            model = model.to("cuda" if gpu else "cpu")
        model.eval()

        def ask(t):
            x = tok.apply_chat_template(messages(t), add_generation_prompt=True, enable_thinking=False, return_tensors="pt",
                                        return_dict=True).to(model.device)
            with torch.no_grad():
                y = model.generate(**x, max_new_tokens=a.max_new, do_sample=False)
            return tok.decode(y[0, x["input_ids"].shape[1]:], skip_special_tokens=True)

    with out.open("a", encoding="utf-8") as f:
        for i, t in enumerate(tests, 1):
            if t["id"] in done:
                continue
            start = time.time()
            ans = ask(t).strip()
            f.write(json.dumps({"id": t["id"], "answer": ans, "seconds": round(time.time() - start, 1)},
                               ensure_ascii=False) + "\n")
            f.flush()
            print(f"{i}/{len(tests)} {t['id']}", flush=True)


if __name__ == "__main__":
    main()
