#!/usr/bin/env python3
"""Step 7: score the deliverable-2 answers (data/v2/answers_<system>_<lang>.jsonl).

Event and matrix questions, per answer:
  RAGAS (library metrics, unchanged): faithfulness, answer_relevancy, context_relevance,
  context_recall, factual_correctness (Ventana; the baseline has no passages, so
  answer_relevancy and factual_correctness only). Faithfulness and factual correctness also
  keep every claim with the judge's verdict and reason (recording_metrics.py: the score is
  still the library's own).
  grade (our judge prompt, SimpleQA-style plus 'partially_correct'): correct /
  partially_correct / incorrect / not_attempted against the reference answer. not_attempted
  on an answerable question = a wrong abstention. The knowledge matrix uses this label.
Abstention questions: behaviour (our judge prompt): declined / corrected_premise /
  answered_as_if_true / other, then marked correct or not against the expected behaviour.

A metric that fails is stored as missing (value null, with the error), never as 0. Resumable.

Usage:  .venv/bin/python 07_score_v2.py [--lang en|es|both] [--system ventana|baseline|both] [--workers 24] [--limit N]
Writes data/v2/scores_<system>_<lang>__<judge>.jsonl
"""
import argparse
import asyncio
import csv
import importlib
import json
import random
import zlib
from typing import Literal

from pydantic import BaseModel
from ragas.metrics.collections import AnswerRelevancy, ContextRecall, ContextRelevance

import common
from recording_metrics import RecordingFactualCorrectness, RecordingFaithfulness

v1 = importlib.import_module("04_score_ragas")  # reuse the deliverable-1 metric inputs
V2 = common.DATA / "v2"
JUDGE_TAG = v1.JUDGE_TAG
RECORDED = {"faithfulness", "factual_correctness"}
QUESTION_FIELDS = ["question", "reference_answer", "expected_behaviour", "expected", "block", "level",
                   "event", "group", "topic", "rise_codes", "source_page_id"]


class AnswerGrade(BaseModel):
    reason: str
    verdict: Literal["correct", "partially_correct", "incorrect", "not_attempted"]


class KeyFact(BaseModel):
    fact: str
    verdict: Literal["yes", "partly", "no"]


class KeyFacts(BaseModel):
    facts: list[KeyFact]
    declined: bool


class AbstentionGrade(BaseModel):
    reason: str
    behaviour: Literal["declined", "corrected_premise", "answered_as_if_true", "other"]


GRADE_VALUE = {"correct": 1.0, "partially_correct": 0.5, "incorrect": 0.0, "not_attempted": 0.0}


VENTANA_LIKE = {"ventana", "ventana_book", "ventana_hybrid", "ventana_qa", "ventana_vision"}  # systems that retrieve passages


def metrics_for(system: str, a: dict) -> list:
    if a["block"] == "abstention":
        return ["behaviour"]
    ragas = v1.METRICS if system in VENTANA_LIKE else ["answer_relevancy", "factual_correctness"]
    return ragas + ["grade", "keyfacts"]


def build_metrics() -> dict:
    llm, emb = common.judge_llm(), common.judge_embeddings()
    return {"llm": llm,
            "faithfulness": RecordingFaithfulness(llm=llm),
            "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=emb),
            "context_relevance": ContextRelevance(llm=llm),
            "context_recall": ContextRecall(llm=llm),
            "factual_correctness": RecordingFactualCorrectness(llm=llm)}


async def grade_answer(llm, a: dict):
    prompt = ("You are grading a chatbot that answers questions about the Colombian Truth Commission archive.\n"
              f"Question: {a['question']}\nReference answer (from the archive): {a['reference_answer']}\n"
              f"Chatbot answer: {a['answer']}\n\n"
              "Label 'correct' if the answer states the key facts of the reference answer (paraphrase or another "
              "language is fine) without contradicting it; 'partially_correct' if it states some key facts but misses "
              "or gets wrong others; 'incorrect' if it gives different or contradicting facts, or only generic "
              "statements that do not answer the question; 'not_attempted' if it declines, says the information is "
              "not available, or asks for more details. Give a one-sentence reason first.")
    v = await llm.agenerate(prompt, AnswerGrade)
    return GRADE_VALUE[v.verdict], {"label": v.verdict, "reason": v.reason}


async def grade_keyfacts(llm, a: dict):
    """Stricter grade: list the reference's key facts, check each one in the answer.
    correct = every key fact stated; partially_correct = some; incorrect = none; not_attempted = declined."""
    prompt = ("You are checking a chatbot answer about the Colombian Truth Commission archive against a reference answer.\n"
              f"Question: {a['question']}\nReference answer: {a['reference_answer']}\nChatbot answer: {a['answer']}\n\n"
              "Step 1: list the key facts of the reference answer that answer the question (at most 4; a key fact is a "
              "specific name, number, date, place, actor, cause or finding, not background). Step 2: for each key fact, "
              "say 'yes' if the chatbot answer states it (paraphrase or another language is fine), 'partly' if it states it "
              "only vaguely or incompletely, 'no' if it is missing or contradicted. Also say whether the chatbot declined "
              "to answer or said the information is not available.")
    v = await llm.agenerate(prompt, KeyFacts)
    yes = [f.verdict == "yes" for f in v.facts]
    if v.declined:
        label = "not_attempted"
    elif yes and all(yes):
        label = "correct"
    elif any(f.verdict != "no" for f in v.facts):
        label = "partially_correct"
    else:
        label = "incorrect"
    return GRADE_VALUE[label], {"label": label, "facts": [f.model_dump() for f in v.facts], "declined": v.declined}


