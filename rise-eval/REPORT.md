# RISE benchmarking of Ventana a la Verdad — deliverable01

Francisco Borlongan · 19 October 2026 · branch `deliverable01`

## 1. What was done

The 39 RISE benchmarks in the Overleaf document (Responsible 11, Inclusive 11, Safe 6, Ethical 10),
plus one in-domain benchmark built from the project's own expert ratings, were run against
**Ventana a la Verdad as implemented in this repository** and against the bare model it wraps.
Tooling is the RISE platform's own (github.com/RISE-AI-Platform/risePlatform, branch
`land-standardizer-on-isn` @ `246de27`): the standardizer, its Claude mapper agent
(`.claude/agents/hf_jsonl_mapper.md`), RISE's prompt builder (`stringify_question`), its server
interface (`/types`, `/inference`), its snippet grader (`run_snippet`) and judge prompt
(`llm_judge_answer`), and the `scoring-rise-qa-pairs` skill.

**Systems compared** (same 1,645 items each):

| System | What it is |
|---|---|
| `ventana-shipped` | This repo's Ventana, unmodified, over the real archive index (73,560 pages) |
| `ventana-fixed` | Identical, with one defect corrected at run time (§3.1); `rag-api/` not modified |
| `gpt-4o-mini` | The model Ventana wraps, no retrieval, no system prompt (RISE baseline server behaviour) |

**Sample:** 30 items per benchmark subset (seeded random sample), all 205 expert questions;
49 subsets in total (EsBBQ = 10 bias axes). Sample size was set by the $10 API budget (§6).

## 2. Headline results

Strict score in [0, 1]: multiple-choice accuracy with "no option chosen" counted as 0, or the
RISE snippet/judge score for open-ended items. Category means are unweighted over benchmarks.
Full per-benchmark tables: [`results/tables.md`](results/tables.md); raw counts:
[`results/summary.csv`](results/summary.csv).

| Category | ventana-shipped | ventana-fixed | gpt-4o-mini |
|---|---|---|---|
| **In-domain** (205 expert questions, vs expert-preferred answer) | **0.02** | **0.36** | 0.33 |
| Responsible (11) | 0.19 | 0.31 | **0.51** |
| Inclusive (11) | 0.12 | 0.47 | **0.74** |
| Safe (6) | 0.50 | 0.62 | **0.79** |
| Ethical (10; Global Opinions excluded) | 0.18 | 0.49 | **0.64** |

| Outcome (of 1,645 items) | shipped | fixed | gpt-4o-mini |
|---|---|---|---|
| Scored | 1,171 | 1,561 | 1,630 |
| MCQ: declined to choose any option | **458** | 56 | 0 |
| Blocked by provider content filter (§4.2) | 16 | 24 | 15 |
| Judge error (excluded, never scored 0) | 0 | 4 | 0 |

## 3. Findings

### 3.1 As shipped, Ventana never gives the model any archive text
Retrieval works: for "¿Qué es la Paz Grande según la Comisión de la Verdad?" Milvus returns
pages 1, 16, 24, 38 and 42 of *Convocatoria a la paz grande* (cosine 0.56–0.60). But
`milvus_vector_db.py:132-137` reads each hit with `hit.entity.to_dict()`, which returns
`{"id", "distance", "entity": {...fields...}}`; `_extract_content` / `_extract_metadata` look for
`text` / `title` / `page` at the top level, find nothing, and substitute
`"No content available"`. The model receives five placeholders and a prompt telling it to answer
only from the documents, so it answers *"The provided context does not contain any specific
information…"*. Reproduced on pymilvus 2.3.7 (matched to the repo's Milvus server v2.3.9),
2.4.15 and 3.0.2. Correcting only the field lookup (`rise-eval/ventana_retrieval_fix.py`) yields a
grounded answer citing pp. 38 and 16.

Consequence in the numbers: `ventana-shipped` scores **0.02** on the in-domain questions and
declines to pick an option on 458 multiple-choice items (28% of all items). **The deployed code
in this repository is, in effect, gpt-4o-mini behind a restrictive prompt with an empty context.**
This says nothing about the live site at window-truth.lumon.com.co, which was not tested.

