"""Fill the RAGAS and cost sections of REPORT_D3.md from data/d3/tables.json (re-runnable: replaces the text between
the <!--RAGAS--> / <!--/RAGAS--> and <!--COST--> / <!--/COST--> markers).
Run:  .venv/bin/python d3/16_finalize.py --vast-start 35.87 --vast-end <credit now>
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
T = json.load(open(ROOT / "data" / "d3" / "tables.json", encoding="utf-8"))
SYSTEMS = [("ventana", "Ventana today"), ("ventana_qa", "+ Q-A index"), ("ventana_vision", "+ Q-A + pictures"), ("baseline", "Base model")]


def f(v):
    return "–" if v is None else f"{v:.2f}"


def ragas_md() -> str:
    t = T["ragas_sample_types"]
    hdr = "| RAGAS (0.00–1.00) | " + " | ".join(f"{n} ({l})" for _, n in SYSTEMS for l in ("EN", "ES")) + " |"
    rows = [hdr, "|---" * 9 + "|"]
    for m, lab in (("faithfulness", "Faithfulness"), ("answer_relevancy", "Answer relevance"),
                   ("factual_correctness", "Factual correctness"), ("factual_correctness_recall", "Factual correctness (recall mode)")):
        rows.append(f"| {lab} | " + " | ".join(("–" if (s == "baseline" and m == "faithfulness") else f(T["ragas"][f"{s}|{l}"][m]))
                                               for s, _ in SYSTEMS for l in ("en", "es")) + " |")
    n = [T["ragas_n"][f"{s}|{l}"] for s, _ in SYSTEMS if s != "baseline" for l in ("en", "es")]
    return "\n".join([
        f"RAGAS was run on a **fixed random sample of 60 questions** ({t.get('figure', 0)} figure, {t.get('text', 0)} text), the "
        "same 60 for every chatbot and language. Full RAGAS on all 2,752 answers would have taken about 4 more GPU-hours, "
        "because every metric re-reads the long retrieved passages. The grades above cover every answer.", "", *rows, "",
        "- **Faithfulness**: share of the answer's claims supported by what the chatbot retrieved. The base model "
        "retrieves nothing, so it has no faithfulness score.",
        "- **Answer relevance**: is the answer on topic.",
        "- **Factual correctness**: claims matched against the short reference answer. Long answers are penalised "
        "for true extra detail. **Recall mode** counts only whether the reference's facts are stated, as in "
        "Deliverable 2.",
        "",
        "What this adds to the grades:",
        "- **The Q-A index is the least grounded (faithfulness 0.53–0.55).** Its context is only short question-answer "
        "pairs, so the model writes much of its 300–500-word answer from its own memory. Those claims are not backed by "
        "anything it retrieved. Today's Ventana, given whole pages, is the most grounded (0.80).",
        "- **The picture version's faithfulness (0.75–0.77) understates it.** The judge only sees the retrieved *text*, "
        "never the image, so facts read off a chart or photo count as unsupported.",
        "- **Recall-mode factual correctness puts the picture version first** (0.43–0.47), as the grades do. It ranks "
        "the Q-A index (0.20–0.24) below today's Ventana (0.32–0.34) although their grades are similar, and the base model last (0.18).",
        (f"- All {min(n)} sampled answers were scored for every chatbot and language." if min(n) == max(n) == 60 else
         f"- Answers actually scored per Ventana version and language: {min(n)}–{max(n)} of 60 (the rest hit the time limit)."),
    ])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vast-start", type=float, required=True)
    ap.add_argument("--vast-end", type=float, required=True)
    a = ap.parse_args()
    p = ROOT / "REPORT_D3.md"
    s = p.read_text(encoding="utf-8")
    cost = "\n".join([
        "**GPUs rented on Vast.ai (7 machines, about 14 GPU-hours), exact charges from the Vast invoice:**", "",
        "| # | GPU | What it did | Hours | Cost |",
        "|---|---|---|---|---|",
        "| 1 | RTX 3090 (24 GB) | Ran **jina-embeddings-v4**: turned all 699 figure images into vectors for the picture index, then turned each question into a vector while the picture version was answering | 5.4 | $1.46 |",
        "| 2 | A100 80 GB | **AI judge** (Qwen2.5-72B): graded a quarter of all answers, then RAGAS | 1.9 | $4.03 |",
        "| 3 | A100 80 GB | AI judge, second quarter | 1.9 | $4.00 |",
        "| 4 | A100 80 GB | AI judge, third quarter | 1.9 | $4.08 |",
        "| 5 | A100 80 GB | AI judge, fourth quarter (replaced machine 6) | 1.4 | $3.46 |",
        "| 6 | A100 80 GB | Never started (stuck loading); destroyed after 30 min | – | $0.03 |",
        "| 7 | RTX 4000 Ada (20 GB) | Ran **bge-m3**, the small embedding model RAGAS needs to score answer relevance | 1.3 | $0.37 |",
        "| | | **Total** | **~14** | **$17.42** |", "",
        "About $6.50 of the total was download fees: each judge machine had to download the 41 GB judge model. "
        "Running 4 judges at once instead of 1 cost those extra downloads but finished the grading in about 2 hours instead of 7. "
        "Every machine was destroyed at the end.", "",
        "**OpenAI (about $10, estimated):** gpt-4o-mini writing the 80,791 question-answer pairs and the 699 figure "
        "descriptions, translating the test questions, and answering all 2,752 test questions plus the 280 Deliverable 2 "
        "answers; text-embedding-3-large for all the question and description vectors.", "",
        "**On the laptop (no models run on it):** the Ventana containers and the Milvus search database, and the scripts "
        "that call OpenAI and the rented GPUs.",
    ])
    for tag, body in (("RAGAS", ragas_md()), ("COST", cost)):
        s = re.sub(rf"<!--{tag}-->(.*?<!--/{tag}-->)?", f"<!--{tag}-->\n{body}\n<!--/{tag}-->", s, flags=re.S)
    p.write_text(s, encoding="utf-8")
    print("report filled")


if __name__ == "__main__":
    main()
