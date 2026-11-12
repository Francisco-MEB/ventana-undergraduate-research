#!/usr/bin/env python3
"""Step 2: write test questions (with reference answers) from the sampled archive pages.

Uses RAGAS's own test-set generator, on the local model (free).

--kind single (run first): builds RAGAS's "knowledge graph" of the pages
  (per page: summary, an "is this page worth asking about?" filter, themes, named entities),
  invents a few user personas from the summaries, then writes questions that each need
  one entity on one page. Saves the graph for --kind multi.
--kind multi: reuses that graph (minutes, not an hour) and writes questions that need facts
  from two or more pages: half link pages sharing named entities ("specific"), half link
  pages with similar summaries ("abstract").

Every question is traced back to the page(s) it was written from, so step 3 can check
whether Ventana retrieved them.

Reads data/pages.jsonl.  Writes data/questions_<kind>.csv (for your review: fill in `keep`),
data/questions_<kind>.jsonl, data/knowledge_graph.json, data/personas_<kind>.json.

Usage:  .venv/bin/python 02_generate_questions.py --kind single [--size 30]
        .venv/bin/python 02_generate_questions.py --kind multi  [--size 30]
"""
import argparse
import csv
import json
import random
import re

import numpy as np
from langchain_core.documents import Document
from ragas.run_config import RunConfig
from ragas.testset import TestsetGenerator
from ragas.testset.graph import KnowledgeGraph, Node, NodeType
from ragas.testset.transforms import apply_transforms, default_transforms_for_prechunked
from ragas.testset.synthesizers.multi_hop.abstract import MultiHopAbstractQuerySynthesizer
from ragas.testset.synthesizers.multi_hop.specific import MultiHopSpecificQuerySynthesizer
from ragas.testset.synthesizers.single_hop.specific import SingleHopSpecificQuerySynthesizer

import common

# Question-design rules, added to RAGAS's own generation prompt. From the RAGAS paper's
# question rules (Es et al., 2024) plus what the first local run got wrong.
DESIGN_RULES = """
Additional rules (always follow):
- Write the query AND the answer in English, even though the context is in Spanish.
- The query must be fully answerable from the context, about non-trivial information,
  of moderate difficulty, and make sense to a person who has not seen the context.
- Never mention "the context", "the text", "the passage", "the document" or "the conversation".
- Never mention the persona's name or role inside the query.
- Never ask about redaction placeholders or anonymised labels (e.g. TEST, ENT, FAMILIAR3,
  "ORGANIZACION SOCIAL 1", or runs of dashes); they stand for removed names.
- Never ask about spelling, wording or formatting; a misspelled query style means the user
  types with typos, not that the question is about spelling.
- The answer must state the facts from the context directly and contain no links.
"""

PLACEHOLDER = re.compile(r"\b(TEST|ENT|FAMILIAR\d*|ORGANIZACI[OÓ]N[\w ]*\d+)\b|-{4,}")
META = re.compile(r"\b(provided|given|this|the) (context|text|passage|document|conversation|transcript|excerpt)\b", re.I)
SPANISH = re.compile(r"[¿¡]|\b(qué|cuál|cómo|dónde|cuándo|según|el|la|los|las|del|que)\b", re.I)


def auto_check(question: str, answer: str, personas: list) -> str:
    """Rule violations found automatically ("" = none). Shown to you in Checkpoint A."""
    problems = []
    if PLACEHOLDER.search(question):
        problems.append("asks about a redaction placeholder")
    if META.search(question):
        problems.append("mentions the context/text")
    if len(SPANISH.findall(question)) >= 2:
        problems.append("question not in English")
    if len(SPANISH.findall(answer)) >= 4:
        problems.append("answer not in English")
    if "spell" in question.lower():
        problems.append("asks about spelling")
    if any(p and p.lower() in question.lower() for p in personas):
        problems.append("persona named in question")
    if len(question.split()) < 5:
        problems.append("too short")
    return "; ".join(problems)


def with_rules(synthesizer):
    """Append the design rules to the synthesizer's question-and-answer prompt."""
    synthesizer.generate_query_reference_prompt.instruction += DESIGN_RULES
    return synthesizer

REVIEW_COLUMNS = ["qid", "keep", "auto_check", "notes", "kind", "question", "reference_answer", "source_type",
                  "source_title", "source_page", "source_page_id", "persona", "query_style",
                  "query_length"]
GRAPH_PATH = common.DATA / "knowledge_graph.json"
RUN_CONFIG = RunConfig(timeout=900, max_retries=3, max_workers=int(__import__('os').getenv('MAX_WORKERS', '8')))


