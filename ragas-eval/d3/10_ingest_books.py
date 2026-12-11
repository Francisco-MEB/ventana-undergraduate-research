#!/usr/bin/env python3
"""D3 step 10: ingest the Truth Commission books: page text and every figure.

Books: the 10 volumes and the 14 regional volumes downloaded from
comisiondelaverdad.co/hay-futuro-si-hay-verdad (see BOOKS / REGIONAL_ZIP below).

Per page: the text (pymupdf), and its id in Ventana's existing index (matched by page number and text, not by
title, because two volume titles are swapped in the index; see REPORT_V2.md).
Figures, cropped from a 150-dpi page render:
  captioned  a caption block "Gráfica|Mapa|Tabla|Infografía|Figura|Ilustración|Imagen|Fotografía N." :
             crop from the caption to the "Fuente:" line below it (or to the lowest drawing/image under it)
  photo      an embedded raster image at least 35% of the page wide and 20% high, not inside a captioned crop and
             not a decoration (an image object reused on more than 3 pages), with the text block just below it as
             its caption (text printed on the photo, or the block just below it)
Pages with more than 3 caption lines are lists of figures (table of contents) and are skipped.
Writes data/d3/pages.jsonl, data/d3/figures.jsonl and data/d3/figures/<book>_p<page>_<n>.png.

Run with an isolated interpreter (reads downloaded PDFs):
  .venv/bin/python -I d3/10_ingest_books.py --books-dir ~/Downloads --regional-dir <unzipped digital/>
"""
import argparse
import collections
import json
import re
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "data" / "d3"
INDEX = HERE.parent / "rag-api" / "data" / "processed_data.json"

BOOKS = {  # short name -> file in --books-dir
    "convocatoria": "IF_CONVOCATORIA-A-LA-PAZ-GRANDE_DIGITAL_2022.pdf",
    "hallazgos": "FINAL CEV_HALLAZGOS_DIGITAL_2022.pdf",
    "narrativa": "CEV_NARRATIVA HISTORICA_DIGITAL_2022.pdf",
    "violaciones": "CEV_VIOLACIONES_DIGITAL_2022.pdf",
    "mi_cuerpo": "CEV_MI CUERPO ES LA VERDAD_DIGITAL_2022.pdf",
    "sufrir": "CEV_SUFRIR LA GUERRA Y REHACER LA VIDA_DIGITAL_2022.pdf",
    "etnico": "CEV_ETNICO_DIGITAL_2022.pdf",
    "exilio": "CEV_LA COLOMBIA FUERA DE COLOMBIA_DIGITAL_2022 corr.pdf",
    "nna": "CEV_NNA_DIGITAL_2022.pdf",
    "testimonial": "CEV_TESTIMONIAL_DIGITAL_2022.pdf",
}
CAPTION = re.compile(r"^\s*(Gráfica|Grafica|Mapa|Tabla|Infografía|Infografia|Figura|Ilustración|Imagen|Fotografía)\s+\d+[.:]",
                     re.I)
KIND = {"gráfica": "chart", "grafica": "chart", "mapa": "map", "tabla": "table", "infografía": "chart",
        "infografia": "chart", "figura": "chart", "ilustración": "illustration", "imagen": "photo", "fotografía": "photo"}
DPI = 150


def norm(t: str) -> str:
    return " ".join((t or "").split())


def index_by_page():
    """(page number) -> list of index book pages, for matching PDFs to index ids."""
    by = collections.defaultdict(list)
    for p in json.load(open(INDEX, encoding="utf-8")):
        if p["Type"] == "Book":
            by[str(p["Page"])].append(p)
    return by


