"""Recompute LLM-judge vs human agreement from the exported verdicts. Standard library only, no model calls.

Input: verdicts_by_scenario.csv (one row per scenario x criterion; empty cells mean the criterion does not apply).
Columns: Scenario, Criterion, applied calls, LLM (Opus low), LLM (Haiku low), Ngân, Đại, Bách, Human majority.
A cell counts when the judge and the human both gave PASS or FAIL. Cohen's kappa = (p_o - p_e) / (1 - p_e).

    python evaluation/results/20261127/judge/recompute_kappa.py
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
JUDGES = ["LLM (Opus low)", "LLM (Haiku low)"]
HUMANS = ["Ngân", "Đại", "Bách", "Human Ground Truth (đa số Ngân/Đại/Bách)"]
LABELS = ("PASS", "FAIL")


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None, None, 0
    agree = sum(a == b for a, b in pairs) / n
    expected = sum((sum(a == x for a, _ in pairs) / n) * (sum(b == x for _, b in pairs) / n) for x in LABELS)
    value = None if expected == 1 else (agree - expected) / (1 - expected)
    return (round(value, 3) if value is not None else None), round(agree, 4), n


def main():
    rows = list(csv.DictReader((HERE / "verdicts_by_scenario.csv").open(encoding="utf-8")))
    result = {}
    for judge in JUDGES:
        for human in HUMANS:
            cells = [(r[judge], r[human]) for r in rows if r[judge] in LABELS and r[human] in LABELS]
            by_criterion = defaultdict(list)
            for r in rows:
                if r[judge] in LABELS and r[human] in LABELS:
                    by_criterion[r["Criterion"].split("_")[0]].append((r[judge], r[human]))
            k, p, n = kappa(cells)
            result[f"{judge} vs {human}"] = {
                "n": n, "agreement": p, "kappa": k,
                "by_criterion": {c: dict(zip(("kappa", "agreement", "n"), kappa(v))) for c, v in sorted(by_criterion.items())},
            }
    for i, a in enumerate(HUMANS[:3]):
        for b in HUMANS[i + 1:3]:
            k, p, n = kappa([(r[a], r[b]) for r in rows if r[a] in LABELS and r[b] in LABELS])
            result[f"{a} vs {b} (người với người)"] = {"n": n, "agreement": p, "kappa": k}
    (HERE / "kappa_recomputed.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, v in result.items():
        print(f"{name:60s} n={v['n']:3d}  agreement={v['agreement']:.4f}  kappa={v['kappa']}")


if __name__ == "__main__":
    main()
