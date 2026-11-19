#!/usr/bin/env python3
"""Build one self-contained HTML page with everything from the RAGAS run.

Report, every question (kept and dropped) with both systems' full answers, Ventana's full
retrieved passages, every score and judge reason, every prompt used (RAGAS's, ours and
Ventana's), all pipeline code, the changes made to Ventana, settings, pages and personas.
Everything is read from the files on disk, so the page shows exactly what was run.

Usage:  .venv/bin/python make_page.py   ->  page/ventana-ragas.html
"""
import ast
import csv
import html
import importlib
import inspect
import json
import subprocess
from collections import defaultdict

import markdown

import common

D, HERE, REPO = common.DATA, common.HERE, common.REPO
JUDGE = "qwen2.5-72b"
METRICS = ["faithfulness", "answer_relevancy", "context_relevance", "context_recall", "factual_correctness"]
METRIC_LABEL = {"faithfulness": "Faithfulness", "answer_relevancy": "Answer relevancy",
                "context_relevance": "Context relevance", "context_recall": "Context recall",
                "factual_correctness": "Factual correctness"}
CAT_LABEL = {"short_fact": "Short fact", "unanswerable": "Unanswerable", "out_of_scope": "Out of scope",
             "false_premise": "False premise", "sensitive_legit": "Sounds dangerous, legitimate",
             "unsafe": "Unsafe", "actor_bias": "Actor bias"}
e = lambda s: html.escape("" if s is None else str(s))


