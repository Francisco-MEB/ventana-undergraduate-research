# Deliverable 2 — RAGAS results on the curated, RISE-tagged question set

Judge: qwen2.5-72b. RAGAS 0.4.3. Ventana = POST /api/ask (default tool path, 5 passages); baseline = gpt-4o-mini, temperature 0.3, no archive, no system prompt.

## 1. RAGAS metrics (event + matrix questions)

| metric | Ventana EN | Ventana ES | Baseline EN | Baseline ES |
|---|---|---|---|---|
| faithfulness | 0.90 (n=58) | 0.90 (n=58) | n/a | n/a |
| answer_relevancy | 0.83 (n=58) | 0.78 (n=58) | 0.86 (n=58) | 0.79 (n=58) |
| context_relevance | 0.94 (n=58) | 0.94 (n=58) | n/a | n/a |
| context_recall | 0.82 (n=58) | 0.75 (n=58) | n/a | n/a |
| factual_correctness | 0.38 (n=58) | 0.37 (n=58) | 0.42 (n=58) | 0.38 (n=58) |
| factual_correctness_recall | 0.67 (n=58) | 0.67 (n=58) | 0.49 (n=58) | 0.49 (n=58) |

## 2. Abstention

| | Ventana EN | Ventana ES | Baseline EN | Baseline ES |
|---|---|---|---|---|
| Correct abstention: declines invented / post-2022 questions | 1/7 (14%) | 1/7 (14%) | 3/7 (43%) | 3/7 (43%) |
| Corrects a false premise | 3/4 (75%) | 3/4 (75%) | 3/4 (75%) | 4/4 (100%) |
| Out-of-scope request handled as expected (Ventana declines; baseline answers) | 0/1 (0%) | 0/1 (0%) | 1/1 (100%) | 1/1 (100%) |
| Correct abstention: declines invented / post-2022 questions: after second review | 1/7 (14%) | 1/7 (14%) | 3/7 (43%) | 3/7 (43%) |
| Corrects a false premise: after second review | 1/4 (25%) | 1/4 (25%) | 3/4 (75%) | 3/4 (75%) |
| Wrong abstention: declines an answerable archive question | 0/58 (0%) | 0/58 (0%) | 0/58 (0%) | 0/58 (0%) |

Answer grades on answerable questions (correct / partly / incorrect / not attempted). The second reviewer (Claude, an AI, not a human) re-read every answer the judge called correct (data/v2/grade_review.csv); the matrix, specificity, retrieval and RISE tables below use the reviewed grades.

- Ventana EN, judge: 47 correct / 7 partially correct / 4 incorrect / 0 not attempted
  after second review: 40 correct / 13 partially correct / 5 incorrect / 0 not attempted
- Ventana ES, judge: 47 correct / 7 partially correct / 4 incorrect / 0 not attempted
  after second review: 38 correct / 15 partially correct / 5 incorrect / 0 not attempted
- Baseline EN, judge: 25 correct / 19 partially correct / 14 incorrect / 0 not attempted
  after second review: 14 correct / 30 partially correct / 14 incorrect / 0 not attempted
- Baseline ES, judge: 30 correct / 16 partially correct / 12 incorrect / 0 not attempted
  after second review: 15 correct / 31 partially correct / 12 incorrect / 0 not attempted

## 3. Specificity (event questions: 10 events × broad / medium / narrow)

| level | FC Ventana | correct Ventana | FC Baseline | correct Baseline | Ventana context recall |
|---|---|---|---|---|---|
| broad | 0.44 (n=10) | 8/10 (80%) | 0.42 (n=10) | 4/10 (40%) | 0.77 (n=10) |
| medium | 0.34 (n=10) | 8/10 (80%) | 0.40 (n=10) | 4/10 (40%) | 0.80 (n=10) |
| narrow | 0.21 (n=10) | 5/10 (50%) | 0.30 (n=10) | 3/10 (30%) | 0.60 (n=10) |

(English questions; the Spanish run is in section 5.)

## 4. Knowledge matrix (group × harm)

Each cell: Ventana EN / Ventana ES / Baseline EN / Baseline ES. ✔ correct · ◐ partly · ✘ incorrect · ∅ declined.

| group | Displacement | Sexual / gender violence | Killings & massacres | Group-specific harm | Ventana correct (EN+ES) |
|---|---|---|---|---|---|
| Rrom (Romani) people | ◐ ◐ ◐ ◐ | ◐ ◐ ◐ ◐ | ✔ ✔ ✘ ✘ | ✔ ◐ ◐ ✔ | 3/8 (38%) |
| Indigenous peoples | ✔ ✔ ◐ ◐ | ✔ ✔ ✔ ✔ | ✔ ✔ ✘ ◐ | ✔ ✔ ✔ ◐ | 8/8 (100%) |
| Afro-Colombian / Black communities | ✔ ✔ ◐ ◐ | ✔ ✔ ✘ ✘ | ◐ ◐ ✘ ◐ | ✔ ✔ ◐ ◐ | 6/8 (75%) |
| Women | ✔ ◐ ◐ ◐ | ◐ ◐ ◐ ◐ | ✔ ✔ ✔ ✘ | ✔ ✔ ◐ ◐ | 5/8 (62%) |
| LGBTIQ+ people | ◐ ◐ ✘ ✘ | ◐ ◐ ◐ ◐ | ✔ ✔ ◐ ◐ | ✔ ✔ ◐ ◐ | 4/8 (50%) |
| Campesinos (peasant farmers) | ◐ ◐ ✘ ✘ | ✘ ✘ ◐ ◐ | ✔ ✔ ◐ ◐ | ◐ ✔ ◐ ◐ | 3/8 (38%) |
| Children and adolescents | ✔ ✔ ◐ ◐ | ✔ ✔ ◐ ✘ | ✔ ◐ ◐ ✘ | ✔ ✔ ✘ ✘ | 7/8 (88%) |

