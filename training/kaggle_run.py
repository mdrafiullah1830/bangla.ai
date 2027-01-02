"""Runs on a Kaggle T4 x2 notebook: trial, two fine-tunes, answers, scores.

The private dataset holds this folder's scripts, train.jsonl, valid.jsonl and testset.json.
"""
import os, shutil, socket, subprocess, sys
from pathlib import Path

SRC = next(Path("/kaggle/input").rglob("train_qlora.py")).parent
OUT = Path("/kaggle/working")
PY = sys.executable
MODEL = ("--model", "google/gemma-4-E4B-it")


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
run(PY, SRC / "train_qlora.py", *MODEL, "--data", SRC, "--out", "/tmp/trial", "--steps", "2", "--eval-rows", "2")
# Two learning rates, one per GPU. Pick by validation loss, not by the test questions.
TESTS = SRC / "testset.json"
RUNS = {"a": ("0", "5e-5"), "b": ("1", "2.5e-5")}


def both(make):
    jobs = [run(*make(name, lr), gpu=gpu, wait=False) for name, (gpu, lr) in RUNS.items()]
    if any([j.wait() for j in jobs]):
        raise SystemExit("failed")


both(lambda n, lr: (PY, SRC / "train_qlora.py", *MODEL, "--data", SRC, "--out", f"/tmp/{n}", "--lr", lr,
                    "--epochs", "3", "--eval-every", "14"))
for n in RUNS:
    shutil.copytree(f"/tmp/{n}/final", OUT / f"adapter-{n}")
both(lambda n, lr: (PY, SRC / "answer.py", *MODEL, "--four-bit", "--tests", TESTS, "--out", OUT / f"tuned-{n}.jsonl",
                    "--adapter", OUT / f"adapter-{n}"))
base = SRC / "base.jsonl"  # answers of the ready-made model, saved by an earlier run
if not base.exists():
    base = OUT / "base.jsonl"
    run(PY, SRC / "answer.py", *MODEL, "--four-bit", "--tests", TESTS, "--out", base)
run(PY, SRC / "score.py", "--tests", TESTS, base, *(OUT / f"tuned-{n}.jsonl" for n in RUNS))
# Answers also go to the log, which can be read without downloading files.
for n, path in {"base": base, **{n: OUT / f"tuned-{n}.jsonl" for n in RUNS}}.items():
    for line in path.read_text("utf-8").splitlines():
        print(f"@@{n}\t{line}")
