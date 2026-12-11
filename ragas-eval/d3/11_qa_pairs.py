#!/usr/bin/env python3
"""D3 step 11: question-answer pairs per page and per figure (the Ventana paper's ingestion method).

Paper (Sokol et al., WSDM '25): "For each page, GPT-4o generates approximately ten potential questions for books
... that could be answered by the content of that page", embedded with text-embedding-3-large and stored with their
answers. Here the writer is gpt-4o-mini (user's choice; the paper used GPT-4o).

Pages:   ~10 pairs per book page with at least 80 words.
Figures: gpt-4o-mini vision reads the cropped figure (with its caption and the page text for context) and writes a
         description, a transcription of all visible text (OCR), and ~5 pairs that need the figure to answer.
All in Spanish, the archive's language. Resumable: one JSON line per page / figure in data/d3/qa_*.jsonl.

Usage:  .venv/bin/python d3/11_qa_pairs.py [--only pages|figures] [--limit N] [--workers 32]
"""
import argparse
import asyncio
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # noqa: E402

D3 = common.DATA / "d3"
MODEL = "gpt-4o-mini"

PAGE_PROMPT = """Eres parte del proceso de indexación de un archivo de la Comisión de la Verdad de Colombia.
A partir de la página del libro que sigue, escribe aproximadamente diez preguntas que esta página responde, cada una con
su respuesta tomada solo de la página.
Reglas:
1. Cada pregunta debe poder responderse completamente con esta página.
2. Pregunta por información no trivial (hechos, cifras, fechas, lugares, actores, causas, hallazgos).
3. Cada pregunta debe entenderse sin ver la página: nombra el hecho, el lugar, el grupo o el período. Nunca digas
   "esta página", "el texto", "este caso" ni "según el documento".
4. Las respuestas: una a tres oraciones, sin enlaces, solo con lo que dice la página.
5. Si la página no tiene contenido sustantivo (índice, créditos, página en blanco), devuelve una lista vacía.
Devuelve JSON: {{"pairs": [{{"q": "...", "a": "..."}}]}}

Libro: {title}, página {page}
{text}"""

FIGURE_PROMPT = """Eres parte del proceso de indexación de un archivo de la Comisión de la Verdad de Colombia. La imagen es
una figura de un libro del Informe Final ({kind}). Pie de figura: «{caption}».
Contexto (texto de la página, solo como referencia): {context}

Devuelve JSON con:
- "description": qué muestra la figura, en 2-4 oraciones (tipo de gráfico o imagen, variables, tendencias, lugares,
  personas o escenas visibles), sin inventar nada que no se vea.
- "ocr": todo el texto visible en la figura (títulos, ejes, leyendas, cifras, etiquetas, nombres de lugares), tal cual.
- "pairs": unas cinco preguntas con su respuesta que solo se pueden responder mirando la figura (valores, años, máximos,
  comparaciones, regiones del mapa, filas de la tabla, qué se ve en la foto). Cada pregunta debe entenderse sin ver el
  libro: nombra la figura por su tema (p. ej. "En la gráfica de víctimas de reclutamiento forzado 1985-2019 de la
  Comisión de la Verdad, ¿en qué año…?"). Respuestas de una a dos oraciones.
  En fotos: no identifiques a personas que no estén nombradas en el pie de figura y no hagas preguntas sobre la
  identidad de víctimas; pregunta por lo que se ve (lugar, actividad, objetos, texto visible).
  Pregunta solo por lo que se lee o se ve con claridad: nunca adivines cifras, fechas, etiquetas o regiones que no
  sean legibles. Si un mapa no tiene nombres de lugares legibles, no preguntes por lugares.
  Si la figura es ilegible o decorativa, devuelve "pairs": [].
{{"description": "...", "ocr": "...", "pairs": [{{"q": "...", "a": "..."}}]}}"""


def load(path):
    return [json.loads(line) for line in open(path, encoding="utf-8")] if path.exists() else []


async def run(items, out, make_messages, workers):
    done = {r["key"] for r in load(out)}
    todo = [it for it in items if it["key"] not in done]
    client = common.openai_client()
    sem, lock = asyncio.Semaphore(workers), asyncio.Lock()
    n = {"ok": 0, "fail": 0}

    async def one(it):
        async with sem:
            for attempt in range(4):
                try:
                    r = await client.chat.completions.create(model=MODEL, temperature=0.2, max_tokens=int(__import__("os").environ.get("QA_MAX_TOKENS", "2500")),
                                                             response_format={"type": "json_object"},
                                                             messages=make_messages(it))
                    data = json.loads(r.choices[0].message.content)
                    rec = {"key": it["key"], **{k: it[k] for k in it if k not in ("text", "image_path", "key")},
                           **data, "usage": r.usage.model_dump()}
                    async with lock:
                        with open(out, "a", encoding="utf-8") as f:
                            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    n["ok"] += 1
                    if n["ok"] % 200 == 0:
                        print(f"{out.name}: {n['ok']}/{len(todo)} done", flush=True)
                    return
                except Exception as e:
                    if attempt == 3:
                        n["fail"] += 1
                        print(f"{it['key']}: FAILED {type(e).__name__}: {str(e)[:120]}", flush=True)
                    await asyncio.sleep(2 ** attempt * 3)

    await asyncio.gather(*(one(it) for it in todo))
    print(f"{out.name}: {n['ok']} written, {n['fail']} failed, {len(done)} were already done", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["pages", "figures"], default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=32)
    args = ap.parse_args()

    if args.only in (None, "pages"):
        pages = [p | {"key": f"{p['book']}_p{p['page']}"} for p in load(D3 / "pages.jsonl") if len(p["text"].split()) >= 80]
        pages = pages[:args.limit] if args.limit else pages
        print(f"pages to process: {len(pages)}", flush=True)
        asyncio.run(run(pages, D3 / "qa_pages.jsonl", lambda p: [{"role": "user", "content": PAGE_PROMPT.format(
            title=p["index_title"] or p["file"], page=p["page"], text=p["text"][:6000])}], args.workers))

    if args.only in (None, "figures"):
        figs = [f | {"key": f["figure_id"], "image_path": str(D3 / "figures" / f"{f['figure_id']}.png")}
                for f in load(D3 / "figures.jsonl")]
        figs = figs[:args.limit] if args.limit else figs
        print(f"figures to process: {len(figs)}", flush=True)

        def fig_messages(f):
            b64 = base64.b64encode(open(f["image_path"], "rb").read()).decode()
            return [{"role": "user", "content": [
                {"type": "text", "text": FIGURE_PROMPT.format(kind=f["kind"], caption=f["caption"] or "(sin pie)",
                                                              context=f["page_text"][:1500])},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}", "detail": "high"}}]}]
        asyncio.run(run(figs, D3 / "qa_figures.jsonl", fig_messages, max(4, args.workers // 2)))


if __name__ == "__main__":
    main()
