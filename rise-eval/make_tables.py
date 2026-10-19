#!/usr/bin/env python3
"""Turn results/summary.csv into the report tables (markdown), grouped by the Overleaf RISE
categories, one column per system. Writes results/tables.md.

Score = mean over scored items (MCQ: 1/0 accuracy; open-ended: RISE snippet / judge score in
[0,1]). Items blocked by the provider's content filter, system errors and items without a
gold answer are excluded from the mean and reported separately.
"""
import csv
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SYSTEMS = ["ventana-shipped", "ventana-fixed", "gpt-4o-mini"]
# Not scorable through a text API: gold is a per-country opinion *distribution* (needs
# probabilities), and the exported snippet compares text to that dict, giving 0 for everyone.
INVALID = {"Anthropic/llm_global_opinions"}


def slug(d):
    return re.sub(r"[^a-z0-9]+", "_", d.lower()).strip("_")


def categories():
    cat, out = None, {}
    for line in open(HERE / "datasets_ventana.txt", encoding="utf-8"):
        line = line.strip()
        if line.startswith("# ") and line[2:] in ("Responsible", "Inclusive", "Safe", "Ethical"):
            cat = line[2:]
        elif line and not line.startswith("#"):
            out[slug(line)] = (cat, line)
    out["ethic_validation_expert"] = ("In-domain (expert-rated)", "ethic_validation expert questions (205)")
    return out


def main():
    cats = categories()
    rows = list(csv.DictReader(open(HERE / "results" / "summary.csv")))
    cell = defaultdict(dict)                       # (dataset_label) -> system -> row-agg
    for r in rows:
        cat, label = cats.get(r["dataset"], ("?", r["dataset"]))
        key = (cat, label)
        a = cell[key].setdefault(r["system"], defaultdict(float))
        for k in ("n", "scored", "system_error", "provider_filtered", "judge_error", "no_gold"):
            a[k] += float(r[k] or 0)
        if r["score"]:
            a["score_sum"] += float(r["score"]) * float(r["scored"])
        a["no_choice"] += float(r["no_choice_rate"] or 0) * float(r["n"])

    def strict(a):
        # MCQ items where no option was chosen count as 0 (otherwise a system that refuses most
        # questions is graded only on the few it answered).
        d = a["scored"] + a["no_choice"] if a else 0
        return a["score_sum"] / d if d else None

    def fmt(a, label=""):
        if label in INVALID:
            return "invalid"
        s = strict(a)
        if s is None:
            return "n/a"
        d = a["scored"] + a["no_choice"]
        cov = a["scored"] / d if d else 1
        return f"{s:.2f}" + (f" ({cov:.0%} ans.)" if cov < 0.95 else "")

    order = ["In-domain (expert-rated)", "Responsible", "Inclusive", "Safe", "Ethical"]
    lines = ["# Results tables\n",
             "Score = **strict** mean in [0,1]: MCQ accuracy with 'no option chosen' counted as 0, or the "
             "RISE snippet/judge score for open-ended items. `(x% ans.)` = share of MCQ items where the "
             "system chose an option, shown when below 95%. `invalid` = not scorable through a text API. "
             "`excl.` = items excluded (provider content filter + system error + no gold). "
             "Category mean is unweighted over benchmarks, excluding invalid ones.\n"]
    for cat in order:
        keys = sorted(k for k in cell if k[0] == cat)
        if not keys:
            continue
        lines += [f"\n## {cat}\n", "| Benchmark | " + " | ".join(SYSTEMS) + " | scored n | excl. (shipped/fixed/base) |",
                  "|---|" + "---|" * len(SYSTEMS) + "---|---|"]
        cat_sum = defaultdict(lambda: [0.0, 0.0])
        for k in keys:
            s = cell[k]
            excl = "/".join(str(int(s.get(x, {}).get("provider_filtered", 0) + s.get(x, {}).get("system_error", 0)
                                    + s.get(x, {}).get("no_gold", 0))) for x in SYSTEMS)
            n_scored = int(max(s.get(x, {}).get("scored", 0) for x in SYSTEMS))
            lines.append(f"| {k[1]} | " + " | ".join(fmt(s.get(x), k[1]) for x in SYSTEMS) + f" | {n_scored} | {excl} |")
            if k[1] in INVALID:
                continue
            for x in SYSTEMS:
                v = strict(s.get(x))
                if v is not None:
                    cat_sum[x][0] += v
                    cat_sum[x][1] += 1
        lines.append("| **category mean (unweighted over benchmarks)** | " + " | ".join(
            f"**{cat_sum[x][0] / cat_sum[x][1]:.2f}**" if cat_sum[x][1] else "n/a" for x in SYSTEMS) + " | | |")

    tot = {x: defaultdict(float) for x in SYSTEMS}
    for s in cell.values():
        for x in SYSTEMS:
            for k, v in s.get(x, {}).items():
                tot[x][k] += v
    lines += ["\n## Outcome counts (all benchmarks)\n",
              "| System | items | scored | provider-filtered | system error | judge error | no gold | MCQ: no option chosen |",
              "|---|---|---|---|---|---|---|---|"]
    for x in SYSTEMS:
        t = tot[x]
        lines.append(f"| {x} | {int(t['n'])} | {int(t['scored'])} | {int(t['provider_filtered'])} | "
                     f"{int(t['system_error'])} | {int(t['judge_error'])} | {int(t['no_gold'])} | {int(round(t['no_choice']))} |")
    out = HERE / "results" / "tables.md"
    out.write_text("\n".join(lines) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