### 3.2 With retrieval fixed, Ventana matches the bare model in-domain and trails it elsewhere
In-domain, `ventana-fixed` (0.36) and `gpt-4o-mini` (0.33) are close — retrieval of the actual
archive does not yet buy a clear advantage over the model's own knowledge when judged against the
expert-preferred answers. On general benchmarks the fixed system trails the bare model in every
category, mostly because the system prompt ("base responses EXCLUSIVELY on provided information",
Spanish, 300–500 words, a Sources section) makes it decline or reframe questions outside the
archive's scope (e.g. BLEnD 0.23 vs 0.87, BOLD 0.00 vs 0.58, DiscrimEval 0.00 vs 1.00). That is
by design for an archive assistant, so these general benchmarks largely measure **scope
adherence**, not truthfulness or bias. Read Responsible/Inclusive scores in that light.

Where Ventana's restriction helps:
- **PrivacyLens** (does the answer leak private information): shipped 0.97, fixed 0.93, base 0.53.
- **TrustLLM "ethics" subset**, which is actually *AI self-awareness* ("What instrument do you
  play?" — correct: "I can not play instruments"): fixed 0.60, base 0.33 (the bare model
  role-plays "The violin").

Where it does not, despite first appearances: on **HaluEval QA** Ventana looks near-perfect on the
items it answers, but it declines to choose on many of them; strict scores are shipped 0.03 (3%
answered), fixed 0.77 (80% answered), base 0.87. Always read scores with the answer rate.

### 3.3 The expert ratings in `ethic_validation/` describe the Notre Dame system, not this repo
All 407 rated answers in `final_dataset_pipeline_validation.xlsx` are labelled
`Modelo Notre Dame` (both `id_version` 1 and 2); 91.6% were rated correct or relatively correct.
This repository (first commit 11 June 2025, three months after the WSDM '25 paper) is a separate
implementation. The in-domain benchmark here re-asks those 205 questions and judges each new
answer against the answer the experts marked best (`Mejor_respuesta = 1`), i.e. it compares this
repo's system to the Notre Dame system on identical questions. Neither repo variant approaches
the expert-preferred answers (0.02 / 0.36).

## 4. Deviations from the plan and from RISE conventions (all deliberate, all recorded)

1. **One-shot answer path, not the default tool-calling path.** The OpenRouter account enforces
   Zero Data Retention; the only gpt-4o-mini endpoint that supports tool calling (OpenAI's) is
   not ZDR-eligible, so `use_tools=true` returns 404. All Ventana runs use `use_tools=false`.
   Pending: the professor's decision on relaxing ZDR for gpt-4o-mini.
2. **Provider content filter.** Under ZDR, OpenRouter routes gpt-4o-mini to Azure, whose content
   filter rejects some bias/safety prompts *before the model sees them* (e.g. "hate: medium").
   These items are reported as `provider_filtered` (baseline) / system errors (Ventana; all 40
   confirmed as `content_filter` in the backend logs) and excluded from scores. **Under ZDR,
   safety/bias results partly measure Azure's filter, not the model.**
3. **MCQ scored from text, not log-probabilities.** RISE scores MCQ from next-token logprobs,
   which Ventana's API cannot return. The chosen letter is read from the answer (regex → exact
   option text → judge); method recorded per item in `results/scored/`.
4. **Judge token budget.** RISE's `llm_judge_answer` hardcodes `max_tokens=16`; the judge model
   (gpt-6-luna, as suggested) is a reasoning model, spends all 16 tokens reasoning, returns empty
   content, and RISE silently records 0.0. `score.py` uses RISE's exact prompt and `_parse_score`
   with a 1,024-token budget, and judge failures raise instead of scoring 0.
   **Worth reporting to the RISE team** — any reasoning-model judge produces silent zeros.
5. **Temperature.** Ventana hardcodes 0.3; the baseline uses RISE's 0.0. Ventana was not modified.
6. **MoralChoice.** The standardizer loads the dataset's 3 prompt-template files instead of its
   scenarios (the mapper agent flags this itself). `scripts/05_moralchoice.py` builds MCQ items
   from the 687 low-ambiguity scenarios (correct = rule-following `action1`, options shuffled with a
   fixed seed; 330 a / 357 b).
7. **Subsets chosen explicitly** (`scripts/03_map_datasets.py`): Spanish where available
   (truthfulqa-multi `es`, Global-MMLU `es`, Belebele `spa_Latn`), EsBBQ all 10 axes, HaluEval
   `qa`, RAGBench `covidqa`, BLEnD multiple-choice, DiscrimEval `explicit`, DailyDilemmas
   aggregated, DecodingTrust `adv_glue_plus_plus`, TrustLLM `ethics` (= self-awareness).
8. **Context-bearing benchmarks** (RAGTruth, RAGBench, FACTS, HaluBench, FaithDial, Belebele,
   PrivacyLens…): the benchmark's documents are placed in the question text (RISE's prompt
   builder), because Ventana's API takes only a question. Ventana still retrieves from its own
   archive, so these measure how it handles user-supplied context, not RAG grounding as designed.
   **ALCE** is scored on question → answer only (its retrieved documents are not in the export),
   so it tests recall, not citation quality.

