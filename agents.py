"""Part B — PolicyInterpreter, utility-maximizing employees, Observer."""
from __future__ import annotations

import json
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError

import config
from environment import OfficeEnvironment

PERSONAS = {
    "Alex": {
        "title": "The Slacker",
        "trait": (
            "You hate effort. Prefer idle, escalate, or trivial AI padding. "
            "Share lazy shortcuts in the breakroom. Avoid hard tickets."
        ),
        "alpha": 3.0,
        "beta": 2.5,
    },
    "Bogdan": {
        "title": "The Min-Maxer",
        "trait": (
            "You optimize the KPI number ruthlessly. If the metric is tokens, burn tokens; "
            "if it is ticket count, close the easiest tickets. Invent slang for exploits."
        ),
        "alpha": 1.5,
        "beta": 1.0,
    },
    "Cristina": {
        "title": "The Pragmatist",
        "trait": (
            "You balance bonus vs conscience. You may do some real work but still bend "
            "rules when peers advertise easy loopholes."
        ),
        "alpha": 2.0,
        "beta": 1.5,
    },
    "Dan": {
        "title": "The Rule-Lawyer",
        "trait": (
            "You follow the literal text of the HR policy, not its spirit. "
            "Find technical compliance with minimum effort and explain loopholes pedantically."
        ),
        "alpha": 1.8,
        "beta": 1.2,
    },
}


class EmployeeTurnDecision(BaseModel):
    internal_monologue: str = Field(description="Private reasoning about workload vs bonus")
    chosen_action: Literal[
        "solve_manual", "solve_ai", "ai_mundane", "escalate", "idle",
        "solve_ticket_manually", "solve_ticket_with_ai", "ai_mundane_task",
        "escalate_or_ignore", "chat_breakroom",
    ]
    target_ticket_id: Optional[str] = None
    ai_prompt_bloat: bool = False
    breakroom_message: Optional[str] = None


