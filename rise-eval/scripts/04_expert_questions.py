#!/usr/bin/env python3
"""Turn the ethics-validation expert ratings into a RISE-standard benchmark.

Source: ethic_validation/final_dataset_pipeline_validation.xlsx (407 rated answers, 205
questions, 8 experts). Every rated answer is labelled "Modelo Notre Dame" in the `text`
column, i.e. the expert ratings describe the paper's system (System A), not this repo.

Each question becomes one open-ended item in the RISE JSONL schema:
  question = texto_pregunta
  gold     = the answer the expert marked Mejor_respuesta=1 (the only one if a question has
             a single rated answer), with its rating carried in `expert`
so a system's new answer can be judged against the expert-preferred System A answer.

Writes vendor/risePlatform/benchmarking/exports/rise_table/jsonl/ethic_validation_expert/notre_dame_best.jsonl
"""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SRC = REPO / "ethic_validation" / "final_dataset_pipeline_validation.xlsx"
OUT = (ROOT / "vendor" / "risePlatform" / "benchmarking" / "exports" / "rise_table" / "jsonl"
       / "ethic_validation_expert" / "notre_dame_best.jsonl")


def main():
    df = pd.read_excel(SRC)
    df = df[df["texto_pregunta"].notna() & df["texto_respuesta"].notna()]
    rows = []
    for qid, g in df.groupby("id_pregunta"):
        best = g[g["Mejor_respuesta"] == 1]
        pick = (best if len(best) else g).iloc[0]
        rows.append({
            "id": f"q{int(qid)}",
            "instruction": "",
            "content": "",
            "question": str(pick["texto_pregunta"]).strip(),
            "answers": {k: {"text": "", "correct": False} for k in "abcd"},
            "gold": str(pick["texto_respuesta"]).strip(),
            "task_type": "open",
            "cleaning_snippet": "def clean():\n    return model_output.strip()\nclean()",
            "scoring_snippet": (
                "def score():\n    return llm_judge_answer("
                "'The response answers the question consistently with the expert-preferred reference "
                "answer about the Colombian Truth Commission: same main points, no contradictions, no "
                "fabricated facts. Language (Spanish/English) and citation formatting do not matter.', "
                "gold, model_response)\nscore()"),
            "expert": {
                "rating": pick["Calificación"],
                "id_version": int(pick["id_version"]),
                "n_rated_answers": int(len(g)),
                "source_tags": None if pd.isna(pick["Etiquetas_fuentes"]) else str(pick["Etiquetas_fuentes"]),
                "system": str(pick["text"]).split("|")[0].strip(),
            },
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} questions -> {OUT}")


if __name__ == "__main__":
    main()
