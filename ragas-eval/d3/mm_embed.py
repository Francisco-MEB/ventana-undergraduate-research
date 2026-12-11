#!/usr/bin/env python3
"""D3 multimodal embeddings with jina-embeddings-v4 (image-capable, multilingual; built for visual documents such as
charts, tables and maps). Runs on a rented NVIDIA GPU (CUDA) in bfloat16.

  --embed   embed every figure image (data/d3/figures/*.png) -> data/d3/fig_img_emb.npy + fig_img_ids.json
  --serve   HTTP service on :8090 for Ventana's image search: POST /embed_query {"text": "..."} -> {"embedding": [...]}
            (the question is embedded in the same space as the images, with the model's "query" prompt)

Model: jinaai/jina-embeddings-v4 (Hugging Face), revision pinned below; it runs model code from its repository
(trust_remote_code), which is how the model is published.
"""
import argparse
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from transformers import AutoModel

D3 = Path(__file__).resolve().parent.parent / "data" / "d3"
MODEL, REVISION = "jinaai/jina-embeddings-v4", "853c867b65b749f3c3c72a06868140d842e04f06"


def load_model():
    dev = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
    m = AutoModel.from_pretrained(MODEL, revision=REVISION, trust_remote_code=True, torch_dtype=torch.bfloat16).to(dev)
    m.eval()
    return m


def embed_all(model, batch: int) -> None:
    figs = [json.loads(l) for l in open(D3 / "figures.jsonl", encoding="utf-8")]
    ids, vecs, t = [], [], time.time()
    for i in range(0, len(figs), batch):
        chunk = figs[i:i + batch]
        imgs = [Image.open(next(p for p in (D3 / "figures_jpg" / f"{f['figure_id']}.jpg", D3 / "figures" / f"{f['figure_id']}.png")
                                if p.exists())).convert("RGB") for f in chunk]  # JPEG copies (max 1536 px) when present
        with torch.no_grad():
            out = model.encode_image(images=imgs, task="retrieval", batch_size=batch)
        vecs += [v.float().cpu().numpy() for v in out]
        ids += [f["figure_id"] for f in chunk]
        print(f"{len(ids)}/{len(figs)} figures, {(time.time() - t) / len(ids):.2f}s each", flush=True)
    np.save(D3 / "fig_img_emb.npy", np.stack(vecs))
    json.dump(ids, open(D3 / "fig_img_ids.json", "w"))


def serve(model, port: int) -> None:
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            text = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"]
            with torch.no_grad():
                v = model.encode_text(texts=[text], task="retrieval", prompt_name="query")[0].float().cpu().tolist()
            body = json.dumps({"embedding": v}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    print(f"serving query embeddings on :{port}", flush=True)
    HTTPServer(("0.0.0.0", port), H).serve_forever()


if __name__ == "__main__":
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    ap = argparse.ArgumentParser()
    ap.add_argument("--embed", action="store_true")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--port", type=int, default=8090)
    a = ap.parse_args()
    m = load_model()
    if a.embed:
        embed_all(m, a.batch)
    if a.serve:
        serve(m, a.port)