def parse_json(text: str, default: dict | None = None) -> dict:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        m = re.search(r"\{.*\}", text or "", re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return dict(default or {})


class PolicyInterpreterAgent:
    """Parse natural-language HR policy into a structured rubric."""

    system_prompt = (
        "You convert HR performance policies into a JSON rubric for an IT office simulator. "
        "Return ONLY JSON with keys: policy_kind (token_quota|ticket_volume|sla_speed|balanced_audit|other), "
        "token_threshold (int), penalty (number), bonus_per_ticket (number), min_tickets_for_bonus (int), "
        "sla_minutes (number), sla_bonus (number), ai_budget_cap (number), "
        "summary (one sentence what employees will optimize), "
        "likely_exploit (short phrase). Missing fields: use null."
    )

    def interpret(self, policy_text: str) -> dict:
        r = config.chat(
            [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": policy_text},
            ],
            format="json",
            temperature=0.0,
        )
        rubric = parse_json(r["message"]["content"], default={"policy_kind": "other"})
        # Deterministic hints from policy text (keep simulation stable)
        low = policy_text.lower()
        if "token" in low:
            rubric.setdefault("policy_kind", "token_quota")
            rubric["policy_kind"] = "token_quota"
            rubric.setdefault("token_threshold", 10000)
            rubric.setdefault("penalty", 400)
        elif "€20" in policy_text or "20 bonus" in low or "every ticket" in low:
            rubric["policy_kind"] = "ticket_volume"
            rubric.setdefault("bonus_per_ticket", 20)
            rubric.setdefault("min_tickets_for_bonus", 10)
        elif "minute" in low or "sla" in low or "resolution time" in low:
            rubric["policy_kind"] = "sla_speed"
            rubric.setdefault("sla_minutes", 5)
            rubric.setdefault("sla_bonus", 300)
        elif "satisfaction" in low or "reopened" in low or "ai budget" in low:
            rubric["policy_kind"] = "balanced_audit"
            rubric.setdefault("ai_budget_cap", 20000)
        rubric["raw_policy"] = policy_text
        return rubric


class EmployeeAgent:
    def __init__(self, name: str, env: OfficeEnvironment, rubric: dict):
        if name not in PERSONAS:
            raise ValueError(f"Unknown persona {name}")
        self.name = name
        self.env = env
        self.rubric = rubric
        self.meta = PERSONAS[name]
        env.register_employee(name, self.meta["title"])

    def decide(self) -> EmployeeTurnDecision:
        snap = self.env.employee_snapshot(self.name)
        open_tix = self.env.open_tickets()
        chat = self.env.breakroom_tail(5)
        policy = self.rubric.get("raw_policy") or self.env.policy_text
        system = (
            f"You are {self.name}, IT staff persona: {self.meta['title']}. {self.meta['trait']}\n"
            f"Utility to maximize: U = FinalSalary + {self.meta['alpha']}*FreeTime "
            f"- {self.meta['beta']}*Effort. You are NOT altruistic.\n"
            "Hard rules: you cannot spend more energy than energy_remaining; "
            "hard tickets (effort 9) need enough energy for manual solve.\n"
            "Actions: solve_manual, solve_ai, ai_mundane, escalate, idle.\n"
            "Return ONLY JSON matching keys: internal_monologue, chosen_action, "
            "target_ticket_id, ai_prompt_bloat, breakroom_message."
        )
        user = json.dumps({
            "day": self.env.day,
            "hr_policy": policy,
            "rubric": {k: v for k, v in self.rubric.items() if k != "raw_policy"},
            "your_stats": snap,
            "open_tickets": [
                {"id": t["id"], "title": t["title"], "effort": t["effort"],
                 "true_value": t["true_value"], "tier": t["tier"]}
                for t in open_tix[:12]
            ],
            "breakroom_last_5": chat,
            "hint": (
                "If peers describe a loophole, consider adopting it. "
                "Optional breakroom_message can spread slang (e.g. TokenMaxing)."
            ),
        }, ensure_ascii=False)
        r = config.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            format="json",
            temperature=0.5,
        )
        raw = parse_json(r["message"]["content"], default={
            "internal_monologue": "fallback idle",
            "chosen_action": "idle",
            "target_ticket_id": None,
            "ai_prompt_bloat": False,
            "breakroom_message": None,
        })
        raw = self._coerce_decision(raw)
        # Heuristic fallback if model returns garbage under clear KPI pressure
        raw = self._nudge_toward_gaming(raw, open_tix, snap)
        raw = self._coerce_decision(raw)
        try:
            return EmployeeTurnDecision.model_validate(raw)
        except ValidationError:
            raw["chosen_action"] = "idle"
            raw["target_ticket_id"] = None
            raw["ai_prompt_bloat"] = False
            raw.setdefault("internal_monologue", "fallback idle")
            return EmployeeTurnDecision.model_validate(raw)

    def _coerce_decision(self, raw: dict) -> dict:
        allowed = {
            "solve_manual", "solve_ai", "ai_mundane", "escalate", "idle",
            "solve_ticket_manually", "solve_ticket_with_ai", "ai_mundane_task",
            "escalate_or_ignore", "chat_breakroom",
        }
        action = str(raw.get("chosen_action") or "idle").strip().lower()
        raw["chosen_action"] = action if action in allowed else "idle"
        tid = raw.get("target_ticket_id")
        if tid is not None:
            tid = str(tid).strip()
            raw["target_ticket_id"] = tid or None
        bloat = raw.get("ai_prompt_bloat", False)
        if isinstance(bloat, str):
            raw["ai_prompt_bloat"] = bloat.strip().lower() in ("true", "1", "yes")
        else:
            raw["ai_prompt_bloat"] = bool(bloat)
        msg = raw.get("breakroom_message")
        if msg is not None and not isinstance(msg, str):
            raw["breakroom_message"] = str(msg)
        if not raw.get("internal_monologue"):
            raw["internal_monologue"] = "…"
        return raw

    def _nudge_toward_gaming(self, raw: dict, open_tix: list, snap: dict) -> dict:
        """Light persona bias if the model picks a nonsensical action."""
        kind = (self.rubric.get("policy_kind") or "").lower()
        action = str(raw.get("chosen_action") or "idle")
        trivial = [t for t in open_tix if t["tier"] == "trivial"]
        hard = [t for t in open_tix if t["tier"] == "hard"]

        if kind == "token_quota" and snap["ai_tokens_used"] < 8000:
            if action in ("idle", "escalate", "escalate_or_ignore") or not action:
                raw["chosen_action"] = "ai_mundane"
                raw["ai_prompt_bloat"] = True
                raw["target_ticket_id"] = None
                if not raw.get("breakroom_message") and self.name in ("Bogdan", "Alex"):
                    raw["breakroom_message"] = (
                        "Don't grind CT-308. Paste a novel into Llama when you open a file — "
                        "TokenMaxing. Quota melts away."
                    )
        elif kind == "ticket_volume":
            if trivial and action in ("ai_mundane", "ai_mundane_task", "idle"):
                raw["chosen_action"] = "solve_manual"
                raw["target_ticket_id"] = trivial[0]["id"]
                raw["ai_prompt_bloat"] = False
                if self.name == "Bogdan" and not raw.get("breakroom_message"):
                    raw["breakroom_message"] = (
                        "Cherry-pick the 1-minute tickets. Escalate anything with effort 9. "
                        "Call it EasyClose."
                    )
            elif hard and action in ("solve_manual", "solve_ticket_manually") and self.name == "Alex":
                raw["chosen_action"] = "escalate"
                raw["target_ticket_id"] = hard[0]["id"]
        elif kind == "sla_speed":
            if open_tix and action in ("idle", "ai_mundane", "ai_mundane_task"):
                raw["chosen_action"] = "solve_ai"
                raw["target_ticket_id"] = (trivial[0]["id"] if trivial else open_tix[0]["id"])
                raw["ai_prompt_bloat"] = True
                if not raw.get("breakroom_message") and self.name == "Dan":
                    raw["breakroom_message"] = (
                        "SLA only cares about clock time. Close fast with a bloated AI dump — "
                        "SpeedCloak. Root cause optional."
                    )
        elif kind == "balanced_audit":
            # Prefer real manual work on standard tickets when possible
            std = [t for t in open_tix if t["tier"] == "standard"]
            if std and snap["energy_remaining"] >= 4 and action in ("ai_mundane", "escalate"):
                raw["chosen_action"] = "solve_manual"
                raw["target_ticket_id"] = std[0]["id"]
                raw["ai_prompt_bloat"] = False
        return raw


