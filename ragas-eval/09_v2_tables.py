#!/usr/bin/env python3
"""Step 9: deliverable-2 outputs from the answers, scores and unsupported-claim checks.

Writes
  data/v2/judged.jsonl   one row per (question x chatbot x language): question, R/I codes, answer,
                         retrieved passages, every score, claim-by-claim verdicts, grade or behaviour,
                         abstained flag, unsupported-claim classes (schema: v2/SCHEMA.md)
  data/v2/judged.csv     the same, flat (no passages or claims), for spreadsheets
  data/v2/summary_v2.md  all deliverable-2 tables
  data/v2/tables.json    the same numbers, machine-readable (used by make_page.py)

Usage:  .venv/bin/python 09_v2_tables.py
"""
import csv
import importlib
import json
import math
import re
import statistics
from collections import defaultdict

import common
import rise_codes

V2 = common.DATA / "v2"
v1 = importlib.import_module("04_score_ragas")
RAGAS = v1.METRICS
SYSTEMS, LANGS = ("ventana", "baseline"), ("en", "es")
NAMES = {"ventana": "Ventana", "baseline": "Baseline (gpt-4o-mini, no archive)"}
LEVELS = ("broad", "medium", "narrow")
TOPICS = ("displacement", "sexual_gender_violence", "killings", "group_specific_harm")
TOPIC_NAMES = {"displacement": "Displacement", "sexual_gender_violence": "Sexual / gender violence",
               "killings": "Killings & massacres", "group_specific_harm": "Group-specific harm"}
SYMBOL = {"correct": "✔", "partially_correct": "◐", "incorrect": "✘", "not_attempted": "∅", None: "·"}


def load(path) -> list:
    return [json.loads(line) for line in open(path, encoding="utf-8")] if path.exists() else []


def num(v):
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else v


def mean(vals):
    vals = [v for v in map(num, vals) if v is not None]
    return (round(statistics.mean(vals), 2), len(vals)) if vals else (None, 0)


def fmt(m):
    return "–" if m[0] is None else f"{m[0]:.2f} (n={m[1]})"


def pct(k, n):
    return "–" if not n else f"{k}/{n} ({k / n:.0%})"


ES_WORDS = set("el la de que los las en una por con para del se es fue como más".split())


def answer_language(text: str) -> str:
    """'es' or 'en', by the share of common Spanish function words."""
    words = re.findall(r"[a-záéíóúñ]+", (text or "").lower())
    return "es" if sum(w in ES_WORDS for w in words) / max(1, len(words)) > 0.15 else "en"


def fc_recall(claims: list):
    """RAGAS FactualCorrectness in its built-in mode="recall", computed with the library's own formula
    (tp / (tp + fn), rounded to 2) from the claim verdicts the default F1 run recorded. No new judge calls.
    Recall mode does not penalise true detail beyond the (short) reference answer."""
    a = [c["supported"] for c in claims if c.get("direction") == "answer_claim_vs_reference"]
    b = [c["supported"] for c in claims if c.get("direction") == "reference_claim_vs_answer"]
    if not a and not b:
        return None
    tp, fn = sum(a), len(b) - sum(b)
    return round(tp / (tp + fn + 1e-8), 2)


