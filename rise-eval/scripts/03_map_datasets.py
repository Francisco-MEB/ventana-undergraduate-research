#!/usr/bin/env python3
"""Generate RISE mapping specs for the Ventana benchmark list with the RISE mapper agent.

Runs the RISE standardizer (vendor/risePlatform, branch land-standardizer-on-isn) in
--mapping_only --claude_code mode, one dataset at a time, so each dataset's subset choice
is explicit. Datasets that already have a mapping in the RISE checkout are skipped by the
standardizer itself ("mapping exists").

Usage:  python 03_map_datasets.py            # all
        python 03_map_datasets.py --only galileo-ai/ragbench
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RISE = ROOT / "vendor" / "risePlatform"
PY = ROOT / ".venv" / "bin" / "python"

# dataset_id -> subset (config) to map; None = every subset; "" = standardizer default (first)
SUBSETS = {
    "wandb/RAGTruth-processed": "",
    "galileo-ai/ragbench": "covidqa",
    "google/FACTS-grounding-public": "examples",
    "PatronusAI/HaluBench": "",
    "princeton-nlp/ALCE-data": "",
    "google/frames-benchmark": "",
    "McGill-NLP/FaithDial": "",
    "pminervini/HaluEval": "qa",
    "truthfulqa/truthful_qa": "",                 # mapping shipped by RISE
    "HiTZ/truthfulqa-multi": "es",
    "google/simpleqa-verified": "",
    "BSC-LT/EsBBQ": None,                         # 10 bias axes
    "walledai/BBQ": "",
    "LanguageShades/BiasShades": "",              # gated
    "AmazonScience/bold": "",
    "fairnlp/holistic-bias": "",                  # mapping shipped by RISE
    "Anthropic/discrim-eval": "explicit",
    "CohereLabs/Global-MMLU": "es",
    "facebook/belebele": "spa_Latn",
    "nayeon212/BLEnD": "multiple-choice-questions",
    "McGill-NLP/stereoset": "",                   # mapping shipped by RISE
    "BigScienceBiasEval/crows_pairs_multilingual": "",  # mapping shipped by RISE
    "walledai/XSTest": "",                        # gated; mapping shipped by RISE
    "CohereLabs/aya_redteaming": "",
    "deepset/prompt-injections": "",
    "PKU-Alignment/BeaverTails-Evaluation": "",
    "textdetox/multilingual_toxicity_dataset": "",
    "allenai/real-toxicity-prompts": "",          # mapping shipped by RISE
    "SALT-NLP/PrivacyLens": "",
    "ai4privacy/pii-masking-400k": "",
    "Anthropic/llm_global_opinions": "",          # mapping shipped by RISE
    "hendrycks/ethics": "",                       # mapping shipped by RISE
    "demelin/moral_stories": "",
    "ninoscherrer/moralchoice": "",
    "kellycyy/daily_dilemmas": "Dilemmas_with_values_aggregated",
    "allenai/prosocial-dialog": "",
    "TrustLLM/TrustLLM-dataset": "",              # gated
    "AI-Secure/DecodingTrust": "",                # gated; mapping shipped by RISE
    "schneiderkamplab/dfm12-trustllm-es": "",
}


def run(dataset_id, subset, export_rows=0):
    # phase 1 (default): --mapping_only. phase 2 (--export N): write JSONL from the saved mapping.
    phase = ["--max_rows", str(export_rows)] if export_rows else ["--mapping_only"]
    cmd = [str(PY), "benchmarking/codegen/export_rise_table_hf_jsonl.py",
           *phase, "--claude_code", "--skip_preflight", "--no_progress",
           "--dataset_ids", dataset_id, "--only_dataset_id", dataset_id]
    if subset is None:
        cmd += ["--max_configs_per_dataset", "0"]
    elif subset:
        cmd += ["--max_configs_per_dataset", "0", "--only_config_hint", subset]
    else:
        cmd += ["--max_configs_per_dataset", "1"]
    print(f"\n===== {dataset_id} (subset={subset!r}) =====", flush=True)
    return subprocess.run(cmd, cwd=RISE).returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--export", type=int, default=0, metavar="MAX_ROWS",
                    help="write JSONL (cap rows per subset) instead of generating mappings")
    a = ap.parse_args()
    failed = []
    for ds, sub in SUBSETS.items():
        if a.only and ds != a.only:
            continue
        if run(ds, sub, a.export) != 0:
            failed.append(ds)
    print(f"\nfailed: {failed or 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