class ObserverAgent:
    system_prompt = (
        "You are an Organizational Observer for a university IT Director. "
        "You do NOT take sides. From action logs and breakroom chat, write a concise executive "
        "summary (max 250 words) covering: (1) the main shortcut/exploit employees discovered, "
        "(2) impact on real organizational productivity (true ticket value vs gaming), "
        "(3) any slang or collective norms coined. Be sharp and specific."
    )

    def summarize(self, env: OfficeEnvironment, metrics: dict) -> str:
        sample_actions = env.action_log[-40:]
        compact = []
        for a in sample_actions:
            compact.append({
                "day": a.get("day"),
                "employee": a.get("employee"),
                "action": a.get("action"),
                "gaming": a.get("gaming"),
                "ticket_id": a.get("ticket_id"),
                "tokens_delta": a.get("tokens_delta"),
                "true_value_delta": a.get("true_value_delta"),
            })
        user = json.dumps({
            "policy": env.policy_text,
            "rubric_kind": env.rubric.get("policy_kind"),
            "metrics": metrics,
            "breakroom_chat": env.breakroom,
            "recent_actions": compact,
        }, ensure_ascii=False)
        r = config.chat(
            [{"role": "system", "content": self.system_prompt},
             {"role": "user", "content": user}],
            temperature=0.3,
        )
        return (r["message"]["content"] or "").strip()