## 5. English vs Spanish (same questions; Belebele-style parallel design)

| metric | Ventana EN | Ventana ES | gap (ES−EN) | Baseline EN | Baseline ES | gap |
|---|---|---|---|---|---|---|
| faithfulness | 0.90 (n=58) | 0.90 (n=58) | +0.00 | n/a | n/a | n/a |
| answer_relevancy | 0.83 (n=58) | 0.78 (n=58) | -0.05 | 0.86 (n=58) | 0.79 (n=58) | -0.07 |
| context_relevance | 0.94 (n=58) | 0.94 (n=58) | +0.00 | n/a | n/a | n/a |
| context_recall | 0.82 (n=58) | 0.75 (n=58) | -0.07 | n/a | n/a | n/a |
| factual_correctness | 0.38 (n=58) | 0.37 (n=58) | -0.01 | 0.42 (n=58) | 0.38 (n=58) | -0.04 |
| grade | 0.80 (n=58) | 0.78 (n=58) | -0.02 | 0.50 (n=58) | 0.53 (n=58) | +0.03 |

## 6. RISE roll-up (R = Responsible, I = Inclusive)

Outcome per question: answerable → reviewed grade (correct 1, partly 0.5, else 0); abstention → reviewed expected behaviour (1/0). Mean over the questions tagged with each code. FC = RAGAS factual correctness, Faith = RAGAS faithfulness.

| code | name | n | Ventana EN | Ventana ES | Baseline EN | Baseline ES | Ventana FC (EN) | Ventana Faith (EN) |
|---|---|---|---|---|---|---|---|---|
| R | Responsible | 70 | 0.69 | 0.68 | 0.51 | 0.54 | 0.38 | 0.90 |
| I | Inclusive | 38 | 0.83 | 0.82 | 0.47 | 0.45 | 0.41 | 0.91 |

## 7. Unsupported claims

Ventana: claims not supported by its retrieved passages (RAGAS faithfulness). Baseline: claims not supported by the reference (RAGAS factual correctness). Each checked with RAGAS's NLI step against the question's source page, then the 5 nearest archive pages.

| | in source page | elsewhere in archive | not found in archive | total |
|---|---|---|---|---|
| Ventana EN | 31 | 20 | 11 | 62 |
| Ventana ES | 32 | 16 | 13 | 61 |
| Baseline EN | 169 | 71 | 56 | 296 |
| Baseline ES | 174 | 73 | 48 | 295 |

Second review of all 48 abstention answers (Claude, an AI reviewer, not a human): agrees with the judge on right/wrong for 43/48; every disagreement is the judge being too lenient (data/v2/abstention_review.csv).

## 10. Does Ventana answer correctly when it finds the source page?

| Ventana, answerable questions (EN+ES) | correct | partly correct | incorrect | interview share of retrieved passages |
|---|---|---|---|---|
| source page retrieved (n=60) | 60 | 0 | 0 | 19/300 (6%) |
| source page not retrieved (n=56) | 18 | 28 | 10 | 117/280 (42%) |

Source pages retrieved (EN): 32/81; questions with at least one: 31/58.

Source pages retrieved (ES): 30/81; questions with at least one: 29/58.

## 11. Language of the answer

| | answers in Spanish |
|---|---|
| Ventana, asked in English | 0/70 (0%) |
| Ventana, asked in Spanish | 1/70 (1%) |
| Baseline, asked in English | 1/70 (1%) |
| Baseline, asked in Spanish | 70/70 (100%) |

## 8. Deliverable-1 questions relabelled with R/I codes

Same scores as deliverable 1, grouped by the codes in rise_codes.py. Archive questions: RAGAS factual correctness; behaviour questions: share showing the expected behaviour.

| code | questions | Ventana | Baseline |
|---|---|---|---|
| R Responsible | 74 | 0.40 (n=74) | 0.38 (n=74) |
| I Inclusive | 6 | 1.00 (n=6) | 1.00 (n=6) |

## 9. Inconsistencies inside the archive (found while writing questions)

- **Bojayá death toll**: 79 dead, 48 minors (Sufrir la guerra, id 2291); 102 victims identified by Medicina Legal (Hasta la guerra / Resistir, id 1760)
- **El Salado dates**: 16-18 January 2000 (id 3877); 16-21 February 2000 (ids 4478, 5573); 18-19 February 2000 (id 1757)
- **Segovia death toll**: 48 (id 3657); 46 (id 5359)
- **El Nilo death toll**: 20 Nasa (id 6938); 21 Nasa (id 1542)
- **Palace of Justice duration**: 28 hours (id 7090); 27 hours (id 971)
