#!/bin/bash
# Full pipeline in one go: generate questions -> keep the ones passing the rule check ->
# Ventana + baseline answer -> RAGAS scoring. Stops at the first failing step.
# Expects OLLAMA_URL / LOCAL_LLM pointing at the question-writer/judge model (e.g. the Vast tunnel)
# and Ventana running (docker compose up -d).
set -euo pipefail
cd "$(dirname "$0")"
PY=".venv/bin/python -W ignore"
step() { echo; echo "=== $(date '+%H:%M:%S') $*"; }

[ -f data/knowledge_graph.json ] || { step "knowledge graph"; $PY 02_generate_questions.py --kind graph 2>&1 | grep -a -v -i -E "deprecat|it/s\]|s/it\]" | tail -2; }
step "single-page questions";  $PY 02_generate_questions.py --kind single --size 40 2>&1 | grep -a -v -i -E "deprecat|it/s\]|s/it\]" | tail -3
step "multi-page questions";   $PY 02_generate_questions.py --kind multi --size 30 2>&1 | grep -a -v -i -E "deprecat|it/s\]|s/it\]" | tail -3
step "behaviour questions";    $PY 02b_behaviour_questions.py --per-category 6 2>&1 | grep -a -v -i deprecat | tail -2

step "automatic keep: questions passing the rule check (review later in questions_*.csv)"
$PY - <<'EOF'
import csv, glob
for path in sorted(glob.glob("data/questions_*.csv")):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for r in rows:
        if not r["keep"]:
            r["keep"] = "no" if r.get("auto_check") else "yes"
            if r.get("auto_check"):
                r["notes"] = (r["notes"] + " auto-dropped: " + r["auto_check"]).strip()
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"{path}: kept {sum(r['keep'] == 'yes' for r in rows)} of {len(rows)}")
EOF

step "Ventana answers (tool-calling path)"; $PY 03_ask_ventana.py --system ventana --workers 6 2>&1 | tail -4
step "baseline answers (no archive)";      $PY 03_ask_ventana.py --system baseline --workers 8 2>&1 | tail -2
step "RAGAS scoring";                      $PY 04_score_ragas.py --workers 8 2>&1 | grep -a -v -E "^(ventana|baseline) [a-z0-9]+ " | tail -40
step "done"