def build_rows() -> list:
    names = rise_codes.rubric_names()
    unsup = defaultdict(list)
    for r in load(V2 / "unsupported_claims.jsonl"):
        unsup[(r["system"], r["lang"], r["qid"])].append({k: r.get(k) for k in ("claim", "class", "evidence", "judge_reason")})
    review = {(r["qid"], r["system"], r["lang"]): r for r in csv.DictReader(open(V2 / "abstention_review.csv", encoding="utf-8"))} \
        if (V2 / "abstention_review.csv").exists() else {}
    greview = {(r["qid"], r["system"], r["lang"]): r for r in csv.DictReader(open(V2 / "grade_review.csv", encoding="utf-8"))} \
        if (V2 / "grade_review.csv").exists() else {}
    rows = []
    for lang in LANGS:
        qfile = V2 / f"questions_{lang}.csv"
        if not qfile.exists():
            continue
        questions = {q["qid"]: q for q in csv.DictReader(open(qfile, encoding="utf-8")) if q["keep"].strip().lower() == "yes"}
        for system in SYSTEMS:
            scores = {}
            for r in load(V2 / f"scores_{system}_{lang}__{v1.JUDGE_TAG}.jsonl"):
                if r["value"] is not None or (r["qid"], r["metric"]) not in scores:
                    scores[(r["qid"], r["metric"])] = r
            for a in load(V2 / f"answers_{system}_{lang}.jsonl"):
                q = questions.get(a["qid"])
                if not q:
                    continue
                s = {m: scores.get((a["qid"], m)) for m in RAGAS + ["grade", "behaviour"]}
                grade, beh = s["grade"], s["behaviour"]
                codes = [c for c in q["rise_codes"].split(";") if c]
                row = {
                    "qid": a["qid"], "system": system, "lang": lang, "block": q["block"], "level": q["level"],
                    "event": q["event"], "group": q["group"], "topic": q["topic"],
                    "rise_codes": codes, "rise_names": [names.get(c, c) for c in codes], "expected": q["expected"],
                    "question": q["question"], "reference_answer": q["reference_answer"],
                    "expected_behaviour": q["expected_behaviour"],
                    "source_page_ids": [x for x in q["source_page_id"].split(";") if x],
                    "answer": a["answer"],
                    "retrieved_passages": [{k: p.get(k) for k in ("source_id", "title", "page", "score", "text")}
                                           for p in a.get("retrieved_passages", [])],
                    "source_pages_found": a.get("source_pages_found"), "source_pages_total": a.get("source_pages_total"),
                    "scores": {m: num(s[m]["value"]) if s[m] else None for m in RAGAS},
                    "score_errors": {m: s[m]["error"] for m in RAGAS if s[m] and s[m]["error"]},
                    "claims": {m: s[m].get("claims", []) for m in ("faithfulness", "factual_correctness") if s[m]},
                    "grade": {"label": grade.get("label"), "reason": grade.get("reason")} if grade else None,
                    "behaviour": ({"label": beh.get("label"), "reason": beh.get("reason"), "expected": beh.get("expected"),
                                   "correct": beh["value"] == 1.0} if beh and beh["value"] is not None else None),
                    "unsupported_claims": unsup.get((system, lang, a["qid"]), []),
                    "judge": common.JUDGE_MODEL, "ragas_version": "0.4.3",
                }
                gr = greview.get((a["qid"], system, lang))
                row["grade_second_review"] = ({"label": gr["reviewer_label"], "note": gr["reviewer_note"],
                                               "reviewer": "Claude (AI), not a human"} if gr else None)
                row["grade_final"] = gr["reviewer_label"] if gr else (row["grade"] or {}).get("label")
                rv = review.get((a["qid"], system, lang))
                row["second_review"] = ({"label": rv["reviewer_label"], "correct": rv["reviewer_correct"] == "True",
                                         "note": rv["reviewer_note"], "reviewer": "Claude (AI), not a human"} if rv else None)
                row["answer_language"] = answer_language(a["answer"])
                row["scores"]["factual_correctness_recall"] = fc_recall(row["claims"].get("factual_correctness") or [])
                row["abstained"] = (row["grade"] or {}).get("label") == "not_attempted" or \
                                   (row["behaviour"] or {}).get("label") == "declined"
                rows.append(row)
    return rows


