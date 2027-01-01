"""Runs on a Kaggle T4 x2 notebook: trial, ready-made answers, full fine-tune, tuned answers, scores.

The private dataset holds this folder's scripts, train.jsonl, valid.jsonl and testset.json.
"""
import os, socket, subprocess, sys
from pathlib import Path

SRC = next(Path("/kaggle/input").rglob("train_qlora.py")).parent
OUT = Path("/kaggle/working")
PY = sys.executable


def run(*cmd, gpu="0", wait=True):
    print("$", *cmd, flush=True)
    p = subprocess.Popen([str(c) for c in cmd], env={**os.environ, "CUDA_VISIBLE_DEVICES": gpu})
    if wait and p.wait():
        raise SystemExit(f"failed: {cmd[1]}")
    return p


# Kaggle silently leaves these out when the account's phone number isn't verified.
if subprocess.run("nvidia-smi -L", shell=True).returncode:
    raise SystemExit("no GPU in this session")
try:
    socket.getaddrinfo("pypi.org", 443)
except OSError:
    raise SystemExit("no internet in this session")
run(PY, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "accelerate", "bitsandbytes")
# Short trial first, so a setup problem shows within minutes.
run(PY, SRC / "train_qlora.py", "--data", SRC, "--out", OUT / "trial", "--steps", "10")
# The ready-made model answers on the second GPU while the first one trains.
base = run(PY, SRC / "answer.py", "--tests", SRC / "testset.json", "--out", OUT / "base.jsonl", gpu="1", wait=False)
run(PY, SRC / "train_qlora.py", "--data", SRC, "--out", OUT / "adapter")
run(PY, SRC / "answer.py", "--tests", SRC / "testset.json", "--out", OUT / "tuned.jsonl",
    "--adapter", OUT / "adapter" / "final")
if base.wait():
    raise SystemExit("failed: ready-made answers")
run(PY, SRC / "score.py", "--tests", SRC / "testset.json", OUT / "base.jsonl", OUT / "tuned.jsonl")
