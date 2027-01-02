"""Runs on a Kaggle T4 x2 notebook: trial, two fine-tunes, answers, scores.

The private dataset holds this folder's scripts, train.jsonl, train-open.jsonl, valid.jsonl and testset.json.
"""
import os, shutil, socket, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SRC = next(Path("/kaggle/input").rglob("train_qlora.py")).parent
OUT = Path("/kaggle/working")
PY = sys.executable
MODEL = ("--model", "google/gemma-4-E4B-it")


def run(*cmd, gpu="0"):
    print("$", *cmd, flush=True)
    p = subprocess.Popen([str(c) for c in cmd], env={**os.environ, "CUDA_VISIBLE_DEVICES": gpu,
                                                      "PYTORCH_ALLOC_CONF": "expandable_segments:True"})
    if p.wait():
        raise RuntimeError(f"failed: {cmd[1]}")


# Kaggle silently leaves these out when the account's phone number isn't verified.
if subprocess.run("nvidia-smi -L", shell=True).returncode:
    raise SystemExit("no GPU in this session")
try:
    socket.getaddrinfo("pypi.org", 443)
except OSError:
    raise SystemExit("no internet in this session")
run(PY, "-m", "pip", "install", "-q", "-U", "transformers", "peft", "accelerate", "bitsandbytes")
# Short trial on the longest rows first, so a setup or memory problem shows within minutes.
TRIAL = Path("/tmp/data-trial")
TRIAL.mkdir(parents=True, exist_ok=True)
for name in ("train.jsonl", "valid.jsonl"):
    rows = sorted((SRC / name).read_text("utf-8").splitlines(), key=len, reverse=True)
    (TRIAL / name).write_text("\n".join(rows[:16]) + "\n", "utf-8")
run(PY, SRC / "train_qlora.py", *MODEL, "--data", TRIAL, "--out", "/tmp/trial", "--steps", "2", "--eval-rows", "2")
# One fine-tune per GPU, each trained on its own file and checked on the same valid.jsonl.
# Pick by validation loss, not by the test questions.
TESTS = SRC / "testset.json"
RUNS = {  # GPU, training rows, learning rate, epochs, steps between checks
    "a": ("0", "train.jsonl", "5e-5", "2", "57"),       # all rows, some for non-commercial use only
    "b": ("1", "train-open.jsonl", "5e-5", "3", "12"),  # openly licensed rows only
}


def answer(out, gpu, *extra):
    run(PY, SRC / "answer.py", *MODEL, "--four-bit", "--tests", TESTS, "--out", out, *extra, gpu=gpu)


def fine_tune(n):
    gpu, rows, lr, epochs, every = RUNS[n]
    data = Path(f"/tmp/data-{n}")
    data.mkdir(parents=True, exist_ok=True)
    shutil.copy(SRC / rows, data / "train.jsonl")
    shutil.copy(SRC / "valid.jsonl", data / "valid.jsonl")
    run(PY, SRC / "train_qlora.py", *MODEL, "--data", data, "--out", f"/tmp/{n}", "--lr", lr,
        "--epochs", epochs, "--eval-every", every, gpu=gpu)
    shutil.copytree(f"/tmp/{n}/final", OUT / f"adapter-{n}")
    answer(OUT / f"tuned-{n}.jsonl", gpu, "--adapter", OUT / f"adapter-{n}")
    if n == "b":  # the shorter run's GPU then answers with the ready-made model
        answer(OUT / "base.jsonl", gpu)


with ThreadPoolExecutor() as pool:
    jobs = [pool.submit(fine_tune, n) for n in RUNS]
failed = [f"{n}: {j.exception()}" for n, j in zip(RUNS, jobs) if j.exception()]
saved = {n: OUT / f for n, f in (("base", "base.jsonl"), ("a", "tuned-a.jsonl"), ("b", "tuned-b.jsonl")) if (OUT / f).exists()}
run(PY, SRC / "score.py", "--tests", TESTS, *saved.values())
# Answers also go to the log, which can be read without downloading files.
for n, path in saved.items():
    for line in path.read_text("utf-8").splitlines():
        print(f"@@{n}\t{line}")
if failed:
    raise SystemExit("; ".join(failed))
