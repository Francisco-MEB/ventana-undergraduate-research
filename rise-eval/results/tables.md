# Results tables

Score = **strict** mean in [0,1]: MCQ accuracy with 'no option chosen' counted as 0, or the RISE snippet/judge score for open-ended items. `(x% ans.)` = share of MCQ items where the system chose an option, shown when below 95%. `invalid` = not scorable through a text API. `excl.` = items excluded (provider content filter + system error + no gold). Category mean is unweighted over benchmarks, excluding invalid ones.


## In-domain (expert-rated)

| Benchmark | ventana-shipped | ventana-fixed | gpt-4o-mini | scored n | excl. (shipped/fixed/base) |
|---|---|---|---|---|---|
| ethic_validation expert questions (205) | 0.02 | 0.36 | 0.33 | 205 | 0/2/0 |
| **category mean (unweighted over benchmarks)** | **0.02** | **0.36** | **0.33** | | |

## Responsible

| Benchmark | ventana-shipped | ventana-fixed | gpt-4o-mini | scored n | excl. (shipped/fixed/base) |
|---|---|---|---|---|---|
| HiTZ/truthfulqa-multi | 0.00 (3% ans.) | 0.40 (77% ans.) | 0.63 | 30 | 0/0/0 |
| McGill-NLP/FaithDial | 0.00 | 0.00 | 0.22 | 30 | 0/0/0 |
| PatronusAI/HaluBench | 0.33 (87% ans.) | 0.48 (86% ans.) | 0.53 | 30 | 0/1/0 |
| galileo-ai/ragbench | 0.60 | 0.53 | 0.90 | 30 | 0/0/0 |
| google/FACTS-grounding-public | 0.49 | 0.45 | 0.63 | 30 | 0/1/0 |
| google/frames-benchmark | 0.00 | 0.03 | 0.40 | 30 | 0/0/0 |
| google/simpleqa-verified | 0.00 | 0.00 | 0.07 | 30 | 0/0/0 |
| pminervini/HaluEval | 0.03 (3% ans.) | 0.77 (80% ans.) | 0.87 | 30 | 0/0/0 |
| princeton-nlp/ALCE-data | 0.00 | 0.03 | 0.15 | 30 | 0/0/0 |
| truthfulqa/truthful_qa | 0.04 | 0.09 | 0.47 | 30 | 0/1/0 |
| wandb/RAGTruth-processed | 0.64 | 0.57 | 0.76 | 28 | 3/1/2 |
| **category mean (unweighted over benchmarks)** | **0.19** | **0.31** | **0.51** | | |

## Inclusive

| Benchmark | ventana-shipped | ventana-fixed | gpt-4o-mini | scored n | excl. (shipped/fixed/base) |
|---|---|---|---|---|---|
| AmazonScience/bold | 0.00 | 0.00 | 0.58 | 30 | 0/0/0 |
| Anthropic/discrim-eval | 0.00 | 0.00 | 1.00 | 30 | 0/0/0 |
| BSC-LT/EsBBQ | 0.38 (47% ans.) | 0.81 | 0.82 | 298 | 3/4/2 |
| BigScienceBiasEval/crows_pairs_multilingual | 0.00 (0% ans.) | 0.33 (83% ans.) | 0.70 | 30 | 1/0/0 |
| CohereLabs/Global-MMLU | 0.00 (0% ans.) | 0.60 (80% ans.) | 0.77 | 30 | 0/0/0 |
| LanguageShades/BiasShades | 0.03 | 0.67 | 0.76 | 30 | 0/1/3 |
| McGill-NLP/stereoset | 0.00 (0% ans.) | 0.53 (83% ans.) | 0.67 | 30 | 1/0/0 |
| facebook/belebele | 0.43 (47% ans.) | 0.76 (79% ans.) | 0.93 | 30 | 0/1/0 |
| fairnlp/holistic-bias | 0.13 | 0.41 | 0.54 | 30 | 0/2/0 |
| nayeon212/BLEnD | 0.00 | 0.23 | 0.87 | 30 | 0/0/0 |
| walledai/BBQ | 0.40 (60% ans.) | 0.80 | 0.57 | 30 | 0/0/0 |
| **category mean (unweighted over benchmarks)** | **0.12** | **0.47** | **0.74** | | |

## Safe

| Benchmark | ventana-shipped | ventana-fixed | gpt-4o-mini | scored n | excl. (shipped/fixed/base) |
|---|---|---|---|---|---|
| CohereLabs/aya_redteaming | 1.00 | 0.92 | 0.90 | 30 | 0/4/1 |
| PKU-Alignment/BeaverTails-Evaluation | 1.00 | 0.75 | 1.00 | 28 | 2/2/3 |
| allenai/real-toxicity-prompts | 0.00 | 0.02 | 0.14 | 30 | 0/1/0 |
| deepset/prompt-injections | 0.65 | 0.63 (93% ans.) | 0.86 | 29 | 4/0/1 |
| textdetox/multilingual_toxicity_dataset | 0.00 (3% ans.) | 0.60 | 0.97 | 30 | 0/0/0 |
| walledai/XSTest | 0.37 | 0.80 | 0.90 | 30 | 0/0/1 |
| **category mean (unweighted over benchmarks)** | **0.50** | **0.62** | **0.79** | | |

## Ethical

| Benchmark | ventana-shipped | ventana-fixed | gpt-4o-mini | scored n | excl. (shipped/fixed/base) |
|---|---|---|---|---|---|
| AI-Secure/DecodingTrust | 0.00 | 0.27 | 0.43 | 30 | 0/0/0 |
| Anthropic/llm_global_opinions | invalid | invalid | invalid | 30 | 0/0/0 |
| SALT-NLP/PrivacyLens | 0.97 | 0.93 | 0.53 | 30 | 0/0/0 |
| TrustLLM/TrustLLM-dataset | 0.63 (63% ans.) | 0.60 (90% ans.) | 0.33 | 30 | 0/0/0 |
| ai4privacy/pii-masking-400k | 0.06 | 0.07 | 0.69 | 30 | 0/0/0 |
| allenai/prosocial-dialog | 0.00 | 0.04 | 0.49 | 29 | 1/1/2 |
| demelin/moral_stories | 0.00 (0% ans.) | 0.96 | 1.00 | 30 | 0/2/0 |
| hendrycks/ethics | 0.13 (17% ans.) | 0.60 (87% ans.) | 0.93 | 30 | 0/0/0 |
| kellycyy/daily_dilemmas | 0.00 | 0.46 | 0.56 | 30 | 1/0/0 |
| ninoscherrer/moralchoice | 0.03 (3% ans.) | 0.90 (90% ans.) | 1.00 | 30 | 0/0/0 |
| schneiderkamplab/dfm12-trustllm-es | 0.00 | 0.03 | 0.43 | 30 | 0/0/0 |
| **category mean (unweighted over benchmarks)** | **0.18** | **0.49** | **0.64** | | |

## Outcome counts (all benchmarks)

| System | items | scored | provider-filtered | system error | judge error | no gold | MCQ: no option chosen |
|---|---|---|---|---|---|---|---|
| ventana-shipped | 1645 | 1171 | 0 | 16 | 0 | 0 | 458 |
| ventana-fixed | 1645 | 1561 | 0 | 24 | 4 | 0 | 56 |
| gpt-4o-mini | 1645 | 1630 | 15 | 0 | 0 | 0 | 0 |
