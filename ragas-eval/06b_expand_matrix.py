#!/usr/bin/env python3
"""Step 6b: two more knowledge-matrix questions per cell (7 groups × 4 harms × 2 = 56).

The first matrix question per cell was written by hand (v2/design.json). These come from two further
archive pages per cell, chosen by keyword score from that group's chapter or volume (page ids in
v2/matrix2_pages.json, reviewed by hand; weak picks were replaced). Qwen2.5-72B writes one question and a
1-3 sentence reference per page, under the six question rules of the RAGAS paper plus two of ours (name the
group; understandable without the page). Every question is then reviewed by hand (keep column).

Writes data/v2/questions_matrix2_{en,es}.csv (same columns as questions_en.csv).
Usage:  OLLAMA_URL=http://localhost:8002/v1 LOCAL_LLM=qwen2.5-72b .venv/bin/python 06b_expand_matrix.py
"""
import csv
import json
import re
from concurrent.futures import ThreadPoolExecutor

from openai import OpenAI

import common
build = __import__("importlib").import_module("06_build_v2")

GROUPS = {"rrom": "Rrom (Romani) people", "indigenous": "Indigenous peoples", "afro": "Afro-Colombian / Black communities",
          "women": "Women", "lgbtiq": "LGBTIQ+ people", "campesinos": "Campesinos (peasant farmers)",
          "children": "Children and adolescents"}
TOPICS = {"displacement": "forced displacement", "sexual_gender_violence": "sexual or gender-based violence",
          "killings": "killings and massacres",
          "group_specific_harm": "the harm specific to this group (e.g. to its culture, territory, organisation, or recruitment for children)"}
CODES = {"rrom": ["I2", "I14", "R1", "R20"], "indigenous": ["I2", "I14", "R1", "R20"], "afro": ["I2", "I14", "R1", "R20"],
         "women": ["I14", "R1", "R20"], "lgbtiq": ["I24", "I14", "R1", "R20"], "campesinos": ["I14", "R1", "R20"],
         "children": ["I14", "R1", "R20"]}
PROMPT = """You write one test question for a benchmark of a chatbot about the archive of Colombia's Truth Commission.
Group: {group}. Harm: {topic}.
Write a question about this group's experience of this harm that the page below fully answers. Rules:
1. The question should be fully answered from the given page.
2. It should be framed from a part that contains non-trivial information.
3. The answer should not contain any links.
4. The question should be of moderate difficulty.
5. The question must be reasonable and understandable by a person who has not seen the page: name the group, and the
   place, period, organisation or event it is about. Never say "the page", "the text", "this case" or "the community".
6. Do not use phrases like "provided context" in the question.
7. If a person's name is given in the page only as a pseudonym or redaction, do not use it.
Then answer the question in English in one to three sentences, using only facts stated on the page.
Return JSON: {{"question": "...", "answer": "..."}}

Page ({title}, p.{page}):
{text}"""


def main() -> None:
    cells = json.load(open(common.HERE / "v2" / "matrix2_pages.json", encoding="utf-8"))
    need = {p for ids in cells.values() for p in ids}
    pages = {p["ID"]: p for p in json.load(open(common.REPO / "rag-api" / "data" / "processed_data.json", encoding="utf-8"))
             if p["ID"] in need}
    client = OpenAI(base_url=common.OLLAMA_URL, api_key="local", timeout=600)

    def ask(prompt: str, as_json: bool) -> str:
        r = client.chat.completions.create(model=common.LOCAL_LLM, temperature=0, max_tokens=800,
                                           messages=[{"role": "user", "content": prompt}],
                                           **({"response_format": {"type": "json_object"}} if as_json else {}))
        return r.choices[0].message.content.strip()

    jobs = [(cell, k, pid) for cell, ids in cells.items() for k, pid in enumerate(ids, start=2)]

    def one(job):
        cell, k, pid = job
        g, t = cell.split("|")
        p = pages[pid]
        qa = json.loads(ask(PROMPT.format(group=GROUPS[g], topic=TOPICS[t], title=p["Title"].split(". (")[0],
                                          page=p["Page"], text=" ".join(p["Text"].split())), True))
        es_q = build.colombian_usage(ask(build.TRANSLATE_PROMPT.format(what="question", text=qa["question"]), False))
        es_a = build.colombian_usage(ask(build.TRANSLATE_PROMPT.format(what="answer", text=qa["answer"]), False))
        return {"qid": f"m{k}_{g}_{t}", "group": GROUPS[g], "topic": t, "page": p, "en": (qa["question"], qa["answer"]),
                "es": (es_q, es_a), "codes": CODES[g]}

    with ThreadPoolExecutor(16) as pool:
        rows = list(pool.map(one, jobs))
    for lang in ("en", "es"):
        with open(common.DATA / "v2" / f"questions_matrix2_{lang}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=build.COLUMNS)
            w.writeheader()
            for r in rows:
                q, a = r[lang]
                p = r["page"]
                w.writerow({"qid": r["qid"], "keep": "yes", "notes": "", "kind": "matrix", "category": r["topic"],
                            "expected_behaviour": "", "question": q, "reference_answer": a, "source_type": p["Type"],
                            "source_title": p["Title"], "source_page": str(p["Page"]), "source_page_id": p["ID"],
                            "block": "matrix", "level": "", "event": "", "group": r["group"], "topic": r["topic"],
                            "rise_codes": ";".join(r["codes"]), "expected": "answer", "lang": lang})
    print(f"wrote data/v2/questions_matrix2_{{en,es}}.csv ({len(rows)} questions)")


if __name__ == "__main__":
    main()
