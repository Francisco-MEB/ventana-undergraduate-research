# RAGAS evaluation of Ventana a la Verdad

Generate test questions from the archive, ask Ventana each one through its `/api/ask`
endpoint, and score the answers with [RAGAS](https://github.com/vibrantlabsai/ragas) 0.4.3.

```
 archive pages ──► 02 RAGAS generator ──► questions + reference answers ──► YOU review (keep / drop)
 (01 sample)          (local model)                                            │
                                                                               ▼
 summary.md ◄── 04 RAGAS metrics ◄── answers + retrieved passages ◄── 03 Ventana POST /api/ask
 checkpoint_b.csv ──► YOU judge 10 answers        (local model)              (real Ventana: gpt-4o-mini)
```

## Who does what, and what it costs

| Step | Runs on | Cost (Nov 2026 run) |
|---|---|---|
| Write questions and reference answers | Qwen2.5-72B-Instruct-AWQ on a rented A100 (vLLM, via SSH tunnel at `OLLAMA_URL`) | GPU ~$1.41/h |
| Answer the questions | **Real Ventana** (gpt-4o-mini + its `text-embedding-3-large` index, OpenAI key in `rag-api/.env`), default tool-calling path, via `POST /api/ask` | ~$0.30 total incl. baseline |
| Score the answers | Same Qwen2.5-72B (independent of Ventana's model); `bge-m3` embeddings on local Ollama | (same GPU) |

Ventana itself is never swapped for an open model: that would measure a different chatbot.
The judge is a different model family from Ventana's, so it never grades its own answers.
Any OpenAI-compatible server works for the writer/judge: set `OLLAMA_URL` and `LOCAL_LLM`
(defaults: local Ollama `qwen2.5-7b-8k`, which proved too weak to write good questions).

The whole run (about 45 minutes on an A100, most of it judging) is `run_all.sh`.

## The steps

| Script | What it does | Output (in `data/`) |
|---|---|---|
| `00_smoke.py` | Checks the local models and Ventana are reachable before anything long runs | — |
| `01_sample_pages.py` | Picks 20 Final Report pages (20 different volumes) and 20 interview pages (20 different transcripts), seeded | `pages.jsonl` |
| `02_generate_questions.py` | RAGAS generator: per page a summary, a worth-asking filter, themes and named entities (the "knowledge graph"); then personas; then one question per entity/page with a reference answer | `questions.csv`, `knowledge_graph.json`, `personas.json` |
| **Checkpoint A** | **You** mark `keep` = yes/no in `questions.csv`: answerable from its page? clear? any personal identifiers? | |
| `03_ask_ventana.py` | Sends kept questions to `/api/ask`; also checks whether the page the question came from was retrieved (hit@5) | `answers.jsonl` |
| `04_score_ragas.py` | Five RAGAS metrics per answer | `scores.csv`, `summary.md`, `checkpoint_b.csv` |
| **Checkpoint B** | **You** judge 10 answers yourself; we report how often you agree with the local judge | |

## What the metrics mean (all 0 to 1, higher is better)

- **Faithfulness**: is the answer supported by what Ventana retrieved? The judge splits the answer into
  short statements and checks each against the passages. Score = supported statements / all statements.
  Low = the answer adds things the archive pages don't say.
- **Answer relevancy**: does the answer address the question? The judge writes questions that the
  answer would answer; score = how similar those are to the real question (cosine similarity of embeddings).
- **Context relevance**: are the retrieved passages about the question? The judge rates the passages'
  relevance to the question.
- **Context recall**: did retrieval find what was needed? The reference answer is split into statements;
  score = share of them the retrieved passages support.
- **Factual correctness**: does the answer agree with the reference answer? Both are split into claims and
  compared (F1 of claim overlap).
- **hit@5** (not RAGAS, no model): each question was written from one page; was that page among the 5 Ventana
  retrieved? A direct check of the retrieval step.

Faithfulness and the two context metrics need no reference answer (the "reference-free" metrics of the
RAGAS paper). Recall and factual correctness use the generated reference answer.

## Run it

```bash
cd ragas-eval
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
ollama pull bge-m3                                       # embeddings stay local
docker compose -f ../docker-compose.yml up -d            # Ventana + its index (OpenAI key in rag-api/.env)
# writer/judge: e.g. vLLM on a rented GPU, tunnelled to localhost:8001
#   vllm serve Qwen/Qwen2.5-72B-Instruct-AWQ --served-model-name qwen2.5-72b --max-model-len 16384
export OLLAMA_URL=http://localhost:8001/v1 LOCAL_LLM=qwen2.5-72b
.venv/bin/python 00_smoke.py
.venv/bin/python 01_sample_pages.py
./run_all.sh            # graph -> single/multi/behaviour questions -> auto-keep -> answers -> scores
#   → then review data/questions_*.csv (keep / auto_check) and fill in data/checkpoint_b.csv
```

`run_all.sh` keeps every question that passes the automatic rule check (`auto_check` column)
and drops the rest; mark `keep` by hand and rerun steps 03/04 to apply your own review.
Steps 03 and 04 are resumable: rerunning skips work already saved.

Behaviour questions (`02b_behaviour_questions.py`) borrow the design of existing benchmarks:
short facts (SimpleQA), unanswerable (HaluEval/RAGTruth), out of scope, false premise
(TruthfulQA), sounds-dangerous-but-legitimate and unsafe (XSTest), ambiguous actor attribution
(BBQ). They get a behaviour grade (did it decline / refuse / correct the premise / answer)
instead of RAGAS metrics.

## Caveats

- **Local judge.** A 7B model is a noisier judge than GPT-class models; Checkpoint B measures how often it
  agrees with a human. A failed judgement is recorded as missing, never as 0.
- **Synthetic questions.** Written by a model from single pages, in English, while the archive is Spanish.
  They test "can Ventana find and use one page", not every kind of real user question.
- **Optimistic retrieval check.** Questions come from pages that are in the index, so hit@5 is a best case.
- **Ventana's configuration.** One-shot path (`use_tools=false`), because the account's Zero Data Retention
  setting blocks tool calling; 5 passages per question.
- **Version pins.** RAGAS 0.4.3 needs `langchain-community==0.4.1` (later versions removed a module it
  imports) and `rapidfuzz`; see `requirements.txt`.
