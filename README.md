# Ventana a la Verdad: undergraduate research evaluation (Fall 2026)

An evaluation of **Ventana a la Verdad**, the RAG chatbot over the Colombian Truth Commission archive, done for the
RISE AI Research group in Fall 2026. This repository is a copy of the chatbot's code
([puj-nlp/cev-rag](https://github.com/puj-nlp/cev-rag), MIT license; its original README is in
[README_ORIGINAL.md](README_ORIGINAL.md)) with the evaluation added on top.

## Start here

**[Research guide (Google Doc)](https://docs.google.com/document/d/10mx6pDMYbUWyMuZDe0AOOBO_EjVApkyZ2nH2bYhI3bE/edit?tab=t.0)**:
the authoritative write-up of this semester's research. It takes precedence over everything in this repository.

## Results

| Deliverable | What it tested | Interactive report |
|---|---|---|
| 1 | Ventana on 50 questions generated from its archive with RAGAS, compared with the same model without the archive | [Ventana RAGAS Evaluation](https://claude.ai/artifact/NfrqV29LtNJa4KjXJZs9pM) |
| 2 | 70 curated questions (well-known events at three levels of detail, a group × harm knowledge matrix, trick questions), tagged R/I from the RISE framework, in English and Spanish | [Ventana RISE Benchmark](https://claude.ai/artifact/GUa5gpX8j6VS8Tf5wSzC97) |
| 3 | 344 held-out questions on the charts, maps, tables, photos and text of the Final Report books: today's Ventana vs the paper's question-answer index vs a version that sees the figures | [Ventana Picture Benchmark](https://claude.ai/artifact/N3Jnec2YariRokfJucdYzB) |

Each report page holds the full write-up, every question and answer with its grade, the prompts and the code.

## Where things are

| Path | Contents |
|---|---|
| `ragas-eval/` | The evaluation. Deliverable 1: scripts `01`–`05`, [REPORT.md](ragas-eval/REPORT.md). Deliverable 2: `06`–`09`, `v2/`, [REPORT_V2.md](ragas-eval/REPORT_V2.md). Deliverable 3: `d3/`, [REPORT_D3.md](ragas-eval/REPORT_D3.md). Setup notes in [ragas-eval/README.md](ragas-eval/README.md). |
| `results/` | The final questions, answers and grades of each deliverable (see [results/README.md](results/README.md)). |
| `rise-eval/` | Earlier work: running public benchmarks against Ventana and scoring against the RISE constructs. |
| `rag-api/` | Ventana's backend. Added experiment switches, all off by default: `RETRIEVAL_MODE=qa` (search question-answer pairs), `VISION=on` (search figures and show the image to the model), and keyword + embedding (hybrid) search. |

**Not in the repository:** API keys (`rag-api/.env`, `ragas-eval/.env`), the archive data, the intermediate files
in `ragas-eval/data/` (rebuilt by the scripts; the final results are copied to `results/`), and the RISE team's private rubric.
