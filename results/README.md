# Results

The final questions, answers and grades of each deliverable, copied from `ragas-eval/data/` (which is not in the
repository because the scripts rebuild it). The same records are on each deliverable's report page.

| Folder | Files |
|---|---|
| `d1/` | `full_results.csv`: every question with Ventana's and the base model's RAGAS scores and grades. `answers_ventana.jsonl`, `answers_baseline.jsonl`: the full answers (Ventana's with its retrieved passages). |
| `d2/` | `questions_en.csv`, `questions_es.csv`: the 70 questions with reference answers and R/I tags. `judged.jsonl` (full) and `judged.csv` (flat): one record per question × chatbot × language, with every score, claim verdict and grade; fields in `SCHEMA.md`. `grade_review.csv`, `abstention_review.csv`: the second review of the grades. `summary_v2.md`: all tables. |
| `d3/` | `questions_d3_en.csv`, `questions_d3_es.csv`: the 344 held-out questions. `judged.jsonl`: one record per question × chatbot × language (4 chatbots), with the grade and reason, key-fact score, RAGAS scores and retrieval. `tables.json`, `summary_d3.md`: all tables. `recheck.json`: the 30 re-checked grades. `review.json`: the review of the figure questions. `overlap.jsonl`: similarity of each test question to the indexed questions. `text_vague.json`: text questions flagged as not self-contained. |
