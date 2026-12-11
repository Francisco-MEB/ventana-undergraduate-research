"""Deliverable 3 tables: answers + judge scores -> data/d3/judged.jsonl, data/d3/tables.json, data/d3/summary_d3.md.

Systems: ventana (today's Ventana, page-text index), ventana_qa (paper-style Q-A index), ventana_vision (Q-A index +
figure index + figure image shown to the model), baseline (gpt-4o-mini, no archive).
Question sets: d3 (344 held-out questions: 169 text, 175 figure; EN + ES) and the 70 Deliverable-2 questions
(independent check: questions not written by the Q-A generator).
For each (qid, metric) the last non-empty judge value wins (scoring is resumable and retries failures).
Run:  .venv/bin/python d3/15_tables.py
"""
import collections
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V2, D3 = ROOT / "data" / "v2", ROOT / "data" / "d3"
JUDGE = "qwen2.5-72b"
SYSTEMS = ["ventana", "ventana_qa", "ventana_vision", "baseline"]
NAMES = {"ventana": "Ventana today", "ventana_qa": "Ventana + Q-A index", "ventana_vision": "Ventana + Q-A + pictures",
         "baseline": "Base model"}
RAGAS = ["faithfulness", "answer_relevancy", "context_relevance", "context_recall", "factual_correctness"]
LANGS = ["en", "es"]


def load(p: Path) -> list:
    return [json.loads(x) for x in open(p, encoding="utf-8")] if p.exists() else []


def fc_recall(claims: list):
    """Same as 09_v2_tables.fc_recall: RAGAS FactualCorrectness mode="recall" from the recorded claim verdicts."""
    a = [c["supported"] for c in claims if c.get("direction") == "answer_claim_vs_reference"]
    b = [c["supported"] for c in claims if c.get("direction") == "reference_claim_vs_answer"]
    if not a and not b:
        return None
    tp, fn = sum(a), len(b) - sum(b)
    return round(tp / (tp + fn + 1e-8), 2)


def scores(stem: str, system: str, lang: str) -> dict:
    out = collections.defaultdict(dict)
    for r in load(V2 / f"scores_{stem + '_' if stem else ''}{system}_{lang}__{JUDGE}.jsonl"):
        if r.get("value") is not None:
            out[r["qid"]][r["metric"]] = r
    return out


def build(stem: str) -> list:
    vague = set(json.load(open(D3 / "text_vague.json"))["qids"]) if stem == "d3" else set()
    overlap = {r["qid"]: r for r in load(D3 / "overlap.jsonl")} if stem == "d3" else {}
    rows = []
    for system in SYSTEMS:
        for lang in LANGS:
            qfile = V2 / (f"questions_{stem}_{lang}.csv" if stem else f"questions_{lang}.csv")
            keep = {q["qid"] for q in csv.DictReader(open(qfile, encoding="utf-8")) if q["keep"].strip().lower() == "yes"}
            sc = scores(stem, system, lang)
            for a in load(V2 / f"answers_{stem + '_' if stem else ''}{system}_{lang}.jsonl"):
                if a["qid"] not in keep:
                    continue
                s = sc.get(a["qid"], {})
                g = s.get("grade", {})
                row = {"set": stem or "d2", "system": system, "lang": lang, "qid": a["qid"],
                       "type": ("text" if a["qid"].startswith("t_") else a.get("category")) if stem else a.get("block"),
                       "question": a["question"], "reference_answer": a["reference_answer"], "answer": a["answer"],
                       "figure_id": a.get("figure_id", ""), "book": a.get("book", ""), "page": a.get("pdf_page", ""),
                       "grade": g.get("label"), "grade_value": g.get("value"), "grade_reason": g.get("reason"),
                       "keyfacts": s.get("keyfacts", {}).get("value"),
                       "behaviour": s.get("behaviour", {}).get("label"),
                       "scores": {m: s[m]["value"] for m in RAGAS if m in s},
                       "source_page_found": (a.get("source_pages_found") or 0) > 0,
                       "figure_found": a.get("figure_found"),
                       "retrieved": [{"title": p.get("title"), "page": p.get("page")} for p in (a.get("retrieved_passages") or [])][:8],
                       "vague_question": a["qid"] in vague,
                       "overlap_top_sim": overlap.get(a["qid"], {}).get("top_sim"),
                       "overlap_same_source": overlap.get(a["qid"], {}).get("top_same_source")}
                if "factual_correctness" in s:
                    row["scores"]["factual_correctness_recall"] = fc_recall(s["factual_correctness"].get("claims") or [])
                rows.append(row)
    return rows


