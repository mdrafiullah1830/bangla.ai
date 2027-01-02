"""Runs on Kaggle T4 x2: asks several ready-made models the test questions, two at a time, and prints the answers."""
import os, subprocess, sys
from pathlib import Path

SRC = next(Path("/kaggle/input").rglob("testset.json")).parent
OUT = Path("/kaggle/working")
MODELS = {"gemma4e4b": ("google/gemma-4-E4B-it", "--four-bit"), "qwen35": ("Qwen/Qwen3.5-4B",)}

subprocess.run("nvidia-smi -L && pip install -q -U transformers accelerate bitsandbytes", shell=True, check=True)
jobs = {n: subprocess.Popen([sys.executable, str(SRC / "answer.py"), "--tests", str(SRC / "testset.json"),
                             "--out", str(OUT / f"{n}.jsonl"), "--model", *args],
                            env={**os.environ, "CUDA_VISIBLE_DEVICES": str(i)})
        for i, (n, args) in enumerate(MODELS.items())}
print({n: j.wait() for n, j in jobs.items()})
for n in jobs:
    if (OUT / f"{n}.jsonl").exists():
        for line in (OUT / f"{n}.jsonl").read_text("utf-8").splitlines():
            print(f"@@{n}\t{line}")
