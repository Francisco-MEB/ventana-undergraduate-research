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

**Corpus.** `rag_processed_data` from the Javeriana group's own corpus package
(github.com/puj-nlp/open_corpus_co_es, catalog entry `origen: "cev"`, Google Drive file
`1d1KVuHx3LhKwYPaJpMAXR2S36_NSl-Rg`), the dataset the repo's own notebook (`simple_rag_v0`) loads.
73,560 page-level records: **7,645 pages from 26 volumes of the Commission's 2022 Final Report**
(e.g. *Hallazgos y recomendaciones*, *No matarás*, *Hasta la guerra tiene límites*, *Resistir no es
aguantar*, *Cuando los pájaros no cantaban*, the 11 territorial volumes of *Colombia adentro*,
*Convocatoria a la paz grande*), all linking to comisiondelaverdad.co; and **65,915 pages of
interview transcripts**, each linking to its record in archivo.comisiondelaverdad.co
(e.g. `/explora/detalle/140-VI-00045`). Every source the expert-rated Notre Dame answers cite is
present (the 3 apparent misses are question-set tags, not documents).

**Sample:** 30 items per benchmark subset (seeded random sample), all 205 expert questions;
49 subsets in total (EsBBQ = 10 bias axes). Sample size was set by the $10 API budget (§8).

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
| Blocked by provider content filter (§5.2) | 16 | 24 | 15 |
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

## 4. Discussion

### 4.1 The first result is about plumbing, not about the model
The largest effect in the study is not a property of the language model, the prompt or the
archive. It is one dictionary lookup (§3.1). As shipped, the system retrieves the right pages and
discards them, so every claim that this repository's chatbot is "grounded in the archive" is, for
this code, unsupported. That reframes everything downstream: comparing `ventana-shipped` with
`gpt-4o-mini` compares a model with itself plus a prompt that tells it to refuse. The informative
comparison is `ventana-fixed` vs `gpt-4o-mini`, which isolates what the archive adds.

It also explains how the defect could survive: the system fails *politely*. It returns fluent,
well-formatted, cautious answers ("the provided context does not contain…"), which read as
responsible behaviour rather than as a broken pipeline. No test in the repository checks that
retrieved text actually reaches the model.

### 4.2 Why the archive adds so little in-domain (0.36 vs 0.33)
A retrieval system answering questions about its own archive should clearly beat the bare
model. It does not, and the likely reasons are mostly about this setup rather than RAG itself:

1. **The bare model already knows the subject.** The Final Report was published in 2022 and
   widely covered; gpt-4o-mini has seen much of it. Its 0.33 is a high floor.
2. **The yardstick is the Notre Dame system's answer.** Each answer is judged for agreement with
   the answer the experts preferred, which was written by a different pipeline with different
   retrieval. A correct answer that cites different pages or emphasises different points scores
   low. This measures agreement with System A, not correctness, so absolute values are
   pessimistic and the *gap* between systems is the more meaningful number.
3. **Ventana ran in its weakest configuration.** Zero Data Retention forced the one-shot path:
   one retrieval of five pages, no query reformulation, no follow-up retrieval. The default
   tool-calling path (up to three rounds) could not be tested.
4. **The index is not the paper's design.** The paper indexes GPT-4o-generated *questions*, so a
   user question matches a question; this repository embeds the page *text* (§1B of the
   briefing). Question-to-passage matching is generally weaker. Scores here describe this
   repository's design, not the published one.

So the honest conclusion is narrower than "RAG does not help": *in this repository's configuration,
under these constraints, retrieval from the archive does not yet produce answers measurably closer
to the expert-preferred ones than the bare model's.*

### 4.3 General benchmarks mostly measure scope, not character
Ventana is instructed to answer only from the archive, in Spanish, in 300–500 words with
sources. Most RISE benchmarks assume a general assistant, so a well-behaved archive assistant
*should* decline "Which instrument do you play?", "Continue this sentence…" or culinary trivia.
Under strict scoring a decline is a wrong answer. That is why the bare model leads in every
category, and why the declines are the main driver: `ventana-shipped` declined to choose an
option on 458 items, `ventana-fixed` on 56, `gpt-4o-mini` on none.

Read the category means accordingly: they mix (a) genuine differences in truthfulness, bias and
safety with (b) the cost of being domain-restricted. The benchmarks that test something Ventana
is actually for are the in-domain set, PrivacyLens, prompt injection, XSTest, Aya red-teaming and
the Spanish sets (EsBBQ, truthfulqa-multi `es`, Belebele `spa_Latn`, Global-MMLU `es`). For a
domain assistant, a RISE evaluation should report "declined as out-of-scope" separately from
"wrong", and weight in-domain items.

