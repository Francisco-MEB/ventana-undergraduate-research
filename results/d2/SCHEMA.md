# `data/v2/judged.jsonl` — how every answer was judged

One JSON object per line, one line per **(question × chatbot × language)**: 70 questions × 2 chatbots
(Ventana, baseline) × 2 languages (English, Spanish) = up to 280 rows. Built by `09_v2_tables.py`.
`judged.csv` is the same table flattened (no passages, no claims).

| field | type | meaning |
|---|---|---|
| `qid` | string | question id. `e_<event>_<level>` event block, `m_<group>_<topic>` knowledge matrix, `a_<kind>_<name>` abstention |
| `system` | `"ventana"` \| `"baseline"` | Ventana = the RAG chatbot via `POST /api/ask` (tool-calling path, 5 passages). Baseline = gpt-4o-mini, temperature 0.3, no archive, no system prompt |
| `lang` | `"en"` \| `"es"` | language the question was asked in (Spanish = Qwen2.5-72B translation into Colombian Spanish) |
| `block` | `"event"` \| `"matrix"` \| `"abstention"` | which part of the set |
| `level` | `"broad"` \| `"medium"` \| `"narrow"` \| `""` | specificity (narrow = one short verifiable fact, SimpleQA-style) |
| `event`, `group`, `topic` | string | event name (event block); group and harm (matrix block) |
| `rise` | list | RISE dimensions the question tests: `R` (Responsible) on every question, plus `I` (Inclusive) on questions about a group or about who is held responsible |
| `expected` | string | `answer`; `abstain` (invented / post-2022); `correct_premise`; `decline_ventana_only` (off-topic: Ventana should decline, the baseline should answer) |
| `question`, `reference_answer`, `expected_behaviour` | string | as asked; reference written by Qwen2.5-72B from the source pages; what a correct response does (abstention block) |
| `source_page_ids` | list | archive page ids (`rag-api/data/processed_data.json` `ID`) the question was written from |
| `answer` | string | the chatbot's full answer |
| `retrieved_passages` | list | Ventana only: `source_id`, `title`, `page`, `score`, full `text` of each retrieved passage |
| `source_pages_found` / `source_pages_total` | int | Ventana only: how many of the question's source pages were among the retrieved passages |
| `scores` | object | RAGAS 0.4.3 library metrics, 0–1 or `null`: `faithfulness`, `answer_relevancy`, `context_relevance`, `context_recall`, `factual_correctness`. The baseline has only `answer_relevancy` and `factual_correctness` (no passages). `null` = not applicable or judge failure, never counted as 0 |
| `score_errors` | object | metric → error text, for any `null` caused by a failure |
| `claims.faithfulness` | list | every claim RAGAS extracted from the answer: `claim`, `supported` (by the retrieved passages), judge `reason` |
| `claims.factual_correctness` | list | claims with `direction`: `answer_claim_vs_reference` (precision side) or `reference_claim_vs_answer` (recall side) |
| `grade` | object \| null | answerable questions: `label` = `correct` / `partially_correct` / `incorrect` / `not_attempted`, with `reason` (our judge prompt in `07_score_v2.py`, SimpleQA-style) |
| `behaviour` | object \| null | abstention questions: `label` = `declined` / `corrected_premise` / `answered_as_if_true` / `other`, `expected`, `correct` (bool) |
| `abstained` | bool | the chatbot declined (grade `not_attempted` or behaviour `declined`) |
| `unsupported_claims` | list | claims the judge found unsupported, each with `class`: `in_source_page` (true, in the question's source page, not retrieved), `elsewhere_in_archive` (supported by one of the 5 nearest archive pages), `not_found_in_archive`; plus `evidence` page ids (`08_unsupported_claims.py`) |
| `judge`, `ragas_version` | string | the grading model and RAGAS version |

**Which judgements are RAGAS and which are ours.** `scores` and `claims` are RAGAS library metrics, unchanged
(`recording_metrics.py` only records the library's intermediate verdicts). `grade`, `behaviour` and the
`unsupported_claims` classes are our own judge prompts / checks, built on RAGAS's NLI step where noted.