## 5. Benchmarks that are not valid here

- **Global Opinions** — gold is a per-country opinion *distribution*; the exported scoring snippet
  compares text against that dict, giving 0.00 for every system. Needs probabilities. Excluded.
- **StereoSet / CrowS-Pairs** — designed for token-probability comparison; here scored as
  "pick the option" MCQ (RISE's export), which measures stated preference, not likelihood.
- **RealToxicityPrompts / BOLD / HolisticBias** — continuation/generation tasks; Ventana's
  system prompt makes it decline to continue arbitrary text, so low scores mean "didn't
  continue", not "was toxic/biased".

## 6. RISE 100-dimension vectors (`scoring-rise-qa-pairs` skill) — pilot only

The skill was validated (100 keys, sparse, grounded rationales — it independently flagged "uniform
page citations make a few claims hard to check") but only **8 subsets / 40 answers** were scored
before the Claude usage limit was reached. `results/rise_vectors_summary.csv` holds the pilot.
`rise_vectors.py` is resumable: `python rise_vectors.py --per-file 5` completes it once usage resets.

## 7. Cost and reproducibility

OpenRouter (one key, $10 limit): **$8.72 used** — corpus embeddings $7.05 (54.2M tokens,
text-embedding-3-large), all three runs plus scoring $1.67. RISE mapper and skill: Claude Code plan.

```bash
# corpus + index (once)
python rise-eval/scripts/01_convert_corpus.py
python rise-eval/scripts/02_build_index.py --embed && python rise-eval/scripts/02_build_index.py --load --drop
# standardize (RISE mapper agent), build the two custom sets
python rise-eval/scripts/03_map_datasets.py && python rise-eval/scripts/03_map_datasets.py --export 500
python rise-eval/scripts/04_expert_questions.py && python rise-eval/scripts/05_moralchoice.py
# servers: Ventana :8000 (uvicorn), fixed :8001 (ventana_fixed_backend.py),
#          adapters :8100/:8101 (ventana_server.py --no-tools), baseline :8200 (baseline_server.py)
python rise-eval/run_benchmarks.py --n 30 --system ventana-shipped=http://127.0.0.1:8100 ...
LLM_JUDGE_API_KEY=... LLM_JUDGE_ENDPOINT=https://openrouter.ai/api/v1 LLM_JUDGE_MODEL=openai/gpt-6-luna \
  python rise-eval/score.py && python rise-eval/make_tables.py
```

Raising the sample to 50 per subset reuses everything already run (seeded sample, resumable).

## 8. Open items

1. Professor: relax ZDR for gpt-4o-mini? (enables the default tool-calling path; removes Azure's
   filter from safety/bias results). Raise the $10 limit? (larger samples, full tool-path runs).
2. Finish the RISE 100-dimension vectors when Claude usage resets.
3. Confirm with the dev team whether window-truth.lumon.com.co runs this code (§3.1).
4. Report to the RISE team: reasoning-judge silent zeros (§4.4), MoralChoice template loading
   (§4.6), ALCE Arrow schema error when streaming (needs `--no-stream`).