def ragas_sample() -> set:
    """The questions the RAGAS pass scored: 07_score_v2.py --shard k/4 --limit 15 (sorted by qid, seed 13) -> 60 questions,
    the same for every chatbot and language. RAGAS averages use only these, so all chatbots are compared on the same 60."""
    import random
    import zlib
    qids = sorted(q["qid"] for q in csv.DictReader(open(V2 / "questions_d3_en.csv", encoding="utf-8")) if q["keep"].strip().lower() == "yes")
    out = set()
    for k in range(1, 5):
        shard = [q for q in qids if zlib.crc32(q.encode()) % 4 == k - 1]
        out |= set(random.Random(13).sample(shard, min(15, len(shard))))
    return out


def mean(xs):
    xs = [x for x in xs if x is not None and x == x]
    return round(sum(xs) / len(xs), 2) if xs else None


def grade_counts(rs):
    c = collections.Counter(r["grade"] for r in rs)
    return {"n": len(rs), "graded": sum(c[k] for k in ("correct", "partially_correct", "incorrect")),
            "correct": c["correct"], "partly": c["partially_correct"], "wrong": c["incorrect"], "declined": c["not_attempted"],
            "score": mean([r["grade_value"] for r in rs])}


def main() -> None:
    d3, d2 = build("d3"), [r for r in build("") if r["system"] in ("ventana", "ventana_qa", "ventana_vision", "baseline")]
    with open(D3 / "judged.jsonl", "w", encoding="utf-8") as f:
        for r in d3 + d2:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    T = {}

    def sel(rows, **kw):
        return [r for r in rows if all((r[k] in v) if isinstance(v, (set, list, tuple)) else r[k] == v for k, v in kw.items())]

    T["grades"] = {f"{s}|{l}|{part}": grade_counts(sel(d3, system=s, lang=l, **({"type": "text"} if part == "text" else {"type": {"photo", "chart", "map", "table"}})))
                   for s in SYSTEMS for l in LANGS for part in ("text", "figure")}
    T["by_figure_type"] = {f"{s}|{l}|{t}": grade_counts(sel(d3, system=s, lang=l, type=t))
                           for s in SYSTEMS for l in LANGS for t in ("chart", "map", "table", "photo")}
    SAMPLE = ragas_sample()
    T["ragas_sample"] = sorted(SAMPLE)
    T["ragas"] = {f"{s}|{l}|{part}": {m: mean([r["scores"].get(m) for r in sel(d3, system=s, lang=l, **({"type": "text"} if part == "text" else {"type": {"photo", "chart", "map", "table"}})) if r["qid"] in SAMPLE])
                                      for m in RAGAS + ["factual_correctness_recall"]}
                  for s in SYSTEMS for l in LANGS for part in ("text", "figure", "all")} if False else {
        f"{s}|{l}": {m: mean([r["scores"].get(m) for r in sel(d3, system=s, lang=l) if r["qid"] in SAMPLE]) for m in ["faithfulness", "answer_relevancy", "factual_correctness", "factual_correctness_recall"]}
        for s in SYSTEMS for l in LANGS}
    T["ragas_n"] = {f"{s}|{l}": sum(1 for r in sel(d3, system=s, lang=l) if r["qid"] in SAMPLE and "faithfulness" in r["scores"]) for s in SYSTEMS for l in LANGS}
    T["ragas_sample_types"] = dict(collections.Counter("text" if q.startswith("t_") else "figure" for q in SAMPLE))
    T["keyfacts"] = {f"{s}|{l}|{part}": mean([r["keyfacts"] for r in sel(d3, system=s, lang=l, **({"type": "text"} if part == "text" else {"type": {"photo", "chart", "map", "table"}}))])
                     for s in SYSTEMS for l in LANGS for part in ("text", "figure")}
    T["retrieval"] = {f"{s}|{l}": {"text_source_page_found": sum(r["source_page_found"] for r in sel(d3, system=s, lang=l, type="text")),
                                   "figure_found": sum(bool(r["figure_found"]) for r in sel(d3, system=s, lang=l, type={"photo", "chart", "map", "table"})),
                                   "n_text": len(sel(d3, system=s, lang=l, type="text")),
                                   "n_figure": len(sel(d3, system=s, lang=l, type={"photo", "chart", "map", "table"}))}
                      for s in ("ventana", "ventana_qa", "ventana_vision") for l in LANGS}
    T["found_vs_grade"] = {f"{s}|{part}|{found}": grade_counts([r for r in sel(d3, system=s, **({"type": "text"} if part == "text" else {"type": {"photo", "chart", "map", "table"}}))
                                                               if (r["source_page_found"] if part == "text" else bool(r["figure_found"])) == found])
                           for s in ("ventana", "ventana_qa", "ventana_vision") for part in ("text", "figure") for found in (True, False)}
    bands = [(0.0, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
    T["overlap"] = {f"{s}|{lo}-{hi}": grade_counts([r for r in sel(d3, system=s) if r["overlap_top_sim"] is not None and lo <= r["overlap_top_sim"] < hi])
                    for s in SYSTEMS for lo, hi in bands}
    T["overlap_same_source"] = {f"{s}|{v}": grade_counts([r for r in sel(d3, system=s) if r["overlap_same_source"] == v])
                                for s in SYSTEMS for v in (True, False)}
    T["vague"] = {f"{s}|{v}": grade_counts(sel(d3, system=s, type="text", vague_question=v)) for s in SYSTEMS for v in (True, False)}
    T["d2_check"] = {f"{s}|{l}": grade_counts([r for r in sel(d2, system=s, lang=l) if r["type"] != "abstention"]) for s in SYSTEMS for l in LANGS}
    T["d2_check_abstention"] = {f"{s}|{l}": collections.Counter(r["behaviour"] for r in sel(d2, system=s, lang=l, type="abstention"))
                                for s in SYSTEMS for l in LANGS}
    json.dump(T, open(D3 / "tables.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    md = ["# Deliverable 3 tables (judge: Qwen2.5-72B; generated by d3/15_tables.py)", ""]
    hdr = "| | " + " | ".join(f"{NAMES[s]} ({l.upper()})" for s in SYSTEMS for l in LANGS) + " |"
    sep = "|---" * (1 + len(SYSTEMS) * len(LANGS)) + "|"
    for part in ("text", "figure"):
        md += [f"## Grades, {part} questions", "", hdr, sep]
        for k, lab in (("correct", "Correct"), ("partly", "Partly correct"), ("wrong", "Wrong"), ("declined", "Said it doesn't know"), ("n", "Questions"), ("score", "Score (1 / 0.5 / 0)")):
            md.append(f"| {lab} | " + " | ".join(str(T["grades"][f"{s}|{l}|{part}"][k]) for s in SYSTEMS for l in LANGS) + " |")
        md.append(f"| Key facts covered | " + " | ".join(str(T["keyfacts"][f"{s}|{l}|{part}"]) for s in SYSTEMS for l in LANGS) + " |")
        md.append("")
    md += ["## RAGAS (same 60 sampled questions for every chatbot)", "", hdr, sep]
    for m in ["faithfulness", "answer_relevancy", "factual_correctness", "factual_correctness_recall"]:
        md.append(f"| {m} | " + " | ".join(str(T["ragas"][f"{s}|{l}"][m]) for s in SYSTEMS for l in LANGS) + " |")
    md.append("| answers scored (faithfulness) | " + " | ".join(str(T["ragas_n"][f"{s}|{l}"]) for s in SYSTEMS for l in LANGS) + " |")
    md += ["", "## Figure questions by type (correct / partly / wrong)", "", "| Type | " + " | ".join(f"{NAMES[s]} ({l.upper()})" for s in SYSTEMS for l in LANGS) + " |", sep]
    for t in ("chart", "map", "table", "photo"):
        md.append(f"| {t} | " + " | ".join("{correct}/{partly}/{wrong}".format(**T["by_figure_type"][f"{s}|{l}|{t}"]) for s in SYSTEMS for l in LANGS) + " |")
    md += ["", "## Retrieval", "", "```", json.dumps(T["retrieval"], indent=1), json.dumps(T["found_vs_grade"], indent=1), "```",
           "", "## Overlap (similarity of nearest indexed question)", "", "```", json.dumps(T["overlap"], indent=1),
           json.dumps(T["overlap_same_source"], indent=1), "```", "", "## Vague text questions", "", "```", json.dumps(T["vague"], indent=1), "```",
           "", "## Independent check: the 70 Deliverable-2 questions", "", "```", json.dumps(T["d2_check"], indent=1),
           json.dumps({k: dict(v) for k, v in T["d2_check_abstention"].items()}, indent=1), "```"]
    open(D3 / "summary_d3.md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"judged rows: {len(d3)} d3 + {len(d2)} d2; graded d3: {sum(1 for r in d3 if r['grade'])}")


if __name__ == "__main__":
    main()