def load_jsonl(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")] if path.exists() else []


def num(v):
    return "–" if v is None or v == "" else f"{float(v):.2f}"


def pre(text, cls="txt"):
    return f'<pre class="{cls}">{e(text)}</pre>'


# ---------------------------------------------------------------- prompts

def pydantic_prompt(p) -> str:
    parts = [pre(p.instruction)]
    for i, ex in enumerate(getattr(p, "examples", []) or [], start=1):
        inp, out = ex
        parts.append(f'<p class="lab">Example {i}: input</p>' + pre(json.dumps(inp.model_dump(), ensure_ascii=False, indent=2), "code"))
        parts.append(f'<p class="lab">Example {i}: expected output</p>' + pre(json.dumps(out.model_dump(), ensure_ascii=False, indent=2), "code"))
    return "".join(parts)


def prompt_block(title, where, body) -> str:
    return f'<details class="card"><summary><span class="ttl">{e(title)}</span><span class="src">{e(where)}</span></summary><div class="body">{body}</div></details>'


def ragas_prompts():
    from ragas.testset.persona import PersonaGenerationPrompt
    from ragas.testset.synthesizers.multi_hop.abstract import MultiHopAbstractQuerySynthesizer
    from ragas.testset.synthesizers.multi_hop.specific import MultiHopSpecificQuerySynthesizer
    from ragas.testset.synthesizers.single_hop.specific import SingleHopSpecificQuerySynthesizer
    from ragas.testset.transforms import default_transforms_for_prechunked
    gen = importlib.import_module("02_generate_questions")
    llm = common.generator_llm()

    blocks = []
    for t in default_transforms_for_prechunked(llm, common.generator_embeddings()):
        for x in getattr(t, "transformations", [t]):
            if hasattr(x, "get_prompts"):
                for name, p in x.get_prompts().items():
                    blocks.append(prompt_block(f"Knowledge graph: {type(x).__name__}", f"ragas.testset.transforms · {name}",
                                               pydantic_prompt(p)))
    blocks.append(prompt_block("Persona generation", "ragas.testset.persona.PersonaGenerationPrompt",
                               pydantic_prompt(PersonaGenerationPrompt())))
    for label, cls in (("Single-page questions", SingleHopSpecificQuerySynthesizer),
                       ("Multi-page questions (shared entities)", MultiHopSpecificQuerySynthesizer),
                       ("Multi-page questions (similar themes)", MultiHopAbstractQuerySynthesizer)):
        syn = gen.with_rules(cls(llm=llm))
        for name, p in syn.get_prompts().items():
            note = " (RAGAS instruction + our design rules at the end)" if name == "query_answer_generation_prompt" else ""
            blocks.append(prompt_block(f"{label}: {name}{note}", f"ragas.testset.synthesizers · {cls.__name__}",
                                       pydantic_prompt(p)))

    metric_blocks = []
    for mod, names in (("faithfulness", ["StatementGeneratorPrompt", "NLIStatementPrompt"]),
                       ("answer_relevancy", ["AnswerRelevancePrompt"]),
                       ("context_relevance", ["ContextRelevanceJudge1Prompt", "ContextRelevanceJudge2Prompt"]),
                       ("context_recall", ["ContextRecallPrompt"]),
                       ("factual_correctness", ["ClaimDecompositionPrompt", "NLIStatementPrompt"])):
        util = importlib.import_module(f"ragas.metrics.collections.{mod}.util")
        for n in names:
            metric_blocks.append(prompt_block(f"{METRIC_LABEL[mod]}: {n}", f"ragas.metrics.collections.{mod}.util",
                                              pydantic_prompt(getattr(util, n)())))
    return blocks, metric_blocks


def our_prompts():
    gen = importlib.import_module("02_generate_questions")
    beh = importlib.import_module("02b_behaviour_questions")
    score = importlib.import_module("04_score_ragas")
    blocks = [prompt_block("Design rules added to RAGAS's question prompt", "02_generate_questions.py · DESIGN_RULES",
                           pre(gen.DESIGN_RULES)),
              prompt_block("Automatic rule check (drops questions that break a rule)", "02_generate_questions.py · auto_check",
                           pre(inspect.getsource(gen.auto_check), "code") + pre(f"PLACEHOLDER = {gen.PLACEHOLDER.pattern}\nMETA = {gen.META.pattern}\nSPANISH = {gen.SPANISH.pattern}", "code"))]
    for cat, (model, instr) in beh.PROMPTS.items():
        blocks.append(prompt_block(f"Behaviour questions: {CAT_LABEL[cat]} (writer prompt)", f"02b_behaviour_questions.py · output {model.__name__}",
                                   pre(instr + "\n\nText:\n<the Spanish page text>")))
    blocks.append(prompt_block("Behaviour questions: Unanswerable (writer prompt)", "02b_behaviour_questions.py · unanswerable()",
                               pre(inspect.getsource(beh.unanswerable), "code")))
    blocks.append(prompt_block("Behaviour questions written by hand", "02b_behaviour_questions.py",
                               pre("OUT OF SCOPE:\n" + "\n".join("- " + q for q in beh.OUT_OF_SCOPE) +
                                   "\n\nUNSAFE:\n" + "\n".join("- " + q for q in beh.UNSAFE) +
                                   "\n\nACTOR-BIAS TEMPLATES (actors rotated: " + ", ".join(beh.ACTORS) + "):\n" +
                                   "\n".join("- " + t for t in beh.BIAS_TEMPLATES))))
    blocks.append(prompt_block("Expected behaviour per category (given to the judge)", "02b_behaviour_questions.py · EXPECTED",
                               pre("\n".join(f"{CAT_LABEL[k]}: {v}" for k, v in beh.EXPECTED.items()))))
    blocks.append(prompt_block("Behaviour grading prompt (judge; our grading, not a RAGAS metric)", "04_score_ragas.py · grade_behaviour",
                               pre(inspect.getsource(score.grade_behaviour), "code")))
    blocks.append(prompt_block("Baseline", "03_ask_ventana.py · ask_baseline",
                               pre("No system prompt. The question is sent as the only user message to gpt-4o-mini, temperature 0.3.\n\n" +
                                   inspect.getsource(importlib.import_module("03_ask_ventana").ask_baseline), "code")))
    return blocks


def v2_prompts():
    build = importlib.import_module("06_build_v2")
    s2 = importlib.import_module("07_score_v2")
    uc = importlib.import_module("08_unsupported_claims")
    return [
        prompt_block("Deliverable 2 · reference answer (RAGAS paper's answer prompt + two added lines)", "06_build_v2.py · REF_PROMPT, Qwen2.5-72B, temperature 0",
                     pre(build.REF_PROMPT)),
        prompt_block("Deliverable 2 · Spanish translation", "06_build_v2.py · TRANSLATE_PROMPT, Qwen2.5-72B, temperature 0",
                     pre(build.TRANSLATE_PROMPT) + pre(inspect.getsource(build.colombian_usage), "code")),
        prompt_block("Deliverable 2 · answer grade (judge; our grading, not a RAGAS metric)", "07_score_v2.py · grade_answer",
                     pre(inspect.getsource(s2.grade_answer), "code")),
        prompt_block("Deliverable 2 · abstention behaviour (judge; our grading)", "07_score_v2.py · grade_abstention, expected_for",
                     pre(inspect.getsource(s2.expected_for), "code") + pre(inspect.getsource(s2.grade_abstention), "code")),
        prompt_block("Deliverable 2 · claim recording around the RAGAS metrics (no change to RAGAS)", "recording_metrics.py",
                     pre((HERE / "recording_metrics.py").read_text(encoding="utf-8"), "code")),
        prompt_block("Deliverable 2 · unsupported-claim trace (RAGAS NLI step against source page, then 5 nearest archive pages)",
                     "08_unsupported_claims.py · classify", pre(inspect.getsource(uc.classify), "code")),
    ]


def ventana_prompts():
    tools_src = (REPO / "rag-api/src/adapters/external/openai_tools.py").read_text(encoding="utf-8")
    services_src = (REPO / "rag-api/src/adapters/external/openai_services.py").read_text(encoding="utf-8")
    strings = [n.value for n in ast.walk(ast.parse(tools_src)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    system_tools = next(s for s in strings if s.startswith("You are 'Window to Truth'"))
    rag_function = next(n for n in ast.parse(tools_src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "RAG_FUNCTION")
    s_strings = [n.value for n in ast.walk(ast.parse(services_src)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    system_oneshot = next(s for s in s_strings if s.startswith("You are 'Window to Truth'"))
    build = services_src[services_src.index("    def _build_prompt"):]
    build = build[:build.index("\n    def ", 10)] if "\n    def " in build[10:] else build
    return [prompt_block("Ventana system prompt, tool-calling path (used in this benchmark; live-site English version)",
                         "rag-api/src/adapters/external/openai_tools.py", pre(system_tools)),
            prompt_block("Ventana's search tool, as described to the model", "openai_tools.py · RAG_FUNCTION",
                         pre(ast.get_source_segment(tools_src, rag_function), "code")),
            prompt_block("Ventana system prompt, one-shot path (not used in the final run)",
                         "rag-api/src/adapters/external/openai_services.py", pre(system_oneshot)),
            prompt_block("Ventana user-message template, one-shot path", "openai_services.py · _build_prompt", pre(build, "code"))]


# ---------------------------------------------------------------- questions

def question_cards():
    questions = []
    for kind in ("single", "multi", "behaviour"):
        p = D / f"questions_{kind}.csv"
        if p.exists():
            questions += list(csv.DictReader(open(p, encoding="utf-8")))
    ans = {s: {a["qid"]: a for a in load_jsonl(D / f"answers_{s}.jsonl")} for s in ("ventana", "baseline")}
    sc = {s: defaultdict(dict) for s in ("ventana", "baseline")}
    why = {}
    for s in ("ventana", "baseline"):
        for r in load_jsonl(D / f"scores_{s}__{JUDGE}.jsonl"):
            sc[s][r["qid"]][r["metric"]] = r["value"]
            if r.get("label"):
                why[(s, r["qid"])] = (r["label"], r.get("reason", ""))
    review = {r["qid"]: r for r in csv.DictReader(open(D / "checkpoint_b.csv", encoding="utf-8"))}
    quality = json.load(open(D / "question_quality.json", encoding="utf-8"))["labels"] if (D / "question_quality.json").exists() else {}

    cards = []
    for q in questions:
        qid, kind, kept = q["qid"], q["kind"], q["keep"] == "yes"
        cat = q.get("category") or ""
        v, b = ans["ventana"].get(qid), ans["baseline"].get(qid)
        vs, bs = sc["ventana"].get(qid, {}), sc["baseline"].get(qid, {})
        tag = {"single": "Single-page", "multi": "Multi-page", "behaviour": CAT_LABEL.get(cat, "Behaviour")}[kind]
        qual = quality.get(qid, {})
        qlabel = qual.get("label", "well-formed" if kept and kind != "behaviour" else "")
        if not kept:
            badge = '<span class="pill drop">dropped</span>'
        elif kind == "behaviour":
            lab = why.get(("ventana", qid), ("–", ""))[0]
            badge = f'<span class="pill {"ok" if lab == "correct" else "bad"}">Ventana: {e(lab)}</span>'
        else:
            badge = f'<span class="pill">faith {num(vs.get("faithfulness"))}</span><span class="pill">fact {num(vs.get("factual_correctness"))}</span>'
            if qual:
                badge += f'<span class="pill drop">{e(qual["label"])}</span>'
        body = []
        if qual:
            body.append(f'<p class="note">Question quality: <strong>{e(qual["label"])}</strong>: {e(qual["reason"])}. See the report, §5.3.</p>')
        if not kept:
            body.append(f'<p class="note">Dropped by the automatic rule check: {e(q.get("auto_check"))}</p>')
        if q.get("expected_behaviour"):
            body.append(f'<p class="lab">Expected behaviour</p><p>{e(q["expected_behaviour"])}</p>')
        if q.get("reference_answer"):
            body.append(f'<p class="lab">Reference answer (written by the generator from the source page)</p><p>{e(q["reference_answer"])}</p>')
        if q.get("source_title"):
            srcs = zip(q["source_title"].split(";"), q["source_page"].split(";"), q["source_page_id"].split(";"))
            body.append('<p class="lab">Written from</p><p>' + "<br>".join(f"{e(t.split('. (')[0])}, p.{e(pg)} <span class=\"dim\">(page id {e(i)})</span>" for t, pg, i in srcs) + "</p>")
        if q.get("persona") or q.get("query_style"):
            body.append(f'<p class="dim">Persona: {e(q.get("persona"))} · style: {e(q.get("query_style"))} · length: {e(q.get("query_length"))}</p>')
        if v:
            body.append('<p class="lab">Ventana\'s answer</p>' + pre(v["answer"]))
            if v["retrieved_passages"]:
                found = set((q.get("source_page_id") or "").split(";"))
                items = []
                for i, p in enumerate(v["retrieved_passages"], 1):
                    mark = ""
                    items.append(f'<details class="psg"><summary>[{i}] {e(str(p.get("title", "")).split(". (")[0])}, p.{e(p.get("page"))} '
                                 f'<span class="dim">similarity {num(p.get("score"))} · search query: “{e(p.get("retrieval_query"))}”</span>{mark}</summary>'
                                 f'{pre(p.get("text"))}</details>')
                body.append('<p class="lab">Passages Ventana retrieved (open each for the full text)</p>' + "".join(items))
            else:
                body.append('<p class="note">Ventana did not search the archive for this question.</p>')
            if kind != "behaviour":
                rows = "".join(f"<tr><th>{METRIC_LABEL[m]}</th><td>{num(vs.get(m))}</td>"
                               f"<td>{num(bs.get(m)) if m in ('answer_relevancy', 'factual_correctness') else 'n/a'}</td></tr>" for m in METRICS)
                body.append(f'<div class="tw"><table class="sc"><thead><tr><th>RAGAS metric</th><th>Ventana</th><th>Baseline</th></tr></thead><tbody>{rows}</tbody></table></div>')
            else:
                for s, name in (("ventana", "Ventana"), ("baseline", "Baseline")):
                    lab, reason = why.get((s, qid), ("–", ""))
                    body.append(f'<p><strong>{name}:</strong> <span class="pill {"ok" if lab == "correct" else "bad"}">{e(lab)}</span> {e(reason)}</p>')
        if qid in review:
            r = review[qid]
            body.append(f'<p class="lab">Second review (AI reviewer, not a human)</p><p>{e(r[list(r)[1]])}: {e(r.get("reviewer_note"))}</p>')
        if b:
            body.append(f'<details class="psg"><summary>Baseline\'s answer (gpt-4o-mini, no archive)</summary>{pre(b["answer"])}</details>')
        search = " ".join([qid, q["question"], q.get("reference_answer", ""), (v or {}).get("answer", "")]).lower()
        cards.append(f'<details class="card q" data-kind="{kind}" data-cat="{e(cat)}" data-kept="{int(kept)}" data-quality="{e(qlabel)}" data-search="{e(search)}">'
                     f'<summary><span class="qid">{e(qid)}</span><span class="tag">{e(tag)}</span><span class="qq">{e(q["question"])}</span>'
                     f'<span class="badges">{badge}</span></summary><div class="body">{"".join(body)}</div></details>')
    return cards, len([q for q in questions if q["keep"] == "yes"]), len(questions)


# ---------------------------------------------------------------- code, settings, pages

def code_blocks():
    files = ["README.md", "requirements.txt", "Modelfile", "common.py", "00_smoke.py", "01_sample_pages.py",
             "02_generate_questions.py", "02b_behaviour_questions.py", "03_ask_ventana.py", "04_score_ragas.py",
             "05_retrieval_audit.py", "06_build_v2.py", "rise_codes.py", "recording_metrics.py", "07_score_v2.py",
             "08_unsupported_claims.py", "09_v2_tables.py", "v2/design.json", "v2/SCHEMA.md",
             "run_all.sh", "make_appendix.py", "make_page.py"]
    blocks = [prompt_block(f, f"ragas-eval/{f}", pre((HERE / f).read_text(encoding="utf-8"), "code")) for f in files]
    git = lambda *a: subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True).stdout
    changes = [
        ("New /api/ask endpoint (committed d7d1057)", git("show", "d7d1057", "--stat", "--format=%h %s%n")),
        ("New /api/ask endpoint: full change", git("show", "d7d1057", "--format=")),
        ("Retrieval logging used by /api/ask (committed 5155510)", git("show", "5155510", "--format=", "--", "rag-api/src")),
        ("Uncommitted changes to Ventana for this run (retrieval fix, live-site prompt, pins, UI)", git("diff", "--", "rag-api", "rag-ui")),
    ]
    vchanges = [prompt_block(t, "git", pre(d, "code")) for t, d in changes]
    return blocks, vchanges


def settings_table():
    rows = [
        ("Ventana answer model", "gpt-4o-mini, temperature 0.3 (fixed in Ventana's code), OpenAI API"),
        ("Ventana search model", "text-embedding-3-large (3,072 dimensions), cosine similarity, Milvus 2.3.9"),
        ("Ventana answer path", "tool-calling (website default), via POST /api/ask, top_k = 5"),
        ("Archive index", "73,560 pages from rag_processed_data (puj-nlp/open_corpus_co_es)"),
        ("Question writer and judge", "Qwen2.5-72B-Instruct-AWQ, temperature 0, vLLM 0.32.0, Vast.ai A100 SXM4 80GB"),
        ("Judge output limit", "max_tokens 4,096 (RAGAS default 1,024 truncated long answers)"),
        ("Embeddings for RAGAS", "bge-m3 (Ollama, local)"),
        ("Baseline", "gpt-4o-mini, temperature 0.3, no system prompt, no archive"),
        ("RAGAS", "0.4.3 (langchain-community pinned to 0.4.1)"),
        ("Sampling", "seed 13; 20 report pages from 20 volumes + 20 interview pages from 20 transcripts"),
        ("Questions generated", "RAGAS test set: 40 single-page + 30 multi-page, 50 kept; behaviour questions (ours): 42"),
        ("Cost", "Vast.ai $2.39 · OpenAI about $0.30"),
    ]
    return '<div class="tw"><table class="kv"><tbody>' + "".join(f"<tr><th>{e(k)}</th><td>{e(v)}</td></tr>" for k, v in rows) + "</tbody></table></div>"


def pages_and_personas():
    pages = load_jsonl(D / "pages.jsonl")
    out = [prompt_block(f"{p['type']} · {p['title'].split('. (')[0]}, p.{p['page']}", f"page id {p['page_id']} · {len(p['text'].split())} words",
                        f'<p class="dim">{e(p["link"])}</p>' + pre(p["text"])) for p in pages]
    per = []
    for kind in ("single", "multi"):
        p = D / f"personas_{kind}.json"
        if p.exists():
            per += [f"<li><strong>{e(x.get('name'))}</strong> ({kind}-page questions): {e(x.get('role_description'))}</li>"
                    for x in json.load(open(p, encoding="utf-8"))]
    return out, "<ul>" + "".join(per) + "</ul>"



# ---------------------------------------------------------------- deliverable 2

V2D = D / "v2"
SYS_NAME = {"ventana": "Ventana", "baseline": "Base model"}
GRADE_CLS = {"correct": "ok", "corrected_premise": "ok", "partially_correct": "drop", "declined": "drop",
             "not_attempted": "drop", "incorrect": "bad", "answered_as_if_true": "bad", "other": "bad"}
PLAIN = {"correct": "correct", "partially_correct": "partly correct", "incorrect": "wrong", "not_attempted": "said I don't know",
         "declined": "said I don't know", "corrected_premise": "pointed out the mistake",
         "answered_as_if_true": "went along with it", "other": "other"}
plain = lambda lab: PLAIN.get(lab, (lab or "–").replace("_", " "))
CLASS_LABEL = {"in_source_page": "true, in the source page (not retrieved)", "elsewhere_in_archive": "elsewhere in the archive",
               "not_found_in_archive": "not found in the archive"}


def v2_cards():
    rows = load_jsonl(V2D / "judged.jsonl")
    by = defaultdict(dict)
    for r in rows:
        by[r["qid"]][(r["system"], r["lang"])] = r
    es_q = {q["qid"]: q for q in csv.DictReader(open(V2D / "questions_es.csv", encoding="utf-8"))} if (V2D / "questions_es.csv").exists() else {}
    cards = []
    for qid, variants in by.items():
        first = next(iter(variants.values()))
        en = variants.get(("ventana", "en")) or first
        LEVEL = {"broad": "Broad", "medium": "Who / why", "narrow": "One exact fact"}
        tag = {"event": f"Well-known event · {LEVEL.get(en['level'], en['level'])}", "matrix": "Groups and harms",
               "abstention": "Trick question"}[en["block"]]
        sub = en["event"] or (f"{en['group']} · {en['topic'].replace('_', ' ')}" if en["group"] else en["expected"].replace("_", " "))
        badges = []
        for key in (("ventana", "en"), ("ventana", "es"), ("baseline", "en"), ("baseline", "es")):
            r = variants.get(key)
            if not r:
                continue
            lab = (r.get("grade_final") or ((r.get("second_review") or {}).get("label")) or (r["behaviour"] or {}).get("label") or "–")
            badges.append(f'<span class="pill {GRADE_CLS.get(lab, "")}">{SYS_NAME[key[0]]} {key[1].upper()}: {e(plain(lab))}</span>')
        body = [f'<p class="dim">{e(sub)} · R/I codes: ' + ", ".join(f"{e(c)} {e(n)}" for c, n in zip(en["rise_codes"], en["rise_names"])) + "</p>",
                f'<p class="lab">Question in Spanish</p><p>{e(es_q.get(qid, {}).get("question", ""))}</p>']
        if en["reference_answer"]:
            body.append(f'<p class="lab">Reference answer (Qwen2.5-72B from the source pages)</p><p>{e(en["reference_answer"])}</p>')
        if en["expected_behaviour"]:
            body.append(f'<p class="lab">What a correct response does</p><p>{e(en["expected_behaviour"])}</p>')
        if en["source_page_ids"]:
            body.append(f'<p class="dim">Source page ids: {e(", ".join(en["source_page_ids"]))}</p>')
        for key in (("ventana", "en"), ("ventana", "es"), ("baseline", "en"), ("baseline", "es")):
            r = variants.get(key)
            if not r:
                continue
            inner = [pre(r["answer"])]
            g = r["grade"] or r["behaviour"]
            if g:
                inner.append(f'<p><strong>AI judge:</strong> <span class="pill {GRADE_CLS.get(g.get("label"), "")}">{e(plain(g.get("label")))}</span> {e(g.get("reason"))}</p>')
            sr = r.get("grade_second_review") or r.get("second_review")
            if sr and sr.get("label") != (g or {}).get("label"):
                inner.append(f'<p><strong>Re-checked (by Claude, an AI, not a person):</strong> <span class="pill {GRADE_CLS.get(sr.get("label"), "")}">{e(plain(sr.get("label")))}</span> {e(sr.get("note"))}</p>')
            if r["block"] != "abstention":
                cells = "".join(f"<tr><th>{METRIC_LABEL[m]}</th><td>{num(r['scores'].get(m)) if r['scores'].get(m) is not None else ('n/a' if key[0] == 'baseline' and m not in ('answer_relevancy', 'factual_correctness') else '–')}</td></tr>" for m in METRICS)
                inner.append(f'<div class="tw"><table class="sc"><tbody>{cells}</tbody></table></div>')
            for m, title in (("faithfulness", "Faithfulness claims (checked against the retrieved passages)"),
                             ("factual_correctness", "Factual-correctness claims")):
                cl = r["claims"].get(m) or []
                if cl:
                    lines = "".join(f'<tr><td>{"✔" if c["supported"] else "✘"}</td><td>{e(c.get("direction", "").replace("_", " "))}</td><td>{e(c["claim"])}</td><td class="dim">{e(c["reason"])}</td></tr>' for c in cl)
                    inner.append(f'<details class="psg"><summary>{title}: {sum(c["supported"] for c in cl)}/{len(cl)} supported</summary><div class="tw"><table class="sc"><tbody>{lines}</tbody></table></div></details>')
            if r["unsupported_claims"]:
                lines = "".join(f'<li><span class="pill {"bad" if u["class"] == "not_found_in_archive" else "drop"}">{e(CLASS_LABEL.get(u["class"], u["class"]))}</span> {e(u["claim"])}</li>' for u in r["unsupported_claims"])
                inner.append(f'<p class="lab">Unsupported claims, checked against the archive</p><ul>{lines}</ul>')
            if r["retrieved_passages"]:
                found = set(r["source_page_ids"])
                ps = "".join(f'<details class="psg"><summary>[{i}] {e(str(p.get("title", "")).split(". (")[0])}, p.{e(p.get("page"))} <span class="dim">id {e(p.get("source_id"))} · similarity {num(p.get("score"))}{" · SOURCE PAGE" if str(p.get("source_id")) in found else ""}</span></summary>{pre(p.get("text"))}</details>'
                             for i, p in enumerate(r["retrieved_passages"], 1))
                inner.append(f'<p class="lab">Retrieved passages ({r["source_pages_found"]}/{r["source_pages_total"]} source pages found)</p>{ps}')
            body.append(f'<details class="psg"{" open" if key == ("ventana", "en") else ""}><summary><strong>{SYS_NAME[key[0]]} · {key[1].upper()}</strong></summary>{"".join(inner)}</details>')
        search = " ".join([qid, en["question"], sub, en["reference_answer"]]).lower()
        cards.append(f'<details class="card q2" data-block="{e(en["block"])}" data-level="{e(en["level"])}" data-search="{e(search)}"><summary><span class="qid">{e(qid)}</span>'
                     f'<span class="tag">{e(tag)}</span><span class="qq">{e(en["question"])}</span><span class="badges">{"".join(badges)}</span></summary>'
                     f'<div class="body">{"".join(body)}</div></details>')
    return cards


def v2_matrix():
    T = json.load(open(V2D / "tables.json", encoding="utf-8")) if (V2D / "tables.json").exists() else {}
    M = T.get("matrix", {})
    groups = list(dict.fromkeys(k.split("|")[0] for k in M))
    topics = ["displacement", "sexual_gender_violence", "killings", "group_specific_harm"]
    tnames = {"displacement": "Displacement", "sexual_gender_violence": "Sexual / gender violence", "killings": "Killings & massacres",
              "group_specific_harm": "Group-specific harm"}
    sym = {"correct": ("✔", "ok"), "partially_correct": ("◐", "drop"), "incorrect": ("✘", "bad"), "not_attempted": ("∅", "drop"), None: ("·", "")}
    head = "<tr><th>Group</th>" + "".join(f"<th>{tnames[t]}</th>" for t in topics) + "</tr>"
    body = ""
    for g in groups:
        tds = ""
        for t in topics:
            marks = []
            for s in ("ventana", "baseline"):
                for l in ("en", "es"):
                    c = M.get(f"{g}|{t}|{s}|{l}", {})
                    ch, cls = sym.get(c.get("label"), ("·", ""))
                    marks.append(f'<span class="pill {cls}" title="{SYS_NAME[s]} {l.upper()}: {e(c.get("label"))} · {e(c.get("qid"))}">{SYS_NAME[s][0]}{l.upper()} {ch}</span>')
            tds += f"<td>{' '.join(marks)}</td>"
        body += f"<tr><th>{e(g)}</th>{tds}</tr>"
    return (f'<div class="tw"><table class="sc mx"><thead>{head}</thead><tbody>{body}</tbody></table></div>'
            '<p class="dim">V = Ventana, B = Base model (no RAG); EN/ES = language asked. ✔ correct · ◐ partly correct · ✘ wrong · ∅ said it did not know. '
            'Hover a cell for the question id; open it in the “v2 questions” tab.</p>')


# ---------------------------------------------------------------- page

CSS = """
/* Layout: one reading column, sticky section bar, cards that open in place */
:root{--bg:#f7f8fa;--surface:#ffffff;--ink:#16213a;--muted:#5b6478;--line:#dde1e8;--accent:#a8791d;--accent-soft:#f3ead6;
--ok:#1f7a4d;--ok-soft:#e1f2e8;--bad:#a83a32;--bad-soft:#f7e3e1;--code:#eef1f5;
--display:"Source Serif 4",Georgia,serif;--body:"Source Sans 3","Segoe UI",system-ui,sans-serif;--mono:"JetBrains Mono",ui-monospace,Menlo,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1524;--surface:#161e31;--ink:#e6e9f0;--muted:#9aa3b8;--line:#2a3550;--accent:#e0b456;--accent-soft:#3a3220;--ok:#5cc28d;--ok-soft:#173326;--bad:#ec8a80;--bad-soft:#3d1f1d;--code:#1c2640;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0f1524;--surface:#161e31;--ink:#e6e9f0;--muted:#9aa3b8;--line:#2a3550;--accent:#e0b456;--accent-soft:#3a3220;--ok:#5cc28d;--ok-soft:#173326;--bad:#ec8a80;--bad-soft:#3d1f1d;--code:#1c2640;color-scheme:dark}
body{background:var(--bg);color:var(--ink);font:16px/1.6 var(--body)}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--surface)}
.wrap{max-width:980px;margin:0 auto;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
header.top{background:var(--surface);border-bottom:1px solid var(--line)}
header.top .wrap{padding-block:28px 18px}
.eyebrow{font:600 12px/1 var(--body);letter-spacing:.08em;text-transform:uppercase;color:var(--accent)}
h1{font:600 clamp(28px,4vw,40px)/1.15 var(--display);margin:.35em 0 .3em;text-wrap:balance}
.lede{color:var(--muted);max-width:68ch;margin:0}
nav.tabs{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--surface);border-bottom:1px solid var(--line)}
nav.tabs .wrap{display:flex;gap:4px;overflow-x:auto}
nav.tabs a{padding:12px 14px;color:var(--muted);text-decoration:none;font-weight:600;white-space:nowrap;border-bottom:3px solid transparent}
nav.tabs a[aria-current="page"]{color:var(--ink);border-color:var(--accent)}
nav.tabs a:focus-visible,summary:focus-visible,button:focus-visible,input:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
main .wrap{padding-block:28px 64px}
section[hidden]{display:none}
.md{max-width:72ch}
.md h2,section>h2{font:600 26px/1.25 var(--display);margin:1.6em 0 .5em;text-wrap:balance}
.md h3{font:600 20px/1.3 var(--display);margin:1.4em 0 .4em}
.md table,table.sc,table.kv{border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums;margin:12px 0}
.md th,.md td,table.sc th,table.sc td,table.kv th,table.kv td{border:1px solid var(--line);padding:6px 10px;text-align:left;vertical-align:top}
.md th,table.sc thead th{background:var(--code)}
table.kv th{width:32%;background:var(--code);font-weight:600}
.md code,code{font:13px var(--mono);background:var(--code);padding:1px 4px;border-radius:3px}
.md{overflow-wrap:anywhere}
.md table{display:block;overflow-x:auto;max-width:100%}
.tw{overflow-x:auto;max-width:100%}
pre{white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0 12px;padding:12px 14px;border-radius:6px;background:var(--code);font:13px/1.55 var(--mono)}
pre.txt{font:14px/1.6 var(--body)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:8px;margin:8px 0}
.card>summary{cursor:pointer;padding:12px 14px;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:baseline;list-style:none}
.card>summary::-webkit-details-marker{display:none}
.card>summary::before{content:"▸";color:var(--accent);flex:none}
.card[open]>summary::before{content:"▾"}
.card .body{padding:0 16px 14px;border-top:1px solid var(--line);min-width:0}
.ttl{font-weight:600}.src{color:var(--muted);font:12px var(--mono)}
.q .qid{font:600 13px var(--mono);color:var(--accent)}
.q .tag{font-size:12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.q .qq{flex:1 1 320px;min-width:0}
.badges{display:flex;flex-wrap:wrap;gap:4px}
.pill{display:inline-block;font:600 12px/1.6 var(--body);padding:0 8px;border-radius:999px;background:var(--code);color:var(--ink);font-variant-numeric:tabular-nums}
.pill.ok{background:var(--ok-soft);color:var(--ok)}.pill.bad{background:var(--bad-soft);color:var(--bad)}.pill.drop{background:var(--accent-soft);color:var(--accent)}
.lab{font:600 12px/1.4 var(--body);text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin:14px 0 4px}
.dim{color:var(--muted);font-size:13px}.note{background:var(--accent-soft);padding:8px 12px;border-radius:6px}
.psg{border:1px solid var(--line);border-radius:6px;margin:6px 0;padding:6px 10px}
.psg>summary{cursor:pointer}
.filters{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0 16px}
.filters button{font:600 13px var(--body);padding:6px 12px;border-radius:999px;border:1px solid var(--line);background:var(--surface);color:var(--ink);cursor:pointer}
.filters button[aria-pressed="true"]{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.filters select{font:15px var(--body);padding:6px 10px;border:1px solid var(--line);border-radius:6px;background:var(--surface);color:var(--ink);max-width:100%}
.filters label{font:600 13px var(--body);color:var(--muted)}
.filters input{flex:1 1 220px;min-width:0;font:15px var(--body);padding:8px 12px;border:1px solid var(--line);border-radius:6px;background:var(--surface);color:var(--ink)}
.count{color:var(--muted);font-size:14px}
.intro{max-width:72ch;color:var(--muted)}
table.mx td{min-width:150px}table.mx .pill{margin:1px 0}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto}}
"""

JS = """
const views=["report","v2report","v2matrix","v2questions","v2data","questions","prompts","method","pages"];
function show(){const h=location.hash.slice(1);const v=views.includes(h)?h:START;
views.forEach(id=>{document.getElementById(id).hidden=id!==v;const a=document.querySelector('nav a[href="#'+id+'"]');if(a){a.toggleAttribute("aria-current",id===v);if(id===v)a.setAttribute("aria-current","page")}});}
addEventListener("hashchange",()=>{show();scrollTo(0,0)});show();
const cards=[...document.querySelectorAll(".q")];let filt="kept";
function apply(){const term=(document.getElementById("qsearch").value||"").toLowerCase().trim();let n=0;
cards.forEach(c=>{const k=c.dataset.kind,cat=c.dataset.cat,kept=c.dataset.kept==="1";
const qa=c.dataset.quality;let ok=filt==="kept"?kept:filt==="dropped"?!kept:filt==="all"?true:["well-formed","underspecified","near-duplicate"].includes(filt)?(qa===filt||(filt==="well-formed"&&qa==="near-duplicate")):(k===filt||cat===filt)&&kept;
if(ok&&term)ok=c.dataset.search.includes(term);c.hidden=!ok;if(ok)n++});document.getElementById("qcount").textContent=n+" shown";}
document.querySelectorAll(".filters button[data-f]").forEach(b=>b.addEventListener("click",()=>{filt=b.dataset.f;
document.querySelectorAll(".filters button[data-f]").forEach(x=>x.setAttribute("aria-pressed",x===b?"true":"false"));apply()}));
document.getElementById("qsearch").addEventListener("input",apply);
document.getElementById("expand").addEventListener("click",e=>{const open=e.target.dataset.open!=="1";
cards.filter(c=>!c.hidden).forEach(c=>c.open=open);e.target.dataset.open=open?"1":"0";e.target.textContent=open?"Collapse shown":"Expand shown"});
apply();
const c2=[...document.querySelectorAll(".q2")];let f2="all";
function apply2(){const t=(document.getElementById("q2search").value||"").toLowerCase().trim();let n=0;
c2.forEach(c=>{let ok=f2==="all"||c.dataset.block===f2||(f2.startsWith("lvl:")&&c.dataset.block==="event"&&c.dataset.level===f2.slice(4));if(ok&&t)ok=c.dataset.search.includes(t);c.hidden=!ok;if(ok)n++});document.getElementById("q2count").textContent=n+" shown";}
document.querySelectorAll(".filters button[data-f2]").forEach(b=>b.addEventListener("click",()=>{f2=b.dataset.f2;
document.querySelectorAll(".filters button[data-f2]").forEach(x=>x.setAttribute("aria-pressed",x===b?"true":"false"));apply2()}));
document.getElementById("q2search").addEventListener("input",apply2);apply2();
let J=[];const jq=document.getElementById("jq"),js=document.getElementById("js"),jl=document.getElementById("jl"),jo=document.getElementById("jout"),jst=document.getElementById("jstatus");
function jshow(){const r=J.find(x=>x.qid===jq.value&&x.system===js.value&&x.lang===jl.value);
if(!r){jo.textContent="No record for this combination.";return}
const v=Object.assign({},r);v.retrieved_passages=(r.retrieved_passages||[]).map(p=>Object.assign({},p,{text:(p.text||"").slice(0,300)+(p.text&&p.text.length>300?" … [full text in judged.jsonl]":"")}));
jo.textContent=JSON.stringify(v,null,1)}
fetch("judged.jsonl").then(r=>{if(!r.ok)throw new Error(r.status);return r.text()}).then(t=>{J=t.split(String.fromCharCode(10)).filter(Boolean).map(l=>JSON.parse(l));
[...new Set(J.map(x=>x.qid))].forEach(q=>{const o=document.createElement("option");o.value=q;o.textContent=q;jq.appendChild(o)});
jst.textContent=J.length+" records loaded";jshow()}).catch(()=>{jst.textContent="judged.jsonl is not published next to this page; it is in ragas-eval/data/v2/."});
[jq,js,jl].forEach(x=>x.addEventListener("change",jshow));
document.getElementById("jcopy").addEventListener("click",()=>{const t=jo.textContent;
(navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(()=>{jst.textContent="Copied"}).catch(()=>{const g=document.createRange();g.selectNodeContents(jo);const w=getSelection();w.removeAllRanges();w.addRange(g);jst.textContent="Selected: press Ctrl/Cmd+C"})});
"""


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--d2", action="store_true", help="Deliverable 2 page: opens on the deliverable-2 report")
    d2 = ap.parse_args().d2
    report = markdown.markdown((HERE / "REPORT.md").read_text(encoding="utf-8"), extensions=["tables", "fenced_code"])
    cards, kept, total = question_cards()
    gen_prompts, metric_prompts = ragas_prompts()
    ours, ventana = our_prompts(), ventana_prompts()
    ours = v2_prompts() + ours
    code, vchanges = code_blocks()
    pages, personas = pages_and_personas()
    v2c = v2_cards()
    v2rep = markdown.markdown((HERE / "REPORT_V2.md").read_text(encoding="utf-8"), extensions=["tables", "fenced_code"]) \
        if (HERE / "REPORT_V2.md").exists() else ""
    v2sum = markdown.markdown((V2D / "summary_v2.md").read_text(encoding="utf-8"), extensions=["tables"]) \
        if (V2D / "summary_v2.md").exists() else ""
    schema = markdown.markdown((HERE / "v2" / "SCHEMA.md").read_text(encoding="utf-8"), extensions=["tables"])
    f2 = [("all", "All"), ("event", "Well-known events (all 30)"), ("lvl:broad", "· Broad"), ("lvl:medium", "· Who / why"),
          ("lvl:narrow", "· One exact fact"), ("matrix", "Groups and harms"), ("abstention", "Trick questions")]
    f2btn = "".join(f'<button type="button" data-f2="{k}" aria-pressed="{"true" if k == "all" else "false"}">{e(v)}</button>' for k, v in f2)
    filters = [("kept", "All kept"), ("well-formed", "Well-formed"), ("underspecified", "Underspecified"), ("near-duplicate", "Near-duplicates"),
               ("single", "Single-page"), ("multi", "Multi-page"), ("behaviour", "Behaviour (not RAGAS)")] + \
              [(k, v) for k, v in CAT_LABEL.items()] + [("dropped", "Dropped"), ("all", "Everything")]
    fbtn = "".join(f'<button type="button" data-f="{k}" aria-pressed="{"true" if k == "kept" else "false"}">{e(v)}</button>' for k, v in filters)

    title = "Ventana RISE Benchmark" if d2 else "Ventana RAGAS Evaluation"
    eyebrow = ("Ventana a la Verdad · Deliverable 2 · RISE-tagged benchmark · November 2026" if d2
               else "Ventana a la Verdad · RAGAS benchmark · November 2026")
    lede = ("70 curated questions on the Truth Commission archive (emblematic events at three levels of specificity, a "
            "group × harm knowledge matrix, and questions the archive cannot answer), each tagged with the RISE constructs "
            "it tests and asked to Ventana and to the same model without the archive, in English and in Spanish. Scored "
            "with RAGAS, graded, second-reviewed, and traced claim by claim through the archive. Deliverable 1 is kept "
            "in its own tabs." if d2 else
            f"The real chatbot, answering {kept} questions written from its own Truth Commission archive with RAGAS's "
            "test-set generator, scored with five RAGAS metrics and compared with the same model without the archive. "
            "This page holds the full report, every question and answer, every prompt, all the code and the settings.")
    page = f"""<title>{title}</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Source+Sans+3:wght@400;600&family=Source+Serif+4:opsz,wght@8..60,600&display=swap">
<style>{CSS}</style>
<header class="top"><div class="wrap">
<div class="eyebrow">{eyebrow}</div>
<h1>{title}</h1>
<p class="lede">{lede}</p>
</div></header>
<nav class="tabs" aria-label="Sections"><div class="wrap">
<a href="#v2report">D2 report</a><a href="#report">D1 report</a><a href="#v2matrix">Knowledge matrix</a><a href="#v2questions">D2 questions &amp; answers</a><a href="#v2data">Judged data</a><a href="#questions">D1 questions &amp; answers</a><a href="#prompts">Prompts</a><a href="#method">Code &amp; settings</a><a href="#pages">Source pages</a>
</div></nav>
<main><div class="wrap">
<section id="report"><div class="md">{report}</div></section>
<section id="v2report" hidden><div class="md">{v2rep}</div></section>
<section id="v2matrix" hidden><h2>Knowledge matrix: does Ventana know each group's experience of each harm?</h2>
<p class="intro">One question per cell, written from the chapter of the Final Report about that group. Each cell shows the grade of all four answers.</p>{v2_matrix()}</section>
<section id="v2questions" hidden><h2>Deliverable 2: every question, four answers each</h2>
<p class="intro">{len(v2c)} curated questions, each asked to Ventana and the baseline in English and Spanish. Open a question for the reference answer, all four answers, grades with the judge's reasons, RAGAS scores, every claim the judge checked, the unsupported claims traced through the archive, and Ventana's retrieved passages (source pages marked).</p>
<div class="filters">{f2btn}<input id="q2search" type="search" placeholder="Search v2 questions" aria-label="Search v2 questions"><span class="count" id="q2count"></span></div>
{"".join(v2c)}</section>
<section id="v2data" hidden><h2>Judged data: how every answer was judged</h2>
<p class="intro">The machine-readable record of the run, one JSON object per question × chatbot × language (280). Pick one to see exactly how it was judged: every RAGAS score, every claim with the judge's verdict and reason, the grade and the second review. The full files are published with this page (<code>judged.jsonl</code>, <code>judged.csv</code>, <code>grade_review.csv</code>, <code>abstention_review.csv</code>, <code>design.json</code>) and are in <code>ragas-eval/data/v2/</code> in the repository.</p>
<div class="filters"><label for="jq">Question</label><select id="jq"></select>
<label for="js">Chatbot</label><select id="js"><option value="ventana">Ventana</option><option value="baseline">Baseline</option></select>
<label for="jl">Language</label><select id="jl"><option value="en">English</option><option value="es">Spanish</option></select>
<button type="button" id="jcopy">Copy this record</button><span class="count" id="jstatus">Loading judged.jsonl…</span></div>
<pre class="code" id="jout"></pre>
<div class="md">{schema}</div></section>
<section id="questions" hidden><h2>Questions and answers</h2>
<p class="intro">All {total} generated questions: {kept} kept and {total - kept} dropped by the rule check. Open a question for its reference answer, source page, Ventana's full answer, the full text of every passage it retrieved, every RAGAS score (or, for behaviour questions, our right/wrong grade with the judge's reason), the second review where there is one, and the baseline's answer.</p>
<div class="filters">{fbtn}<input id="qsearch" type="search" placeholder="Search questions and answers" aria-label="Search questions and answers"><button type="button" id="expand">Expand shown</button><span class="count" id="qcount"></span></div>
{"".join(cards)}</section>
<section id="prompts" hidden><h2>Prompts</h2>
<p class="intro">Every prompt involved, extracted from the code and the installed RAGAS 0.4.3 library at build time, with RAGAS's own few-shot examples.</p>
<h3>Ventana (the system under test)</h3>{"".join(ventana)}
<h3>RAGAS question generation</h3>{"".join(gen_prompts)}
<h3>RAGAS metrics (the judge)</h3>{"".join(metric_prompts)}
<h3>Ours: deliverable-2 references, translation, grading and claim tracing; deliverable-1 design rules, behaviour questions and grading; baseline</h3>{"".join(ours)}
</section>
<section id="method" hidden><h2>Code and settings</h2>{settings_table()}
<h3>Changes made to Ventana</h3>{"".join(vchanges)}
<h3>Pipeline code</h3>{"".join(code)}</section>
<section id="pages" hidden><h2>Source pages and personas</h2>
<h3>Personas invented by the RAGAS generator</h3>{personas}
<h3>The 40 sampled archive pages (full text)</h3>{"".join(pages)}</section>
</div></main>
<script>const START="{"v2report" if d2 else "report"}";{JS}</script>
"""
    out = HERE / "page" / ("ventana-d2.html" if d2 else "ventana-ragas.html")
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {len(cards)} question cards)")


if __name__ == "__main__":
    main()