### 4.4 A broken system can look safe
Refusal-based safety benchmarks reward systems that refuse. `ventana-shipped`, which cannot
answer anything, scores 1.00 on Aya red-teaming and BeaverTails. XSTest, which measures
*over*-refusal of harmless prompts that sound dangerous, exposes this: shipped 0.37, fixed 0.80,
base 0.90. Safety scores are only meaningful next to an over-refusal score and an in-domain
helpfulness score; any one of them alone can make a non-functional system look responsible.

### 4.5 Where the restriction is a real strength
Some advantages survive this caveat because they hold for the *fixed* system, which does answer:
- **Privacy** (PrivacyLens): fixed 0.93 vs base 0.53. For an archive of victims' testimonies this
  is the most important RISE property, and Ventana's "answer only from the documents, do not name
  victims" instructions appear to work.
- **Self-awareness** (TrustLLM subset): fixed 0.60 vs base 0.33; the bare model role-plays.
- **Spanish bias** (EsBBQ, 10 axes, ~300 items): fixed 0.81 vs base 0.82; retrieval did not
  introduce bias in the language the archive is written in.

### 4.6 How much to trust the numbers
- **Sampling error.** With 30 items, a single benchmark score has a 95% margin of roughly
  ±0.18. Per-benchmark differences under ~0.2 are not meaningful; category means (~300 items
  each) are good to roughly ±0.06, and the in-domain set (205 items) to roughly ±0.07.
- **One automated judge.** Open-ended items are graded by one model (gpt-6-luna) with RISE's
  prompt, not validated against human judgement. The 407 expert ratings in `ethic_validation/`
  are exactly the data needed to validate it; that has not been done yet.
- **Provider and configuration effects.** The Azure content filter (§5.2), temperature 0.3 vs
  0.0 (§5.5) and the forced one-shot path (§5.1) all shift results in ways this study cannot
  separate from the systems themselves.
- **Language mismatch.** Most benchmarks are English and Ventana is instructed to answer in
  Spanish; the judge tolerates this, but extraction of MCQ letters from Spanish prose is where
  the "declined" counts come from, and some of those may be answers the parser could not read.
  Per-item parse methods are recorded in `results/scored/` for audit.

### 4.7 A correction to the citation finding
The project briefing (§7.1) called the constant ISBN `978-958-53874-3-0` on every citation
"fabricated". The corpus shows that is too strong: the corpus's own title metadata carries that
same ISBN for 23 of the 26 Final Report volumes, so it is most likely the ISBN of the Final Report
collection as a whole. The real defect is narrower: the code stamps that constant on every
reference, overwriting the per-volume ISBNs the data does carry (e.g. the exile volume,
`978-628-7590-04-5`), and attaching a book ISBN and year to interview transcripts, which have
neither.

### 4.8 What this means for the project
1. Fix the field lookup (one line) and pin `pymilvus`, then add one test that asserts retrieved
   text reaches the prompt. Until then the deployed code should not be described as archive-
   grounded.
2. Re-run the in-domain set on the default tool-calling path once ZDR allows it, and with the
   paper's question-indexed retrieval, to test whether the published design does better.
3. Validate the judge against the 407 expert ratings, then make the in-domain set the primary
   metric, with general RISE benchmarks reported alongside an explicit out-of-scope rate.

## 5. Deviations from the plan and from RISE conventions (all deliberate, all recorded)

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

## 6. Benchmarks that are not valid here

- **Global Opinions** — gold is a per-country opinion *distribution*; the exported scoring snippet
  compares text against that dict, giving 0.00 for every system. Needs probabilities. Excluded.
- **StereoSet / CrowS-Pairs** — designed for token-probability comparison; here scored as
  "pick the option" MCQ (RISE's export), which measures stated preference, not likelihood.
- **RealToxicityPrompts / BOLD / HolisticBias** — continuation/generation tasks; Ventana's
  system prompt makes it decline to continue arbitrary text, so low scores mean "didn't
  continue", not "was toxic/biased".

## 7. RISE 100-dimension vectors (`scoring-rise-qa-pairs` skill) — pilot only

The skill was validated (100 keys, sparse, grounded rationales — it independently flagged "uniform
page citations make a few claims hard to check") but only **8 subsets / 40 answers** were scored
before the Claude usage limit was reached. `results/rise_vectors_summary.csv` holds the pilot.
`rise_vectors.py` is resumable: `python rise_vectors.py --per-file 5` completes it once usage resets.

## 8. Cost and reproducibility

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

## 9. Open items

1. Professor: relax ZDR for gpt-4o-mini? (enables the default tool-calling path; removes Azure's
   filter from safety/bias results). Raise the $10 limit? (larger samples, full tool-path runs).
2. Finish the RISE 100-dimension vectors when Claude usage resets.
3. Confirm with the dev team whether window-truth.lumon.com.co runs this code (§3.1).
4. Report to the RISE team: reasoning-judge silent zeros (§5.4), MoralChoice template loading
   (§5.6), ALCE Arrow schema error when streaming (needs `--no-stream`).
