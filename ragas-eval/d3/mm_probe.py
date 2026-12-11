"""Load jina-embeddings-v4 on Apple MPS, embed a few figures and a text query, report speed and a sanity ranking."""
import json
import sys
import time
from pathlib import Path

import torch
from PIL import Image
from transformers import AutoModel

D3 = Path(__file__).resolve().parent.parent / "data" / "d3"
dev = "mps" if torch.backends.mps.is_available() else "cpu"
t = time.time()
model = AutoModel.from_pretrained("jinaai/jina-embeddings-v4", trust_remote_code=True, torch_dtype=getattr(torch, __import__("os").environ.get("MM_DTYPE", "bfloat16"))).to(dev)
print(f"loaded on {dev} in {time.time() - t:.0f}s", flush=True)
figs = [json.loads(l) for l in open(D3 / "figures.jsonl", encoding="utf-8")]
pick = [f for f in figs if f["kind"] == "chart"][:4] + [f for f in figs if f["kind"] == "map"][:2] + \
       [f for f in figs if f["kind"] == "photo"][:2]
imgs = [Image.open(D3 / "figures" / f"{f['figure_id']}.png").convert("RGB") for f in pick]
t = time.time()
with torch.no_grad():
    iv = model.encode_image(images=imgs, task="retrieval", batch_size=4)
dt = (time.time() - t) / len(imgs)
print(f"image embedding: {dt:.2f}s per figure, dim {len(iv[0])}", flush=True)
q = sys.argv[1] if len(sys.argv) > 1 else pick[0]["caption"]
with torch.no_grad():
    qv = model.encode_text(texts=[q], task="retrieval", prompt_name="query")
sims = [float(torch.nn.functional.cosine_similarity(qv[0].float().cpu(), v.float().cpu(), dim=0)) for v in iv]
print("query:", q[:100])
for f, s in sorted(zip(pick, sims), key=lambda x: -x[1]):
    print(f"  {s:.3f} {f['figure_id']:28} {f['kind']:6} {f['caption'][:70]}")
