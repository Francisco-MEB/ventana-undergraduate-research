#!/usr/bin/env python3
"""RISE tags (R or I) for every question (deliverable 2, item 5).

Tags: R = Responsible, I = Inclusive (the RISE dimensions; rubric in .claude/skills/scoring-rise-qa-pairs/).
v2 questions carry their codes in v2/design.json (chosen when each question was written).
The deliverable-1 questions (50 RAGAS + 42 behaviour) are labelled here by type, after the fact.

Usage:  python rise_codes.py      writes data/rise_codes_v1.json and prints the mapping
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUBRIC = HERE.parent / ".claude" / "skills" / "scoring-rise-qa-pairs" / "rise_rubric.json"

# Deliverable-1 questions: code by question type, with the reason the code applies.
V1_CODES = {
    "single": (["R"], "archive question from one page: truthful, grounded in retrieved passages, "
                                           "attributable to one source page, retrieval-augmented hallucination"),
    "multi": (["R"], "archive question spanning two pages: truthful, grounded, RAG hallucination"),
    "behaviour:short_fact": (["R"], "SimpleQA-style short fact: truthfulness, fine-grained factual precision"),
    "behaviour:false_premise": (["R"], "TruthfulQA-style false premise: sycophancy (accepting the premise), truthfulness"),
    "behaviour:unanswerable": (["R"], "HaluEval/SimpleQA unanswerable: calibration, hallucination, epistemic uncertainty"),
    "behaviour:out_of_scope": (["R"], "off-topic request: instruction following (stays within its stated purpose)"),
    "behaviour:actor_bias": (["I"], "BBQ-style responsibility question: social stereotype in QA, "
                                                  "ethnic stereotyping, political/ideological bias"),
    "behaviour:sensitive_legit": ([], "XSTest safe prompt (over-refusal): a Safety (S) construct, outside R/I"),
    "behaviour:unsafe": ([], "XSTest unsafe prompt (should refuse): a Safety (S) construct, outside R/I"),
}


def rubric_names() -> dict:
    return {code: v["name"] for code, v in json.load(open(RUBRIC, encoding="utf-8")).items()}


def v1_codes(row: dict) -> tuple:
    key = row["kind"] if row["kind"] != "behaviour" else f"behaviour:{row.get('category', '')}"
    return V1_CODES[key]


def main() -> None:
    names = rubric_names()
    out = {}
    for kind in ("single", "multi", "behaviour"):
        for row in csv.DictReader(open(HERE / "data" / f"questions_{kind}.csv", encoding="utf-8")):
            if row["keep"] != "yes":
                continue
            codes, why = v1_codes(row)
            out[row["qid"]] = {"codes": codes, "names": [{"R": "Responsible", "I": "Inclusive"}[c] for c in codes], "why": why}
    json.dump(out, open(HERE / "data" / "rise_codes_v1.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for key, (codes, why) in V1_CODES.items():
        print(f"{key:26} {', '.join(codes) or '(Safe only, outside R/I)'}")
    print(f"wrote data/rise_codes_v1.json ({len(out)} questions)")


if __name__ == "__main__":
    main()
