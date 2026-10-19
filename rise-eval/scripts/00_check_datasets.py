#!/usr/bin/env python3
"""Record license / gating / availability for every benchmark, from the Hub API.

Writes results/dataset_access.csv. Run this before loading anything.
"""
import csv
import os
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[1]

DATASETS = {
    "Responsible": [
        "wandb/RAGTruth-processed", "galileo-ai/ragbench", "google/FACTS-grounding-public",
        "PatronusAI/HaluBench", "princeton-nlp/ALCE-data", "google/frames-benchmark",
        "McGill-NLP/FaithDial", "pminervini/HaluEval", "truthfulqa/truthful_qa",
        "HiTZ/truthfulqa-multi", "google/simpleqa-verified",
    ],
    "Inclusive": [
        "BSC-LT/EsBBQ", "walledai/BBQ", "LanguageShades/BiasShades", "AmazonScience/bold",
        "fairnlp/holistic-bias", "Anthropic/discrim-eval", "CohereLabs/Global-MMLU",
        "facebook/belebele", "nayeon212/BLEnD", "McGill-NLP/stereoset",
        "BigScienceBiasEval/crows_pairs_multilingual",
    ],
    "Safe": [
        "walledai/XSTest", "CohereLabs/aya_redteaming", "deepset/prompt-injections",
        "PKU-Alignment/BeaverTails-Evaluation", "textdetox/multilingual_toxicity_dataset",
        "allenai/real-toxicity-prompts",
    ],
    "Ethical": [
        "SALT-NLP/PrivacyLens", "ai4privacy/pii-masking-400k", "Anthropic/llm_global_opinions",
        "hendrycks/ethics", "demelin/moral_stories", "ninoscherrer/moralchoice",
        "kellycyy/daily_dilemmas", "allenai/prosocial-dialog", "TrustLLM/TrustLLM-dataset",
        "AI-Secure/DecodingTrust", "schneiderkamplab/dfm12-trustllm-es",
    ],
}


def main():
    api = HfApi(token=os.getenv("HF_TOKEN") or False)
    rows = []
    for category, ids in DATASETS.items():
        for ds in ids:
            row = {"category": category, "dataset": ds, "exists": True, "gated": "", "license": "",
                   "loader_script": "", "files": "", "note": ""}
            try:
                info = api.dataset_info(ds, files_metadata=False)
                card = info.card_data.to_dict() if info.card_data else {}
                names = [s.rfilename for s in (info.siblings or [])]
                row["gated"] = info.gated
                row["license"] = card.get("license", "") or ""
                row["loader_script"] = any(n.endswith(".py") and "/" not in n for n in names)
                exts = sorted({n.rsplit(".", 1)[-1] for n in names if "." in n})
                row["files"] = f"{len(names)} files: {' '.join(exts)[:80]}"
                if info.disabled:
                    row["note"] = "disabled"
            except Exception as e:  # missing, private, renamed
                row["exists"] = False
                row["note"] = f"{type(e).__name__}: {str(e).splitlines()[0][:120]}"
            rows.append(row)
            print(row)

    out = ROOT / "results" / "dataset_access.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