def match_title(doc, by_page) -> str | None:
    """Index title whose pages best match this PDF's text, from 15 sample pages."""
    votes = collections.Counter()
    for i in range(20, len(doc), max(1, len(doc) // 15)):
        words = set(norm(doc[i].get_text()).lower().split())
        if len(words) < 50:
            continue
        best = max(by_page.get(str(i + 1), []), key=lambda p: len(words & set(norm(p["Text"]).lower().split())),
                   default=None)
        if best and len(words & set(norm(best["Text"]).lower().split())) > 0.5 * len(words):
            votes[best["Title"]] += 1
    return votes.most_common(1)[0][0] if votes else None


def crop(page, rect, path):
    rect = rect & page.rect
    if rect.width < 40 or rect.height < 40:
        return False
    page.get_pixmap(dpi=DPI, clip=rect).save(path)
    return True


def figures_on_page(page, reused_xrefs):
    """[(kind, caption, rect)] for one page."""
    blocks = [b for b in page.get_text("blocks") if b[6] == 0]
    x0 = min((b[0] for b in blocks), default=50) - 4
    x1 = max((b[2] for b in blocks), default=page.rect.width - 50) + 4
    found, taken = [], []
    captions = [b for b in blocks if CAPTION.match(b[4])]
    if len(captions) > 3:  # a list of figures / table of contents, not figures
        captions = []
    for b in captions:
        m = CAPTION.match(b[4])
        top = b[1] - 4
        below = [c for c in blocks if c[1] > b[3] - 1]
        fuente = next((c for c in sorted(below, key=lambda c: c[1]) if norm(c[4]).lower().startswith("fuente")), None)
        if fuente:
            bottom = fuente[3] + 4
        else:
            shapes = [d["rect"] for d in page.get_drawings() if d["rect"].y0 >= b[3] - 2] + \
                     [pymupdf.Rect(i["bbox"]) for i in page.get_image_info() if i["bbox"][1] >= b[3] - 2]
            bottom = max((r.y1 for r in shapes), default=min(page.rect.height - 40, b[3] + page.rect.height * 0.45)) + 4
        rect = pymupdf.Rect(x0, top, x1, bottom)
        found.append((KIND[m.group(1).lower()], norm(b[4]), rect))
        taken.append(rect)
    W, H = page.rect.width, page.rect.height
    for info in page.get_image_info(xrefs=True):
        r = pymupdf.Rect(info["bbox"]) & page.rect
        if r.width < 0.35 * W or r.height < 0.2 * H or info.get("xref") in reused_xrefs:
            continue
        if any((r & t).get_area() > 0.5 * r.get_area() for t in taken):
            continue
        inside = [norm(c[4]) for c in blocks if (pymupdf.Rect(c[:4]) & r).get_area() > 0.6 * pymupdf.Rect(c[:4]).get_area()]
        below = next((norm(c[4]) for c in sorted(blocks, key=lambda c: c[1]) if 0 <= c[1] - r.y1 < 40), "")
        cap = " ".join(inside + ([below] if below else []))[:600]  # text printed on the photo, or just below it
        found.append(("photo", cap, r + (-2, -2, 2, 2)))
        taken.append(r)
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--books-dir", required=True)
    ap.add_argument("--regional-dir", required=True)
    args = ap.parse_args()
    (OUT / "figures").mkdir(parents=True, exist_ok=True)
    files = {k: Path(args.books_dir).expanduser() / v for k, v in BOOKS.items()}
    for pdf in sorted(Path(args.regional_dir).expanduser().rglob("*.pdf")):
        files["region_" + re.sub(r"\W+", "_", pdf.parent.name.split(". ", 1)[-1].lower()).strip("_")] = pdf
    by_page = index_by_page()
    pages_out = open(OUT / "pages.jsonl", "w", encoding="utf-8")
    figs_out = open(OUT / "figures.jsonl", "w", encoding="utf-8")
    summary = []
    for book, path in files.items():
        doc = pymupdf.open(path)
        title = match_title(doc, by_page)
        xref_pages = collections.Counter(i["xref"] for pg in doc for i in pg.get_image_info(xrefs=True) if i.get("xref"))
        reused = {x for x, n in xref_pages.items() if n > 3}
        nfig = collections.Counter()
        for i, page in enumerate(doc):
            text = norm(page.get_text())
            idx = next((p["ID"] for p in by_page.get(str(i + 1), []) if p["Title"] == title), None)
            pages_out.write(json.dumps({"book": book, "file": path.name, "page": i + 1, "index_title": title,
                                        "index_id": idx, "text": text}, ensure_ascii=False) + "\n")
            for k, (kind, cap, rect) in enumerate(figures_on_page(page, reused), start=1):
                fid = f"{book}_p{i + 1}_{k}"
                if crop(page, rect, OUT / "figures" / f"{fid}.png"):
                    nfig[kind] += 1
                    figs_out.write(json.dumps({"figure_id": fid, "book": book, "page": i + 1, "kind": kind,
                                               "caption": cap, "index_title": title, "index_id": idx,
                                               "page_text": text[:3000]}, ensure_ascii=False) + "\n")
        summary.append((book, len(doc), title, dict(nfig)))
        print(f"{book:28} {len(doc):5} pages | index title: {str(title)[:45]:45} | figures {dict(nfig)}", flush=True)
    pages_out.close()
    figs_out.close()
    json.dump(summary, open(OUT / "ingest_summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