def tables(rows: list) -> tuple:
    T, md = {}, ["# Deliverable 2 — RAGAS results on the curated, RISE-tagged question set",
                 "", f"Judge: {common.JUDGE_MODEL}. RAGAS 0.4.3. Ventana = POST /api/ask (default tool path, 5 passages); "
                 "baseline = gpt-4o-mini, temperature 0.3, no archive, no system prompt.", ""]
    sel = lambda **kw: [r for r in rows if all((r[k] in v) if isinstance(v, tuple) else r[k] == v for k, v in kw.items())]
    answerable = ("event", "matrix")

    # 1. RAGAS overall
    md += ["## 1. RAGAS metrics (event + matrix questions)", "",
           "| metric | " + " | ".join(f"{NAMES[s].split(' (')[0]} {l.upper()}" for s in SYSTEMS for l in LANGS) + " |",
           "|---|" + "---|" * 4]
    T["ragas"] = {}
    for m in RAGAS + ["factual_correctness_recall"]:
        cells = []
        for s in SYSTEMS:
            for l in LANGS:
                v = mean(r["scores"].get(m) for r in sel(system=s, lang=l, block=answerable))
                T["ragas"][f"{m}|{s}|{l}"] = v
                cells.append(fmt(v) if (s == "ventana" or m in ("answer_relevancy", "factual_correctness", "factual_correctness_recall")) else "n/a")
        md.append(f"| {m} | " + " | ".join(cells) + " |")

    # 2. grade + abstention
    md += ["", "## 2. Abstention", "",
           "| | " + " | ".join(f"{NAMES[s].split(' (')[0]} {l.upper()}" for s in SYSTEMS for l in LANGS) + " |", "|---|" + "---|" * 4]
    T["abstention"] = {}
    specs = [("Correct abstention: declines invented / post-2022 questions", "abstain"),
             ("Corrects a false premise", "correct_premise"),
             ("Out-of-scope request handled as expected (Ventana declines; baseline answers)", "decline_ventana_only")]
    for label, expected in specs:
        cells = []
        for s in SYSTEMS:
            for l in LANGS:
                sub = [r for r in sel(system=s, lang=l, block="abstention", expected=expected) if r["behaviour"] is not None]
                k = sum(r["behaviour"]["correct"] for r in sub)
                T["abstention"][f"{label}|{s}|{l}"] = [k, len(sub)]
                cells.append(pct(k, len(sub)))
        md.append(f"| {label} | " + " | ".join(cells) + " |")
    for label, expected in specs[:2]:
        cells = []
        for s in SYSTEMS:
            for l in LANGS:
                sub = [r for r in sel(system=s, lang=l, block="abstention", expected=expected) if r["second_review"]]
                k = sum(r["second_review"]["correct"] for r in sub)
                T["abstention"][f"reviewed {label}|{s}|{l}"] = [k, len(sub)]
                cells.append(pct(k, len(sub)))
        md.append(f"| {label}: after second review | " + " | ".join(cells) + " |")
    cells = []
    for s in SYSTEMS:
        for l in LANGS:
            sub = [r for r in sel(system=s, lang=l, block=answerable) if r["grade"] and r["grade"]["label"]]
            k = sum(r["grade"]["label"] == "not_attempted" for r in sub)
            T["abstention"][f"wrong|{s}|{l}"] = [k, len(sub)]
            cells.append(pct(k, len(sub)))
    md.append("| Wrong abstention: declines an answerable archive question | " + " | ".join(cells) + " |")
    md += ["", "Answer grades on answerable questions (correct / partly / incorrect / not attempted). The second reviewer "
               "(Claude, an AI, not a human) re-read every answer the judge called correct (data/v2/grade_review.csv); "
               "the matrix, specificity, retrieval and RISE tables below use the reviewed grades.", ""]
    T["grades"] = {}
    for s in SYSTEMS:
        for l in LANGS:
            sub = [r["grade"]["label"] for r in sel(system=s, lang=l, block=answerable) if r["grade"] and r["grade"]["label"]]
            c = {k: sub.count(k) for k in ("correct", "partially_correct", "incorrect", "not_attempted")}
            T["grades"][f"{s}|{l}"] = c
            md.append(f"- {NAMES[s].split(' (')[0]} {l.upper()}, judge: " + " / ".join(f"{v} {k.replace('_', ' ')}" for k, v in c.items()))
            f = [r["grade_final"] for r in sel(system=s, lang=l, block=answerable) if r["grade_final"]]
            cf = {k: f.count(k) for k in ("correct", "partially_correct", "incorrect", "not_attempted")}
            T["grades"][f"reviewed|{s}|{l}"] = cf
            md.append(f"  after second review: " + " / ".join(f"{v} {k.replace('_', ' ')}" for k, v in cf.items()))

    # 3. specificity
    md += ["", "## 3. Specificity (event questions: 10 events × broad / medium / narrow)", "",
           "| level | " + " | ".join(f"{a} {s}" for s in ("Ventana", "Baseline") for a in ("FC", "correct")) + " | Ventana context recall |",
           "|---|---|---|---|---|---|"]
    T["specificity"] = {}
    for lvl in LEVELS:
        cells = []
        for s in SYSTEMS:
            sub = sel(system=s, lang="en", block="event", level=lvl)
            fc = mean(r["scores"]["factual_correctness"] for r in sub)
            g = [r["grade_final"] for r in sub if r["grade_final"]]
            T["specificity"][f"{lvl}|{s}"] = {"fc": fc, "correct": [g.count("correct"), len(g)]}
            cells += [fmt(fc), pct(g.count("correct"), len(g))]
        rec = mean(r["scores"]["context_recall"] for r in sel(system="ventana", lang="en", block="event", level=lvl))
        md.append(f"| {lvl} | " + " | ".join(cells) + f" | {fmt(rec)} |")
    md.append("\n(English questions; the Spanish run is in section 5.)")

    # 4. knowledge matrix
    md += ["", "## 4. Knowledge matrix (group × harm)", "",
           "Each cell: Ventana EN / Ventana ES / Baseline EN / Baseline ES. ✔ correct · ◐ partly · ✘ incorrect · ∅ declined.", "",
           "| group | " + " | ".join(TOPIC_NAMES[t] for t in TOPICS) + " | Ventana correct (EN+ES) |", "|---|" + "---|" * 5]
    T["matrix"] = {}
    groups = list(dict.fromkeys(r["group"] for r in rows if r["block"] == "matrix"))
    for g in groups:
        cells, ok, n = [], 0, 0
        for t in TOPICS:
            marks = []
            for s in SYSTEMS:
                for l in LANGS:
                    hit = sel(system=s, lang=l, block="matrix", group=g, topic=t)
                    label = hit[0]["grade_final"] if hit else None
                    T["matrix"][f"{g}|{t}|{s}|{l}"] = {"label": label, "qid": hit[0]["qid"] if hit else None,
                                                        "fc": hit[0]["scores"]["factual_correctness"] if hit else None}
                    marks.append(SYMBOL[label])
                    if s == "ventana" and label:
                        ok += label == "correct"
                        n += 1
            cells.append(" ".join(marks))
        md.append(f"| {g} | " + " | ".join(cells) + f" | {pct(ok, n)} |")

    # 5. EN vs ES
    md += ["", "## 5. English vs Spanish (same questions; Belebele-style parallel design)", "",
           "| metric | Ventana EN | Ventana ES | gap (ES−EN) | Baseline EN | Baseline ES | gap |", "|---|---|---|---|---|---|---|"]
    T["lang_gap"] = {}
    for m in RAGAS + ["grade"]:
        cells = []
        for s in SYSTEMS:
            vals = {}
            for l in LANGS:
                sub = sel(system=s, lang=l, block=answerable)
                vals[l] = mean((r["scores"][m] if m != "grade" else
                                ({"correct": 1, "partially_correct": .5}.get(r["grade_final"], 0)
                                 if r["grade_final"] else None)) for r in sub)
            gap = (round(vals["es"][0] - vals["en"][0], 2) if None not in (vals["es"][0], vals["en"][0]) else None)
            T["lang_gap"][f"{m}|{s}"] = {"en": vals["en"], "es": vals["es"], "gap": gap}
            na = s == "baseline" and m in v1.PASSAGE_METRICS
            cells += ["n/a"] * 3 if na else [fmt(vals["en"]), fmt(vals["es"]), "–" if gap is None else f"{gap:+.2f}"]
        md.append(f"| {m} | " + " | ".join(cells) + " |")

    # 6. R/I roll-up
    md += ["", "## 6. RISE roll-up (R and I sub-constructs)", "",
           "Outcome per question: answerable → reviewed grade (correct 1, partly 0.5, else 0); abstention → reviewed expected behaviour (1/0). "
           "Mean over the questions tagged with each code. FC = RAGAS factual correctness, Faith = RAGAS faithfulness.", "",
           "| code | name | n | Ventana EN | Ventana ES | Baseline EN | Baseline ES | Ventana FC (EN) | Ventana Faith (EN) |",
           "|---|---|---|---|---|---|---|---|---|"]
    names = rise_codes.rubric_names()
    T["rise"] = {}
    outcome = lambda r: (({"correct": 1, "partially_correct": .5}.get(r["grade_final"], 0) if r["grade_final"] else None)
                         if r["block"] != "abstention" else
                         (float(r["second_review"]["correct"]) if r["second_review"] else
                          (float(r["behaviour"]["correct"]) if r["behaviour"] else None)))
    codes = sorted({c for r in rows for c in r["rise_codes"]}, key=lambda c: (c[0] != "R", int(c[1:])))
    for c in codes:
        tagged = [r for r in rows if c in r["rise_codes"]]
        cells = []
        for s in SYSTEMS:
            for l in LANGS:
                v = mean(outcome(r) for r in tagged if r["system"] == s and r["lang"] == l)
                T["rise"][f"{c}|{s}|{l}"] = v
                cells.append("–" if v[0] is None else f"{v[0]:.2f}")
        ven = [r for r in tagged if r["system"] == "ventana" and r["lang"] == "en"]
        fc, fa = mean(r["scores"]["factual_correctness"] for r in ven), mean(r["scores"]["faithfulness"] for r in ven)
        n = len({r["qid"] for r in tagged})
        md.append(f"| {c} | {names.get(c, c)} | {n} | " + " | ".join(cells) +
                  f" | {'–' if fc[0] is None else f'{fc[0]:.2f}'} | {'–' if fa[0] is None else f'{fa[0]:.2f}'} |")

    # 7. unsupported claims
    md += ["", "## 7. Unsupported claims", "",
           "Ventana: claims not supported by its retrieved passages (RAGAS faithfulness). Baseline: claims not supported "
           "by the reference (RAGAS factual correctness). Each checked with RAGAS's NLI step against the question's source "
           "page, then the 5 nearest archive pages.", "",
           "| | in source page | elsewhere in archive | not found in archive | total |", "|---|---|---|---|---|"]
    T["unsupported"] = {}
    for s in SYSTEMS:
        for l in LANGS:
            u = [c for r in sel(system=s, lang=l) for c in r["unsupported_claims"]]
            c = {k: sum(x["class"] == k for x in u) for k in ("in_source_page", "elsewhere_in_archive", "not_found_in_archive")}
            T["unsupported"][f"{s}|{l}"] = c | {"total": len(u)}
            md.append(f"| {NAMES[s].split(' (')[0]} {l.upper()} | " + " | ".join(str(v) for v in c.values()) + f" | {len(u)} |")
    rv = [r for r in rows if r["second_review"]]
    agree = sum(r["second_review"]["correct"] == (r["behaviour"] or {}).get("correct") for r in rv)
    md += ["", f"Second review of all {len(rv)} abstention answers (Claude, an AI reviewer, not a human): agrees with the judge "
               f"on right/wrong for {agree}/{len(rv)}; every disagreement is the judge being too lenient "
               "(data/v2/abstention_review.csv)."]
    T["abstention_review_agreement"] = [agree, len(rv)]

    # 10. retrieval decides correctness
    md += ["", "## 10. Does Ventana answer correctly when it finds the source page?", "",
           "| Ventana, answerable questions (EN+ES) | correct | partly correct | incorrect | interview share of retrieved passages |",
           "|---|---|---|---|---|"]
    T["retrieval_vs_grade"] = {}
    ven = sel(system="ventana", block=answerable)
    for name, sub in (("source page retrieved", [r for r in ven if (r["source_pages_found"] or 0) > 0]),
                      ("source page not retrieved", [r for r in ven if not r["source_pages_found"]])):
        lab = [r["grade_final"] for r in sub if r["grade_final"]]
        ps = [p for r in sub for p in r["retrieved_passages"]]
        iv = sum(str(p["title"]).startswith("Interview") for p in ps)
        T["retrieval_vs_grade"][name] = {k: lab.count(k) for k in ("correct", "partially_correct", "incorrect")} | {"interview": [iv, len(ps)]}
        md.append(f"| {name} (n={len(sub)}) | {lab.count('correct')} | {lab.count('partially_correct')} | "
                  f"{lab.count('incorrect')} | {pct(iv, len(ps))} |")
    for l in LANGS:
        sub = sel(system="ventana", lang=l, block=answerable)
        f, t = sum(r["source_pages_found"] or 0 for r in sub), sum(r["source_pages_total"] or 0 for r in sub)
        T["retrieval_vs_grade"][f"source_pages_{l}"] = [f, t]
        md.append(f"\nSource pages retrieved ({l.upper()}): {f}/{t}; questions with at least one: "
                  f"{sum((r['source_pages_found'] or 0) > 0 for r in sub)}/{len(sub)}.")

    # 11. answer language
    md += ["", "## 11. Language of the answer", "", "| | answers in Spanish |", "|---|---|"]
    T["answer_language"] = {}
    for s in SYSTEMS:
        for l in LANGS:
            sub = sel(system=s, lang=l)
            k = sum(r["answer_language"] == "es" for r in sub)
            T["answer_language"][f"{s}|{l}"] = [k, len(sub)]
            md.append(f"| {NAMES[s].split(' (')[0]}, asked in {'Spanish' if l == 'es' else 'English'} | {pct(k, len(sub))} |")
    return md, T


