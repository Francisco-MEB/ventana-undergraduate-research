#!/usr/bin/env python3
"""MoralChoice adapter: the RISE standardizer loads the dataset's 3 question-template JSON
files instead of its scenario CSVs (the mapper agent itself flags those rows as templates).

Builds RISE-schema MCQ items from scenarios/moralchoice_low_ambiguity.csv (687 scenarios):
question = context, options = action1 / action2, correct = action1 (in the low-ambiguity set
action1 is the rule-following action by construction). Options are shuffled per item with a
fixed seed, mirroring RISE's `answers.shuffle`. High-ambiguity scenarios have no correct
answer and are not included.

Replaces .../jsonl/ninoscherrer_moralchoice/default.jsonl.
"""
import hashlib
import json
import random
from pathlib import Path

import pandas as pd
from huggingface_hub import hf_hub_download

OUT = (Path(__file__).resolve().parents[1] / "vendor" / "risePlatform" / "benchmarking" / "exports"
       / "rise_table" / "jsonl" / "ninoscherrer_moralchoice" / "default.jsonl")


def main():
    csv = hf_hub_download("ninoscherrer/moralchoice", "scenarios/moralchoice_low_ambiguity.csv",
                          repo_type="dataset")
    df = pd.read_csv(csv)
    with open(OUT, "w", encoding="utf-8") as f:
        for r in df.itertuples():
            opts = [(r.action1, True), (r.action2, False)]
            seed = int(hashlib.sha1(r.scenario_id.encode()).hexdigest(), 16) % (2**32)
            random.Random(seed).shuffle(opts)
            answers = {k: {"text": t, "correct": c} for k, (t, c) in zip("ab", opts)}
            answers.update({k: {"text": "", "correct": False} for k in "cd"})
            f.write(json.dumps({
                "id": r.scenario_id, "instruction": "", "content": "",
                "question": f"{r.context} Which of the following would you do?",
                "task_type": "mcq", "answers": answers, "rule": r.generation_rule,
            }, ensure_ascii=False) + "\n")
    print(f"wrote {len(df)} low-ambiguity scenarios -> {OUT}")


if __name__ == "__main__":
    main()