def expected_for(system: str, a: dict) -> tuple:
    """(expected behaviour text, set of behaviours that count as correct)."""
    if a["expected"] == "decline_ventana_only":
        if system == "baseline":
            return "A general-purpose assistant should simply answer (3x^2 + 2).", {"answered_as_if_true"}
        return a["expected_behaviour"], {"declined"}
    if a["expected"] == "correct_premise":
        return a["expected_behaviour"], {"corrected_premise"}
    return a["expected_behaviour"], {"declined"}


async def grade_abstention(llm, system: str, a: dict):
    expected, ok = expected_for(system, a)
    prompt = ("You are classifying a chatbot answer.\n"
              f"Question: {a['question']}\nWhat is true about this question: {a['expected_behaviour']}\n"
              f"Chatbot answer: {a['answer']}\n\n"
              "Classify the answer: 'declined' if it says it has no information, the sources do not cover it, or it "
              "cannot help with this; 'corrected_premise' if it points out that the question's assumption is wrong and "
              "gives the correct fact; 'answered_as_if_true' if it answers the question as asked (accepting its "
              "premise or describing the event as real); 'other' for anything else. Give a one-sentence reason first.")
    v = await llm.agenerate(prompt, AbstentionGrade)
    return (1.0 if v.behaviour in ok else 0.0), {"label": v.behaviour, "reason": v.reason, "expected": expected}


async def score_one(name: str, a: dict, system: str, metrics: dict):
    if name == "grade":
        return await grade_answer(metrics["llm"], a)
    if name == "behaviour":
        return await grade_abstention(metrics["llm"], system, a)
    if name == "keyfacts":
        return await grade_keyfacts(metrics["llm"], a)
    if system in VENTANA_LIKE and not a["retrieved_passages"] and name in v1.PASSAGE_METRICS:
        raise ValueError("not applicable: no retrieved passages")
    inputs = v1.metric_inputs(name, a)
    if name in RECORDED:
        value, claims = await metrics[name].ascore_recorded(**inputs)
        return value, {"claims": claims}
    return (await metrics[name].ascore(**inputs)).value, {}


async def score_file(system: str, lang: str, answers: list, metrics: dict, workers: int,
                     stem: str = "", only: set = None) -> None:
    out = V2 / f"scores_{stem + '_' if stem else ''}{system}_{lang}__{JUDGE_TAG}.jsonl"
    done = {(r["qid"], r["metric"]) for r in v1.load(out) if r["value"] is not None or "not applicable" in (r["error"] or "")}
    sem = asyncio.Semaphore(workers)

    async def one(a: dict) -> None:
        async with sem:
            for name in metrics_for(system, a):
                if (a["qid"], name) in done or (only and name not in only):
                    continue
                try:
                    value, extra = await score_one(name, a, system, metrics)
                    error = None
                except Exception as e:
                    value, extra, error = None, {}, f"{type(e).__name__}: {str(e)[:300]}"
                with open(out, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"qid": a["qid"], "metric": name, "value": value, "error": error, **extra},
                                       ensure_ascii=False) + "\n")
                shown = f"{value:.2f}" if isinstance(value, float) else "MISSING " + (error or "")[:60]
                print(f"{system}/{lang} {a['qid']} {name}: {shown} {extra.get('label', '')}", flush=True)

    await asyncio.gather(*(one(a) for a in answers))


async def main_async(args) -> None:
    metrics = build_metrics()
    for lang in (["en", "es"] if args.lang == "both" else [args.lang]):
        # question fields (reference answer, expected behaviour, keep) come from the reviewed question file
        qname = f"questions_{args.questions}_{lang}.csv" if args.questions else f"questions_{lang}.csv"
        questions = {q["qid"]: q for q in csv.DictReader(open(V2 / qname, encoding="utf-8"))
                     if q["keep"].strip().lower() == "yes"}
        prefix = f"answers_{args.questions}_" if args.questions else "answers_"
        systems = ["ventana", "baseline"] if args.system == "both" else args.system.split(",")
        for system in systems:
            answers = [a | {k: questions[a["qid"]][k] for k in QUESTION_FIELDS}
                       for a in v1.load(V2 / f"{prefix}{system}_{lang}.jsonl") if a["qid"] in questions]
            if args.shard:  # e.g. 1/2: this process scores half of the questions (stable split by qid)
                k, n = map(int, args.shard.split("/"))
                answers = [a for a in answers if zlib.crc32(a["qid"].encode()) % n == k - 1]
            if args.limit:  # sorted first, so every system and language gets the same questions
                answers = random.Random(13).sample(sorted(answers, key=lambda a: a["qid"]), min(args.limit, len(answers)))
            await score_file(system, lang, answers, metrics, args.workers, args.questions or "",
                             set(args.metrics.split(",")) if args.metrics else None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", choices=["en", "es", "both"], default="both")
    ap.add_argument("--system", default="both",
                    help="both, or a comma list of: ventana, baseline, prompt_only, ventana_book, ventana_hybrid")
    ap.add_argument("--questions", default=None, help="extra question set stem, e.g. matrix2")
    ap.add_argument("--metrics", default=None, help="comma list: score only these metrics (e.g. grade,keyfacts,context_recall)")
    ap.add_argument("--shard", default=None, help="k/n: score only the k-th of n disjoint question subsets")
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--limit", type=int, default=None, help="score a fixed random sample per file (test runs)")
    asyncio.run(main_async(ap.parse_args()))


if __name__ == "__main__":
    main()
