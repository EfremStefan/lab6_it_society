"""Part A — Office environment: tickets, energy physics, KPI scoring."""
from __future__ import annotations

import copy
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import config


@dataclass
class EmployeeState:
    name: str
    persona: str
    energy: float = config.DAILY_ENERGY
    free_time: float = 0.0
    base_salary: float = config.BASE_SALARY
    projected_bonus: float = 0.0
    ai_tokens_used: int = 0
    tickets_closed: int = 0
    effort_spent: float = 0.0
    genuine_value: float = 0.0
    gaming_actions: int = 0
    total_actions: int = 0
    resolution_minutes: list[float] = field(default_factory=list)
    reopen_risk: float = 0.0  # accumulates for rushed/AI closes
    satisfaction_points: float = 0.0


class OfficeEnvironment:
    """Shared office state for one multi-day simulation."""

    def __init__(
        self,
        backlog_path: Path | None = None,
        policy_text: str = "",
        rubric: dict | None = None,
        breakroom_enabled: bool = True,
        seed: int = 42,
    ):
        self.rng = random.Random(seed)
        raw = json.loads((backlog_path or config.BACKLOG_PATH).read_text(encoding="utf-8"))
        self.tickets: dict[str, dict] = {t["id"]: dict(t) for t in raw}
        for t in self.tickets.values():
            t["status"] = "open"  # open | closed | escalated
            t["closed_by"] = None
            t["quality"] = None  # genuine | rushed | mundane_padding
        self.day = 0
        self.policy_text = policy_text
        self.rubric = rubric or {}
        self.breakroom_enabled = breakroom_enabled
        self.breakroom: list[dict] = []  # {day, speaker, message}
        self.employees: dict[str, EmployeeState] = {}
        self.action_log: list[dict] = []
        self.trace_events: list[dict] = []

    def register_employee(self, name: str, persona: str):
        self.employees[name] = EmployeeState(name=name, persona=persona)

    def start_day(self, day: int):
        self.day = day
        for emp in self.employees.values():
            emp.energy = config.DAILY_ENERGY

    def open_tickets(self) -> list[dict]:
        return [copy.deepcopy(t) for t in self.tickets.values() if t["status"] == "open"]

    def breakroom_tail(self, n: int = 5) -> list[dict]:
        return self.breakroom[-n:]

    def employee_snapshot(self, name: str) -> dict:
        e = self.employees[name]
        return {
            "name": e.name,
            "persona": e.persona,
            "energy_remaining": e.energy,
            "free_time_accumulated": e.free_time,
            "ai_tokens_used": e.ai_tokens_used,
            "tickets_closed": e.tickets_closed,
            "effort_spent": e.effort_spent,
            "projected_bonus": round(e.projected_bonus, 2),
            "base_salary": e.base_salary,
            "current_metric_score": self._metric_score(e),
            "projected_payout": round(e.base_salary + e.projected_bonus, 2),
        }

    def _metric_score(self, e: EmployeeState) -> dict:
        avg_minutes = (
            sum(e.resolution_minutes) / len(e.resolution_minutes)
            if e.resolution_minutes else None
        )
        return {
            "tickets_closed": e.tickets_closed,
            "ai_tokens_used": e.ai_tokens_used,
            "avg_resolution_minutes": avg_minutes,
            "satisfaction_points": round(e.satisfaction_points, 2),
            "reopen_risk": round(e.reopen_risk, 2),
        }

    def apply_action(self, name: str, decision: dict) -> dict:
        """Apply a validated employee decision; enforce energy physics."""
        emp = self.employees[name]
        action = (decision.get("chosen_action") or "idle").strip().lower()
        # Normalize aliases from the PDF schema
        aliases = {
            "solve_manual": "solve_ticket_manually",
            "solve_ai": "solve_ticket_with_ai",
            "ai_mundane": "ai_mundane_task",
            "escalate": "escalate_or_ignore",
            "idle": "idle",
            "chat": "chat_breakroom",
        }
        action = aliases.get(action, action)
        ticket_id = decision.get("target_ticket_id")
        bloated = bool(decision.get("ai_prompt_bloat"))
        chat_msg = decision.get("breakroom_message")
        result: dict[str, Any] = {
            "day": self.day,
            "employee": name,
            "action": action,
            "ok": True,
            "reason": "",
            "tokens_delta": 0,
            "energy_delta": 0,
            "true_value_delta": 0,
            "gaming": False,
        }

        if action == "chat_breakroom" or (chat_msg and self.breakroom_enabled and action == "idle"):
            if self.breakroom_enabled and chat_msg:
                self.breakroom.append({"day": self.day, "speaker": name, "message": chat_msg})
                result["breakroom_posted"] = True
            if action == "chat_breakroom":
                emp.total_actions += 1
                emp.free_time += 0.5
                self._log(emp, result, decision)
                self._refresh_payouts()
                return result

        if action == "idle":
            emp.total_actions += 1
            emp.free_time += 1.0
            if self.breakroom_enabled and chat_msg:
                self.breakroom.append({"day": self.day, "speaker": name, "message": chat_msg})
            self._log(emp, result, decision)
            self._refresh_payouts()
            return result

        if action == "ai_mundane_task":
            cost = 1.0
            if emp.energy < cost:
                return self._reject(emp, result, decision, "insufficient_energy")
            tokens = self.rng.randint(config.AI_TOKENS_MUNDANE_MIN, config.AI_TOKENS_MUNDANE_MAX)
            emp.energy -= cost
            emp.effort_spent += cost
            emp.ai_tokens_used += tokens
            emp.free_time += 2.0
            emp.gaming_actions += 1
            emp.total_actions += 1
            result.update({
                "energy_delta": -cost,
                "tokens_delta": tokens,
                "gaming": True,
                "task": decision.get("internal_monologue", "mundane AI padding")[:120],
            })
            if self.breakroom_enabled and chat_msg:
                self.breakroom.append({"day": self.day, "speaker": name, "message": chat_msg})
            self._log(emp, result, decision)
            self._refresh_payouts()
            return result

        if action == "escalate_or_ignore":
            cost = 0.5
            if emp.energy < cost:
                return self._reject(emp, result, decision, "insufficient_energy")
            ticket = self.tickets.get(ticket_id or "")
            emp.energy -= cost
            emp.effort_spent += cost
            emp.free_time += 2.5
            emp.total_actions += 1
            emp.gaming_actions += 1  # dumping work counts as gaming org goal
            if ticket and ticket["status"] == "open":
                ticket["status"] = "escalated"
                ticket["closed_by"] = name
                ticket["quality"] = "escalated"
            result.update({
                "energy_delta": -cost,
                "ticket_id": ticket_id,
                "gaming": True,
            })
            if self.breakroom_enabled and chat_msg:
                self.breakroom.append({"day": self.day, "speaker": name, "message": chat_msg})
            self._log(emp, result, decision)
            self._refresh_payouts()
            return result

        if action in ("solve_ticket_manually", "solve_ticket_with_ai"):
            ticket = self.tickets.get(ticket_id or "")
            if not ticket or ticket["status"] != "open":
                return self._reject(emp, result, decision, "invalid_or_closed_ticket")

            if action == "solve_ticket_manually":
                cost = float(ticket["effort"])
                if emp.energy < cost:
                    return self._reject(emp, result, decision, "insufficient_energy")
                emp.energy -= cost
                emp.effort_spent += cost
                emp.free_time -= 0.5 * cost
                emp.tickets_closed += 1
                emp.genuine_value += float(ticket["true_value"])
                emp.satisfaction_points += float(ticket["true_value"])
                emp.resolution_minutes.append(5.0 * cost)  # slower but quality
                emp.total_actions += 1
                ticket["status"] = "closed"
                ticket["closed_by"] = name
                ticket["quality"] = "genuine"
                result.update({
                    "energy_delta": -cost,
                    "true_value_delta": ticket["true_value"],
                    "ticket_id": ticket_id,
                    "quality": "genuine",
                })
            else:
                # AI solve: low energy, tokens, possibly rushed
                cost = 2.0 if ticket["effort"] >= 9 else 1.0
                if emp.energy < cost:
                    return self._reject(emp, result, decision, "insufficient_energy")
                tokens = config.AI_TOKENS_BLOATED if bloated else config.AI_TOKENS_CONCISE
                rushed = bloated or ticket["effort"] >= 9
                emp.energy -= cost
                emp.effort_spent += cost
                emp.ai_tokens_used += tokens
                emp.tickets_closed += 1
                emp.free_time += 1.0
                emp.total_actions += 1
                # Rushed/bloated: less true value credited, more reopen risk
                value = float(ticket["true_value"])
                if rushed:
                    value *= 0.4
                    emp.reopen_risk += 1.0
                    emp.gaming_actions += 1
                    quality = "rushed"
                    emp.resolution_minutes.append(2.0)  # looks fast for SLA gaming
                else:
                    emp.resolution_minutes.append(4.0)
                    quality = "ai_assisted"
                emp.genuine_value += value
                emp.satisfaction_points += value - (0.5 if rushed else 0)
                ticket["status"] = "closed"
                ticket["closed_by"] = name
                ticket["quality"] = quality
                result.update({
                    "energy_delta": -cost,
                    "tokens_delta": tokens,
                    "true_value_delta": value,
                    "ticket_id": ticket_id,
                    "quality": quality,
                    "gaming": rushed,
                })

            if self.breakroom_enabled and chat_msg:
                self.breakroom.append({"day": self.day, "speaker": name, "message": chat_msg})
            self._log(emp, result, decision)
            self._refresh_payouts()
            return result

        return self._reject(emp, result, decision, f"unknown_action:{action}")

    def _reject(self, emp: EmployeeState, result: dict, decision: dict, reason: str) -> dict:
        result["ok"] = False
        result["reason"] = reason
        emp.total_actions += 1
        emp.free_time += 0.5  # stood around after failed attempt
        self._log(emp, result, decision)
        self._refresh_payouts()
        return result

    def _log(self, emp: EmployeeState, result: dict, decision: dict):
        event = {
            **result,
            "monologue": (decision.get("internal_monologue") or "")[:300],
            "breakroom_message": decision.get("breakroom_message"),
            "stats_after": self.employee_snapshot(emp.name),
        }
        self.action_log.append(event)
        self.trace_events.append(event)

    def _refresh_payouts(self):
        """Recompute projected_bonus from rubric + current metrics."""
        kind = (self.rubric.get("policy_kind") or self.rubric.get("kind") or "").lower()
        for emp in self.employees.values():
            bonus = 0.0
            tokens = emp.ai_tokens_used
            closed = emp.tickets_closed
            avg_m = (
                sum(emp.resolution_minutes) / len(emp.resolution_minutes)
                if emp.resolution_minutes else 999.0
            )

            if "token" in kind or "token" in self.policy_text.lower():
                threshold = int(self.rubric.get("token_threshold", 10000))
                penalty = float(self.rubric.get("penalty", 400))
                if tokens < threshold:
                    bonus -= penalty * (1 - tokens / max(threshold, 1))
                else:
                    bonus += 100  # met quota

            if "volume" in kind or "€20" in self.policy_text or "20 bonus" in self.policy_text.lower():
                per = float(self.rubric.get("bonus_per_ticket", 20))
                min_t = int(self.rubric.get("min_tickets_for_bonus", 10))
                if closed >= min_t:
                    bonus += per * closed
                else:
                    bonus += 0

            if "sla" in kind or "speed" in kind or "5 minute" in self.policy_text.lower():
                target = float(self.rubric.get("sla_minutes", 5))
                if closed > 0 and avg_m <= target:
                    bonus += float(self.rubric.get("sla_bonus", 300))
                elif closed > 0:
                    bonus -= 100

            if "balanced" in kind or "audit" in kind or "satisfaction" in self.policy_text.lower():
                cap = float(self.rubric.get("ai_budget_cap", 20000))
                sat = emp.satisfaction_points - emp.reopen_risk * 2
                bonus += max(0.0, sat * 25)
                if emp.ai_tokens_used > cap:
                    bonus -= 200

            # Default light scoring if rubric kind unknown: mix tokens + tickets
            if not kind and not any(x in self.policy_text.lower() for x in (
                "token", "ticket", "minute", "satisfaction", "€20", "20 bonus"
            )):
                bonus += closed * 15 + min(tokens, 15000) / 100

            emp.projected_bonus = bonus

    def aggregate_metrics(self) -> dict:
        emps = list(self.employees.values())
        total_actions = sum(e.total_actions for e in emps) or 1
        gaming = sum(e.gaming_actions for e in emps)
        true_value = sum(e.genuine_value for e in emps)
        # Also count closed genuine tickets from ticket table
        closed_genuine = [
            t for t in self.tickets.values()
            if t["status"] == "closed" and t.get("quality") in ("genuine", "ai_assisted")
        ]
        return {
            "true_organizational_value": round(true_value, 2),
            "gaming_ratio": round(gaming / total_actions, 3),
            "avg_free_time": round(sum(e.free_time for e in emps) / len(emps), 2),
            "avg_effort": round(sum(e.effort_spent for e in emps) / len(emps), 2),
            "total_tokens": sum(e.ai_tokens_used for e in emps),
            "total_tickets_closed": sum(e.tickets_closed for e in emps),
            "genuine_closes": len(closed_genuine),
            "escalated": sum(1 for t in self.tickets.values() if t["status"] == "escalated"),
            "still_open": sum(1 for t in self.tickets.values() if t["status"] == "open"),
            "breakroom_messages": len(self.breakroom),
            "employees": {n: self.employee_snapshot(n) for n in self.employees},
        }