def source_pages(contexts: list, pages: list) -> list:
    """The sampled pages a question was written from (its reference contexts are their texts)."""
    found = []
    for ctx in contexts or []:
        ctx = re.sub(r"^<\d+-hop>\s*", "", ctx.strip())  # multi-hop contexts carry a prefix
        for p in pages:
            if (ctx == p["text"].strip() or ctx[:300] in p["text"]) and p not in found:
                found.append(p)
                break
    return found


def build_graph(pages: list) -> None:
    """RAGAS's knowledge-graph phase only (same transforms as generate_with_chunks), then save.

    Run in its own process: RAGAS runs this phase and question writing in separate event
    loops, and the model client from this phase breaks if reused afterwards.
    """
    nodes = [Node(type=NodeType.CHUNK, properties={"page_content": p["text"],
                                                   "document_metadata": {"page_id": p["page_id"]}})
             for p in pages]
    graph = KnowledgeGraph(nodes=nodes)
    apply_transforms(graph, default_transforms_for_prechunked(common.generator_llm(), common.generator_embeddings()),
                     run_config=RUN_CONFIG)
    graph.save(GRAPH_PATH)
    print(f"knowledge graph saved: {len(graph.nodes)} pages, {len(graph.relationships)} links")


def generate(kind: str, size: int):
    """Question writing from the saved graph, in a fresh process (fresh model clients)."""
    if not GRAPH_PATH.exists():
        raise SystemExit("data/knowledge_graph.json missing: run --kind graph first.")
    generator = TestsetGenerator(llm=common.generator_llm(), embedding_model=common.generator_embeddings(),
                                 knowledge_graph=KnowledgeGraph.load(GRAPH_PATH))
    if kind == "single":
        distribution = [(with_rules(SingleHopSpecificQuerySynthesizer(llm=common.generator_llm())), 1.0)]
    else:
        distribution = [(with_rules(MultiHopSpecificQuerySynthesizer(llm=common.generator_llm())), 0.5),
                        (with_rules(MultiHopAbstractQuerySynthesizer(llm=common.generator_llm())), 0.5)]
    testset = generator.generate(testset_size=size, query_distribution=distribution,
                                 run_config=RUN_CONFIG, raise_exceptions=False)
    return generator, testset


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=["graph", "single", "multi"], required=True)
    ap.add_argument("--size", type=int, default=30)
    ap.add_argument("--seed", type=int, default=13)
    args = ap.parse_args()
    random.seed(args.seed)
    np.random.seed(args.seed)

    pages = [json.loads(line) for line in open(common.DATA / "pages.jsonl", encoding="utf-8")]
    if args.kind == "graph":
        build_graph(pages)
        return
    generator, testset = generate(args.kind, args.size)

    with open(common.DATA / f"personas_{args.kind}.json", "w", encoding="utf-8") as f:
        json.dump([p.model_dump() for p in (generator.persona_list or [])], f, ensure_ascii=False, indent=2)

    prefix = args.kind[0]  # s01.. for single-page, m01.. for multi-page questions
    persona_names = [p.name for p in (generator.persona_list or [])]
    rows, unmatched = [], 0
    with open(common.DATA / f"questions_{args.kind}.jsonl", "w", encoding="utf-8") as jf:
        for i, sample in enumerate(testset.samples, start=1):
            s = sample.eval_sample.model_dump(exclude_none=True)
            src = source_pages(s.get("reference_contexts"), pages)
            unmatched += not src
            row = {
                "qid": f"{prefix}{i:02d}", "keep": "", "notes": "", "kind": args.kind,
                "auto_check": auto_check(s.get("user_input", ""), s.get("reference", ""), persona_names),
                "question": s.get("user_input", ""), "reference_answer": s.get("reference", ""),
                "source_type": ";".join(p["type"] for p in src),
                "source_title": ";".join(p["title"] for p in src),
                "source_page": ";".join(str(p["page"]) for p in src),
                "source_page_id": ";".join(p["page_id"] for p in src),
                "persona": s.get("persona_name", ""), "query_style": s.get("query_style", ""),
                "query_length": s.get("query_length", ""),
            }
            rows.append(row)
            jf.write(json.dumps({**row, "reference_contexts": s.get("reference_contexts", []),
                                 "synthesizer": sample.synthesizer_name}, ensure_ascii=False) + "\n")

    with open(common.DATA / f"questions_{args.kind}.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    graph = generator.knowledge_graph
    print(f"knowledge graph: {len(graph.nodes)} pages, "
          f"{sum(1 for n in graph.nodes if n.properties.get('entities'))} with entities, "
          f"{len(graph.relationships)} links between pages")
    print(f"personas: {[p.name for p in (generator.persona_list or [])]}")
    flagged = sum(bool(r["auto_check"]) for r in rows)
    print(f"wrote {len(rows)} {args.kind}-page questions to data/questions_{args.kind}.csv "
          f"({unmatched} could not be traced to a source page; {flagged} flagged by the rule check)")


if __name__ == "__main__":
    main()
