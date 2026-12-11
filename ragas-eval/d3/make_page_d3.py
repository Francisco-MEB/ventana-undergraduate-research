"""Deliverable 3 page: report + every figure and text question with all 8 answers (4 chatbots x EN/ES), the figure
image beside each figure question, grades with the judge's reasons, key facts, RAGAS scores and retrieval.

Writes page/d3/index.html and page/d3/fig/<figure_id>.jpg (the 175 test figures, resized). Publish the folder.
Run:  .venv/bin/python d3/make_page_d3.py
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import markdown
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from make_page import CSS, GRADE_CLS, PLAIN, e  # noqa: E402  (same look as the D1/D2 pages)

D3, V2 = ROOT / "data" / "d3", ROOT / "data" / "v2"
OUT = ROOT / "page" / "d3"
SYSTEMS = [("ventana", "Ventana today"), ("ventana_qa", "+ Q-A index"), ("ventana_vision", "+ Q-A + pictures"), ("baseline", "Base model")]
SHORT = {"ventana": "Today", "ventana_qa": "Q-A", "ventana_vision": "Pictures", "baseline": "Base"}
METRIC = {"faithfulness": "Faithfulness", "answer_relevancy": "Answer relevance", "factual_correctness": "Factual correctness",
          "factual_correctness_recall": "Factual correctness (recall mode)", "context_recall": "Context recall",
          "context_relevance": "Context relevance"}
TYPE = {"chart": "Chart", "map": "Map", "table": "Table", "photo": "Photo", "text": "Text"}

JS = r"""
(function(){
  const tabs=[...document.querySelectorAll('nav.tabs a')], secs=[...document.querySelectorAll('main section')];
  function show(id){ if(!document.getElementById(id)) id=START;
    secs.forEach(s=>s.hidden=s.id!==id); tabs.forEach(a=>a.setAttribute('aria-current', a.getAttribute('href')==='#'+id?'page':'false')); }
  tabs.forEach(a=>a.addEventListener('click',ev=>{ev.preventDefault(); const id=a.getAttribute('href').slice(1); history.replaceState(null,'','#'+id); show(id); window.scrollTo(0,0);}));
  show((location.hash||'#'+START).slice(1));
  document.querySelectorAll('[data-list]').forEach(box=>{
    const cards=[...box.querySelectorAll('.card')], btns=[...box.querySelectorAll('[data-f]')],
          inp=box.querySelector('input'), cnt=box.querySelector('.count'); let f='all';
    function apply(){ const q=(inp&&inp.value||'').toLowerCase().trim(); let n=0;
      cards.forEach(c=>{ const okF = f==='all' || (c.dataset.tags||'').split(' ').includes(f);
        const okQ = !q || (c.dataset.search||'').includes(q); c.hidden=!(okF&&okQ); if(!c.hidden) n++; });
      if(cnt) cnt.textContent=n+' shown'; }
    btns.forEach(b=>b.addEventListener('click',()=>{ f=b.dataset.f; btns.forEach(x=>x.setAttribute('aria-pressed', x===b?'true':'false')); apply(); }));
    if(inp) inp.addEventListener('input',apply); apply();
  });
})();
"""

EXTRA_CSS = """
.fig{max-width:100%;max-height:520px;border:1px solid var(--line);border-radius:6px;display:block;margin:8px 0;background:#fff}
.ans{display:grid;grid-template-columns:1fr;gap:4px}
table.sc td.n{font-variant-numeric:tabular-nums}
"""


def load(p: Path) -> list:
    return [json.loads(x) for x in open(p, encoding="utf-8")] if p.exists() else []


def num(v):
    return "–" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v))


def figure_images(qids_figs: dict) -> None:
    (OUT / "fig").mkdir(parents=True, exist_ok=True)
    for fid in set(qids_figs.values()):
        src = D3 / "figures_jpg" / f"{fid}.jpg"
        dst = OUT / "fig" / f"{fid}.jpg"
        if src.exists() and not dst.exists():
            im = Image.open(src).convert("RGB")
            im.thumbnail((1100, 1100))
            im.save(dst, quality=78)


def cards(rows: list, es_q: dict, part: str) -> list:
    by = defaultdict(dict)
    for r in rows:
        if r["set"] == "d3" and ((r["type"] == "text") == (part == "text")):
            by[r["qid"]][(r["system"], r["lang"])] = r
    out = []
    for qid in sorted(by, key=lambda q: (by[q].get(("ventana", "en"), {}).get("type", ""), q)):
        v = by[qid]
        en = v.get(("ventana", "en")) or next(iter(v.values()))
        esq = es_q.get(qid, {})
        badges, tags = [], [en["type"]]
        for s, _ in SYSTEMS:
            for l in ("en", "es"):
                r = v.get((s, l))
                if r:
                    badges.append(f'<span class="pill {GRADE_CLS.get(r["grade"], "")}" title="{e(PLAIN.get(r["grade"], r["grade"]))}">{SHORT[s]} {l.upper()}</span>')
        pv = v.get(("ventana_vision", "en"))
        if pv and pv["grade"] in ("incorrect", "partially_correct"):
            tags.append("pic-miss")
        if en.get("vague_question"):
            tags.append("vague")
        body = [f'<p class="dim">{e(TYPE.get(en["type"], en["type"]))} · book <code>{e(en["book"])}</code>, PDF page {e(en["page"])}'
                + (f' · figure <code>{e(en["figure_id"])}</code>' if en["figure_id"] else "")
                + (" · not fully self-contained (flagged)" if en.get("vague_question") else "")
                + (f' · closest indexed question: similarity {num(en.get("overlap_top_sim"))}' if en.get("overlap_top_sim") is not None else "") + "</p>"]
        if en["figure_id"]:
            body.append(f'<img class="fig" loading="lazy" src="fig/{e(en["figure_id"])}.jpg" alt="Figure {e(en["figure_id"])} from the Final Report">')
        body.append(f'<p class="lab">Question in Spanish (as indexed)</p><p>{e(esq.get("question", ""))}</p>')
        body.append(f'<p class="lab">Reference answer</p><p>{e(en["reference_answer"])}<br><span class="dim">{e(esq.get("reference_answer", ""))}</span></p>')
        for s, name in SYSTEMS:
            for l in ("en", "es"):
                r = v.get((s, l))
                if not r:
                    continue
                inner = [f'<pre class="txt">{e(r["answer"])}</pre>',
                         f'<p><strong>AI judge:</strong> <span class="pill {GRADE_CLS.get(r["grade"], "")}">{e(PLAIN.get(r["grade"], r["grade"]))}</span> {e(r["grade_reason"])}</p>']
                rows_ = [("Key facts covered", r["keyfacts"])] + [(METRIC[m], r["scores"].get(m)) for m in METRIC if m in r["scores"]]
                if s != "baseline":
                    rows_.append(("Exact source page retrieved" if part == "text" else "Right figure retrieved",
                                  ("yes" if r["source_page_found"] else "no") if part == "text" else ("n/a (no figures in index)" if s == "ventana" else ("yes" if r["figure_found"] else "no"))))
                inner.append('<div class="tw"><table class="sc"><tbody>' + "".join(f"<tr><th>{e(k)}</th><td class='n'>{e(num(x))}</td></tr>" for k, x in rows_) + "</tbody></table></div>")
                if r["retrieved"]:
                    inner.append('<p class="dim">Retrieved: ' + "; ".join(e(f'{str(p.get("title") or "")[:70]} p.{p.get("page")}') for p in r["retrieved"]) + "</p>")
                body.append(f'<details class="psg"{" open" if (s, l) == (("ventana_vision" if part != "text" else "ventana"), "en") else ""}><summary><strong>{name} · {l.upper()}</strong> '
                            f'<span class="pill {GRADE_CLS.get(r["grade"], "")}">{e(PLAIN.get(r["grade"], r["grade"]))}</span></summary>{"".join(inner)}</details>')
        search = " ".join([qid, en["question"], esq.get("question", ""), en["reference_answer"], en["book"]]).lower()
        out.append(f'<details class="card q" data-tags="{" ".join(tags)}" data-search="{e(search)}"><summary><span class="qid">{e(qid)}</span>'
                   f'<span class="tag">{e(TYPE.get(en["type"], en["type"]))}</span><span class="qq">{e(en["question"])}</span>'
                   f'<span class="badges">{"".join(badges)}</span></summary><div class="body">{"".join(body)}</div></details>')
    return out


def main() -> None:
    rows = load(D3 / "judged.jsonl")
    es_q = {q["qid"]: q for q in csv.DictReader(open(V2 / "questions_d3_es.csv", encoding="utf-8"))}
    figure_images({r["qid"]: r["figure_id"] for r in rows if r["set"] == "d3" and r["figure_id"]})
    fig_cards, text_cards = cards(rows, es_q, "figure"), cards(rows, es_q, "text")
    report = markdown.markdown((ROOT / "REPORT_D3.md").read_text(encoding="utf-8"), extensions=["tables", "fenced_code"])
    legend = ('<p class="intro">Each question was asked to four chatbots in English and Spanish. The coloured tags are the '
              'eight grades: <span class="pill ok">correct</span> <span class="pill drop">partly correct or said it '
              "doesn't know</span> <span class=\"pill bad\">wrong</span>. Today = Ventana today, Q-A = + Q-A index, "
              "Pictures = + Q-A + pictures, Base = base model. Open a question for the figure, the reference answer, "
              "all eight answers, the judge's reasons, scores and what each chatbot retrieved.</p>")
    fbtn = "".join(f'<button type="button" data-f="{k}" aria-pressed="{"true" if k == "all" else "false"}">{e(v)}</button>'
                   for k, v in (("all", "All 175"), ("chart", "Charts"), ("map", "Maps"), ("table", "Tables"), ("photo", "Photos"),
                                ("pic-miss", "Picture version not fully right")))
    tbtn = "".join(f'<button type="button" data-f="{k}" aria-pressed="{"true" if k == "all" else "false"}">{e(v)}</button>'
                   for k, v in (("all", "All 169"), ("vague", "Not fully self-contained (47)")))
    schema = ("<h3>Fields in judged.jsonl</h3><ul>"
              "<li><code>set</code>: d3 (held-out benchmark) or d2 (the 70 Deliverable 2 questions)</li>"
              "<li><code>system</code>: ventana (today), ventana_qa (+ Q-A index), ventana_vision (+ Q-A + pictures), baseline</li>"
              "<li><code>lang</code>, <code>qid</code>, <code>type</code> (text / chart / map / table / photo), <code>question</code>, <code>reference_answer</code>, <code>answer</code></li>"
              "<li><code>grade</code> (correct / partially_correct / incorrect / not_attempted), <code>grade_value</code> (1 / 0.5 / 0), <code>grade_reason</code>: the judge's grade and reason</li>"
              "<li><code>keyfacts</code>: share of the reference answer's key facts stated in the answer</li>"
              "<li><code>scores</code>: RAGAS faithfulness, answer relevance, factual correctness (and its recall mode)</li>"
              "<li><code>source_page_found</code>, <code>figure_found</code>, <code>retrieved</code>: retrieval</li>"
              "<li><code>vague_question</code>, <code>overlap_top_sim</code>, <code>overlap_same_source</code>: question checks</li></ul>")
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ventana Picture Benchmark</title>
<meta name="claude:search" content="A research report benchmarking a retrieval chatbot on questions about the charts, maps, tables, photos and text of a truth commission's final report. Readers browse the findings, then open each question to see the figure, the reference answer and eight graded answers from four chatbot versions in English and Spanish. Styled like an academic evaluation report with filterable question cards.">
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Source+Sans+3:wght@400;600&family=Source+Serif+4:opsz,wght@8..60,600&display=swap">
<style>{CSS}{EXTRA_CSS}</style></head><body>
<header class="top"><div class="wrap">
<div class="eyebrow">Ventana a la Verdad · Deliverable 3 · Picture benchmark · December 2026</div>
<h1>Ventana Picture Benchmark</h1>
<p class="lede">344 held-out questions about the charts, maps, tables, photos and text of the Truth Commission's Final Report,
asked in English and Spanish to today's Ventana, Ventana with the paper's question-answer index, Ventana that can see the
figures, and the base model, then graded by the same judge as Deliverables 1 and 2.</p>
</div></header>
<nav class="tabs" aria-label="Sections"><div class="wrap">
<a href="#report">Report</a><a href="#figures">Figure questions</a><a href="#text">Text questions</a><a href="#data">Data &amp; method</a>
</div></nav>
<main><div class="wrap">
<section id="report"><div class="md">{report}</div></section>
<section id="figures" hidden data-list><h2>Figure questions: every figure, eight answers each</h2>{legend}
<div class="filters">{fbtn}<input type="search" placeholder="Search figure questions" aria-label="Search figure questions"><span class="count"></span></div>
{"".join(fig_cards)}</section>
<section id="text" hidden data-list><h2>Text questions: eight answers each</h2>{legend}
<div class="filters">{tbtn}<input type="search" placeholder="Search text questions" aria-label="Search text questions"><span class="count"></span></div>
{"".join(text_cards)}</section>
<section id="data" hidden><h2>Data and method</h2>
<p class="intro">Files published with this page: <a href="judged.jsonl">judged.jsonl</a> (one record per question × chatbot × language,
{len(rows)} records), <a href="tables.json">tables.json</a> (every number in the report), <a href="recheck.json">recheck.json</a>
(the 30 re-checked grades), <a href="review.json">review.json</a> (the review of the figure test questions).
The code is in <code>ragas-eval/d3/</code> (10 ingest the books, 11 write question-answer pairs, 12 hold out the test set,
13 build the indexes, 14 overlap check, 15 tables) and the Ventana switches in <code>rag-api</code>
(<code>RETRIEVAL_MODE=qa</code>, <code>VISION=on</code>).</p>{schema}</section>
</div></main>
<script>const START="report";{JS}</script>
</body></html>
"""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    for f, src in (("judged.jsonl", D3 / "judged.jsonl"), ("tables.json", D3 / "tables.json"), ("recheck.json", D3 / "recheck.json"),
                   ("review.json", D3 / "review.json")):
        (OUT / f).write_bytes(src.read_bytes())
    print(f"wrote {OUT / 'index.html'} ({(OUT / 'index.html').stat().st_size / 1e6:.1f} MB): {len(fig_cards)} figure + {len(text_cards)} text cards")


if __name__ == "__main__":
    main()