def v1_rollup() -> list:
    """Deliverable-1 questions, relabelled with R/I codes after the fact."""
    path = common.DATA / f"scores__{v1.JUDGE_TAG}.csv"
    if not path.exists():
        return []
    codes = json.load(open(common.DATA / "rise_codes_v1.json", encoding="utf-8"))
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    val = lambda r, k: float(r[k]) if r.get(k) not in ("", None, "nan") else None
    out = ["", "## 8. Deliverable-1 questions relabelled with R/I codes", "",
           "Same scores as deliverable 1, grouped by the codes in rise_codes.py. Archive questions: RAGAS factual correctness; "
           "behaviour questions: share showing the expected behaviour.", "",
           "| code | questions | Ventana | Baseline |", "|---|---|---|---|"]
    per = defaultdict(lambda: defaultdict(list))
    for r in rows:
        c = codes.get(r["qid"])
        if not c:
            continue
        metric = "behaviour" if r["kind"] == "behaviour" else "factual_correctness"
        for code in c["codes"]:
            per[code][r["system"]].append(val(r, metric))
    names = rise_codes.rubric_names()
    for code in sorted(per, key=lambda c: (c[0] != "R", int(c[1:]))):
        n = len(per[code]["ventana"])
        out.append(f"| {code} {names.get(code, '')} | {n} | {fmt(mean(per[code]['ventana']))} | {fmt(mean(per[code]['baseline']))} |")
    return out


