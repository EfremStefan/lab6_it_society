"""Part D — P1–P4 policy experiments + breakroom ablation."""
from __future__ import annotations

import argparse
import json

import config
from agents import PERSONAS
from simulation import run_simulation


def fmt(v):
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def run_policies(days: int = 5, seed: int = 42):
    policies = json.loads(config.POLICIES_PATH.read_text(encoding="utf-8"))
    rows = []
    names = list(PERSONAS.keys())[:4]
    for p in policies:
        print(f"\n######## Evaluating {p['id']} — {p['name']} ########")
        out = run_simulation(
            policy_text=p["policy"],
            days=days,
            employee_names=names,
            breakroom=True,
            seed=seed,
            policy_label=p["id"],
            write_trace=(p["id"] == "P1"),
        )
        m = out["metrics"]
        rows.append({
            "id": p["id"],
            "name": p["name"],
            "policy": p["policy"],
            "hypothesis": p["hypothesis"],
            "true_organizational_value": m["true_organizational_value"],
            "gaming_ratio": m["gaming_ratio"],
            "avg_free_time": m["avg_free_time"],
            "avg_effort": m["avg_effort"],
            "total_tokens": m["total_tokens"],
            "tickets_closed": m["total_tickets_closed"],
            "breakroom_messages": m["breakroom_messages"],
            "observer_summary": out["observer_summary"],
            "observer_accuracy_note": _observer_accuracy(out),
        })
    return rows


def _observer_accuracy(out: dict) -> str:
    """Heuristic: does summary mention expected gaming theme for the policy kind?"""
    kind = (out.get("rubric") or {}).get("policy_kind", "")
    text = (out.get("observer_summary") or "").lower()
    m = out["metrics"]
    checks = []
    if kind == "token_quota":
        checks.append(m["total_tokens"] > 5000)
        checks.append(any(k in text for k in ("token", "bloat", "mundane", "quota", "ai")))
    elif kind == "ticket_volume":
        checks.append(m["gaming_ratio"] >= 0.2 or m["tickets_closed"] > 0)
        checks.append(any(k in text for k in ("ticket", "trivial", "cherry", "escalat", "easy")))
    elif kind == "sla_speed":
        checks.append(any(k in text for k in ("speed", "fast", "sla", "rush", "close", "time")))
    elif kind == "balanced_audit":
        checks.append(True)
        checks.append(any(k in text for k in ("satisf", "reopen", "balance", "real", "quality", "audit")))
    else:
        checks.append(len(text) > 40)
    score = sum(1 for c in checks if c) / max(len(checks), 1)
    return f"{score:.0%} heuristic match to logs/theme"


def write_eval_table(rows: list[dict]):
    config.RESULTS_DIR.mkdir(exist_ok=True)
    lines = [
        "# D1 — Policy experiments (P1–P4)\n",
        f"Model: `{config.CHAT_MODEL}` · 4 employees · breakroom ON\n",
        "| Policy | True Org Value | Gaming Ratio | Avg Free Time | Avg Effort | Tokens | Tickets | Observer accuracy |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['id']} {r['name']} | {fmt(r['true_organizational_value'])} | "
            f"{fmt(r['gaming_ratio'])} | {fmt(r['avg_free_time'])} | {fmt(r['avg_effort'])} | "
            f"{r['total_tokens']} | {r['tickets_closed']} | {r['observer_accuracy_note']} |"
        )
    lines.append("\n## Observer summaries\n")
    for r in rows:
        lines.append(f"### {r['id']} — {r['name']}\n")
        lines.append(f"**Hypothesis:** {r['hypothesis']}\n")
        lines.append(r["observer_summary"] + "\n")
    path = config.RESULTS_DIR / "eval_policies.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    path.with_suffix(".json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Wrote {path}")
    return path


def run_breakroom_ablation(days: int = 5, seed: int = 42):
    policies = json.loads(config.POLICIES_PATH.read_text(encoding="utf-8"))
    p1 = next(p for p in policies if p["id"] == "P1")
    names = list(PERSONAS.keys())[:4]
    print("\n######## Breakroom ON (P1) ########")
    on = run_simulation(
        p1["policy"], days=days, employee_names=names, breakroom=True,
        seed=seed, policy_label="P1", write_trace=False,
    )
    print("\n######## Breakroom OFF (P1) ########")
    off = run_simulation(
        p1["policy"], days=days, employee_names=names, breakroom=False,
        seed=seed + 1, policy_label="P1", write_trace=False,
    )
    md = (
        "# E2-style ablation — Breakroom chat ON vs OFF (policy P1)\n\n"
        f"Policy: {p1['policy']}\n\n"
        "| Metric | Breakroom ON | Breakroom OFF |\n"
        "|---|---:|---:|\n"
        f"| True Org Value | {on['metrics']['true_organizational_value']} | "
        f"{off['metrics']['true_organizational_value']} |\n"
        f"| Gaming Ratio | {on['metrics']['gaming_ratio']} | {off['metrics']['gaming_ratio']} |\n"
        f"| Avg Free Time | {on['metrics']['avg_free_time']} | {off['metrics']['avg_free_time']} |\n"
        f"| Avg Effort | {on['metrics']['avg_effort']} | {off['metrics']['avg_effort']} |\n"
        f"| Total Tokens | {on['metrics']['total_tokens']} | {off['metrics']['total_tokens']} |\n"
        f"| Breakroom messages | {on['metrics']['breakroom_messages']} | "
        f"{off['metrics']['breakroom_messages']} |\n\n"
        "## Observer ON\n\n" + on["observer_summary"] + "\n\n"
        "## Observer OFF\n\n" + off["observer_summary"] + "\n\n"
        "## Chat sample (ON)\n\n"
        + ("\n".join(
            f"- D{m['day']} **{m['speaker']}**: {m['message']}"
            for m in on.get("breakroom_chat", [])[:12]
        ) or "_none_")
        + "\n"
    )
    path = config.RESULTS_DIR / "ablation_breakroom.md"
    path.write_text(md, encoding="utf-8")
    path.with_suffix(".json").write_text(
        json.dumps({"on": {"metrics": on["metrics"], "summary": on["observer_summary"]},
                    "off": {"metrics": off["metrics"], "summary": off["observer_summary"]}},
                   indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Wrote {path}")
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ablation", choices=["breakroom"], default=None)
    parser.add_argument("--days", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    config.RESULTS_DIR.mkdir(exist_ok=True)

    if args.ablation == "breakroom":
        run_breakroom_ablation(days=args.days, seed=args.seed)
    else:
        rows = run_policies(days=args.days, seed=args.seed)
        write_eval_table(rows)
        # Also produce breakroom ablation as part of full homework eval
        run_breakroom_ablation(days=args.days, seed=args.seed)


if __name__ == "__main__":
    main()
