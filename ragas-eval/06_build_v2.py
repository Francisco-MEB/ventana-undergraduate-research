#!/usr/bin/env python3
"""Step 6: build the v2 question set (deliverable 2) from v2/design.json.

For every question in v2/design.json (written by hand from the cited archive pages):
  1. reference answer: Qwen2.5-72B-Instruct (same model family as the judge, not Ventana's) answers the
     question from the cited source page(s) only, with the RAGAS paper's answer prompt
     ("Answer the question using the information from the given context."), plus two added lines:
     answer in English, and keep to 1-3 sentences of facts stated in the context.
  2. Spanish version: the same Qwen2.5-72B (temperature 0) translates question and reference into Colombian Spanish,
     keeping names, numbers and dates unchanged (the Belebele-style parallel design).
Abstention questions have no source page; their expected behaviour is written in design.json.
A question with `reference_override` (a reviewed correction, reason in `override_reason`) uses it instead.

Writes data/v2/questions_en.csv, data/v2/questions_es.csv (same columns as the deliverable-1 files plus
block / level / event / group / topic / rise_codes / expected / lang) and data/v2/source_pages.jsonl.
Resumable: model outputs are cached in data/v2/build_cache.json.

Usage:  .venv/bin/python 06_build_v2.py [--workers 8]
Cost: ~140 short calls through the OpenRouter key in rag-api/.env, well under $0.10.
"""
import argparse
import csv
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

import common

REF_MODEL = "qwen/qwen-2.5-72b-instruct"
TRANSLATE_MODEL = REF_MODEL  # gpt-4o-mini is only served by Azure under this key's ZDR setting, whose violence filter blocks some pages
OUT = common.DATA / "v2"
REF_PROMPT = ("Answer the question using the information from the given context.\n"
              "Answer in English, in one to three sentences, using only facts stated in the context.\n"
              "question: {question}\ncontext: {context}")
TRANSLATE_PROMPT = ("Translate this {what} into Colombian Spanish. Keep names, numbers and dates exactly as they are. "
                    "Reply with the translation only.\n\n{text}")
COLUMNS = ["qid", "keep", "notes", "kind", "category", "expected_behaviour", "question", "reference_answer",
           "source_type", "source_title", "source_page", "source_page_id",
           "block", "level", "event", "group", "topic", "rise_codes", "expected", "lang"]


def colombian_usage(text: str) -> str:
    """Post-edit of the translations: in Colombian Spanish the FARC and the AUC take the plural article
    ('las FARC-EP', 'las AUC'); the translator wrote 'la FARC-EP' / 'la AUC' twice."""
    for a, b in ((r"\b([Ll])a FARC\b", r"\1as FARC"), (r"\bdel AUC\b", "de las AUC"), (r"\bal AUC\b", "a las AUC"),
                 (r"\b([Ll])a AUC\b", r"\1as AUC")):
        text = re.sub(a, b, text)
    return text.replace("las FARC-EP disfrazó", "las FARC-EP disfrazaron")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    design = json.load(open(common.HERE / "v2" / "design.json", encoding="utf-8"))["questions"]
    need = {s for q in design for s in q["source_page_ids"]}
    pages = {p["ID"]: p for p in json.load(open(common.REPO / "rag-api" / "data" / "processed_data.json", encoding="utf-8"))
             if p["ID"] in need}
    missing = need - set(pages)
    if missing:
        raise SystemExit(f"source pages not in the archive: {sorted(missing)}")

    client = OpenAI(api_key=common._env("OPENAI_API_KEY"), base_url=common._env("OPENAI_BASE_URL", "") or None,
                    timeout=300, max_retries=4)
    cache_path = OUT / "build_cache.json"
    cache = json.load(open(cache_path, encoding="utf-8")) if cache_path.exists() else {}
    lock = threading.Lock()

    def call(key: str, model: str, prompt: str) -> str:
        if key in cache:
            return cache[key]
        r = client.chat.completions.create(model=model, temperature=0, messages=[{"role": "user", "content": prompt}])
        text = r.choices[0].message.content.strip()
        if key.startswith("es_"):
            text = colombian_usage(text)
        with lock:
            cache[key] = text
            json.dump(cache, open(cache_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return text

    def context(q: dict) -> str:
        return "\n\n".join(" ".join(pages[s]["Text"].split()) for s in q["source_page_ids"])

    def build(q: dict) -> dict:
        if q.get("reference_override"):  # reviewed correction (reason in design.json)
            o = q["reference_override"]
            exp = q.get("expected_behaviour", "")
            return {"en": (q["question"], o["en"], exp),
                    "es": (call(f"es_q:{q['qid']}", TRANSLATE_MODEL, TRANSLATE_PROMPT.format(what="question", text=q["question"])),
                           o["es"], "")}
        ref = ""
        if q["source_page_ids"]:
            ref = call(f"ref:{q['qid']}", REF_MODEL, REF_PROMPT.format(question=q["question"], context=context(q)))
        q_es = call(f"es_q:{q['qid']}", TRANSLATE_MODEL, TRANSLATE_PROMPT.format(what="question", text=q["question"]))
        ref_es = call(f"es_ref:{q['qid']}", TRANSLATE_MODEL, TRANSLATE_PROMPT.format(what="answer", text=ref)) if ref else ""
        exp = q.get("expected_behaviour", "")
        exp_es = call(f"es_exp:{q['qid']}", TRANSLATE_MODEL, TRANSLATE_PROMPT.format(what="note", text=exp)) if exp else ""
        return {"en": (q["question"], ref, exp), "es": (q_es, ref_es, exp_es)}

    with ThreadPoolExecutor(args.workers) as pool:
        built = list(pool.map(build, design))

    for lang in ("en", "es"):
        with open(OUT / f"questions_{lang}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            for q, b in zip(design, built):
                question, ref, exp = b[lang]
                src = [pages[s] for s in q["source_page_ids"]]
                w.writerow({
                    "qid": q["qid"], "keep": "yes", "notes": "", "kind": q["block"],
                    "category": q.get("kind") or q.get("topic") or q.get("level", ""),
                    "expected_behaviour": exp, "question": question, "reference_answer": ref,
                    "source_type": ";".join(p["Type"] for p in src), "source_title": ";".join(p["Title"] for p in src),
                    "source_page": ";".join(str(p["Page"]) for p in src), "source_page_id": ";".join(q["source_page_ids"]),
                    "block": q["block"], "level": q.get("level", ""), "event": q.get("event", ""),
                    "group": q.get("group", ""), "topic": q.get("topic", ""), "rise_codes": ";".join(q["rise_codes"]),
                    "expected": q["expected"], "lang": lang})
    with open(OUT / "source_pages.jsonl", "w", encoding="utf-8") as f:
        for p in pages.values():
            f.write(json.dumps({"page_id": p["ID"], "title": p["Title"], "page": str(p["Page"]), "type": p["Type"],
                                "link": p.get("Link", ""), "text": p["Text"]}, ensure_ascii=False) + "\n")
    print(f"wrote data/v2/questions_en.csv and questions_es.csv ({len(design)} questions each), "
          f"source_pages.jsonl ({len(pages)} pages)")


if __name__ == "__main__":
    main()