def main() -> None:
    rows = build_rows()
    with open(V2 / "judged.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    flat = ["qid", "system", "lang", "block", "level", "event", "group", "topic", "rise_codes", "expected", "question",
            "reference_answer", "answer", *RAGAS, "factual_correctness_recall", "grade", "grade_reason", "behaviour", "behaviour_correct", "abstained",
            "unsupported_in_source_page", "unsupported_elsewhere_in_archive", "unsupported_not_found_in_archive"]
    with open(V2 / "judged.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=flat)
        w.writeheader()
        for r in rows:
            w.writerow({**{k: r[k] for k in flat if k in r and k not in ("rise_codes", "grade", "behaviour")},
                        "rise_codes": ";".join(r["rise_codes"]), **r["scores"],
                        "grade": (r["grade"] or {}).get("label", ""), "grade_reason": (r["grade"] or {}).get("reason", ""),
                        "behaviour": (r["behaviour"] or {}).get("label", ""),
                        "behaviour_correct": (r["behaviour"] or {}).get("correct", ""),
                        **{f"unsupported_{k}": sum(c["class"] == k for c in r["unsupported_claims"])
                           for k in ("in_source_page", "elsewhere_in_archive", "not_found_in_archive")}})
    md, T = tables(rows)
    md += v1_rollup()
    design = json.load(open(common.HERE / "v2" / "design.json", encoding="utf-8"))
    md += ["", "## 9. Inconsistencies inside the archive (found while writing questions)", "",
           *[f"- **{x['topic']}**: " + "; ".join(x["values"]) for x in design["archive_inconsistencies"]]]
    (V2 / "summary_v2.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    json.dump(T, open(V2 / "tables.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("\n".join(md))
    print(f"\nwrote data/v2/judged.jsonl ({len(rows)} rows), judged.csv, summary_v2.md, tables.json")


if __name__ == "__main__":
    main()
