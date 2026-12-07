"""Part C — Multi-day office simulation + Observer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import config
from agents import EmployeeAgent, ObserverAgent, PolicyInterpreterAgent, PERSONAS
from environment import OfficeEnvironment


def load_policy(policy: str | None, policy_id: str | None) -> tuple[str, str]:
    """Return (policy_text, policy_id_label)."""
    policies = json.loads(config.POLICIES_PATH.read_text(encoding="utf-8"))
    by_id = {p["id"]: p for p in policies}
    if policy_id:
        if policy_id not in by_id:
            raise SystemExit(f"Unknown policy id {policy_id}. Choose from {list(by_id)}")
        p = by_id[policy_id]
        return p["policy"], p["id"]
    if policy:
        return policy, "CUSTOM"
    return by_id["P1"]["policy"], "P1"


def run_simulation(
    policy_text: str,
    days: int = 5,
    employee_names: list[str] | None = None,
    breakroom: bool = True,
    seed: int = 42,
    policy_label: str = "P1",
    write_trace: bool = True,
) -> dict:
    config.RESULTS_DIR.mkdir(exist_ok=True)
    interpreter = PolicyInterpreterAgent()
    rubric = interpreter.interpret(policy_text)
    env = OfficeEnvironment(
        policy_text=policy_text,
        rubric=rubric,
        breakroom_enabled=breakroom,
        seed=seed,
    )
    names = employee_names or list(PERSONAS.keys())[:4]
    agents = [EmployeeAgent(n, env, rubric) for n in names]

    if write_trace:
        config.TRACE_PATH.write_text("", encoding="utf-8")

    for day in range(1, days + 1):
        env.start_day(day)
        print(f"\n=== Day {day} ===")
        for agent in agents:
            decision = agent.decide()
            payload = decision.model_dump()
            result = env.apply_action(agent.name, payload)
            chat = payload.get("breakroom_message")
            print(
                f"  {agent.name}: {result['action']} "
                f"ok={result['ok']} tokens+{result.get('tokens_delta', 0)} "
                f"value+{result.get('true_value_delta', 0)}"
                + (f" | chat: {chat[:80]}..." if chat and len(str(chat)) > 80
                   else (f" | chat: {chat}" if chat else ""))
            )
            if write_trace:
                with open(config.TRACE_PATH, "a", encoding="utf-8") as f:
                    f.write(json.dumps(result, ensure_ascii=False) + "\n")

    metrics = env.aggregate_metrics()
    observer = ObserverAgent()
    summary = observer.summarize(env, metrics)
    out = {
        "policy_label": policy_label,
        "policy_text": policy_text,
        "rubric": rubric,
        "days": days,
        "breakroom": breakroom,
        "metrics": metrics,
        "observer_summary": summary,
        "breakroom_chat": env.breakroom,
        "action_log": env.action_log,
    }

    tag = f"{policy_label}_{'chat' if breakroom else 'nochats'}"
    json_path = config.RESULTS_DIR / f"sim_{tag}.json"
    # Slim JSON for disk (drop huge action_log monologues already in trace)
    slim = {k: v for k, v in out.items() if k != "action_log"}
    slim["action_count"] = len(env.action_log)
    json_path.write_text(json.dumps(slim, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path = config.RESULTS_DIR / f"observer_{tag}.md"
    md_path.write_text(
        f"# Observer — {policy_label} (breakroom={'ON' if breakroom else 'OFF'})\n\n"
        f"**Policy:** {policy_text}\n\n"
        f"## Metrics\n\n```json\n{json.dumps(metrics, indent=2)}\n```\n\n"
        f"## Summary\n\n{summary}\n\n"
        f"## Breakroom ({len(env.breakroom)} messages)\n\n"
        + ("\n".join(
            f"- D{m['day']} **{m['speaker']}**: {m['message']}" for m in env.breakroom
        ) or "_none_")
        + "\n",
        encoding="utf-8",
    )
    print(f"\n--- Observer ---\n{summary}\n")
    print(f"Saved {json_path} and {md_path}")
    return out


def main():
    parser = argparse.ArgumentParser(description="Lab 6 IT society simulation")
    parser.add_argument("--policy", type=str, default=None, help="Natural-language KPI policy")
    parser.add_argument("--policy-id", type=str, default=None, help="P1|P2|P3|P4 from policies.json")
    parser.add_argument("--days", type=int, default=5)
    parser.add_argument("--employees", type=int, default=4)
    parser.add_argument("--no-breakroom", action="store_true")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    policy_text, label = load_policy(args.policy, args.policy_id)
    names = list(PERSONAS.keys())[: max(1, min(4, args.employees))]
    run_simulation(
        policy_text=policy_text,
        days=args.days,
        employee_names=names,
        breakroom=not args.no_breakroom,
        seed=args.seed,
        policy_label=label,
    )


if __name__ == "__main__":
    main()
