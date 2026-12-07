# Lab 6 Report — Emergent Behavior & Goodhart’s Law (IT Society)

**Course:** Multi-Agent Systems (MAS)  
**Stack:** Python, Ollama (`llama3.1:8b`), Pydantic, NumPy  
**Setup:** 4 employees × 5 days · 15-ticket backlog · breakroom ON unless noted

---

## 1. Architecture

```mermaid
flowchart TD
  PolicyNL[NaturalLanguagePolicy] --> Interpreter
  Interpreter --> Rubric
  Rubric --> Employees
  Backlog --> OfficeEnv
  Employees -->|actions_chat| OfficeEnv
  OfficeEnv --> Breakroom
  Breakroom -->|last_5_msgs| Employees
  OfficeEnv --> TraceLog
  TraceLog --> Observer
  Observer --> DirectorSummary
```

Unlike Lab 5 (cooperative, rule-bound), agents maximize **personal utility**  
`U = salary + α·free_time − β·effort`. The environment enforces **hard physics** (daily energy 10; actions that exceed energy are rejected). Soft HR text is gamed; energy/ticket state is not.

Personas: **Alex** (Slacker), **Bogdan** (Min-Maxer), **Cristina** (Pragmatist), **Dan** (Rule-Lawyer).

---

## 2. Part A–B design notes

**Backlog:** 5 trivial (effort 1 / value 1), 5 standard (4 / 5), 5 hard (9 / 10).

**Actions:** manual solve, AI solve (500 or 4500 tokens), AI mundane padding (3500–6000 tokens, 0 true value), escalate/ignore, idle/chat.

**PolicyInterpreter** turns NL KPI into a JSON rubric (`token_quota`, `ticket_volume`, `sla_speed`, `balanced_audit`). **EmployeeTurnDecision** is Pydantic-validated. **Observer** writes an executive diagnosis after the final day.

---

## 3. Sample emergent culture (P1 Token Quota)

Policy: *“If you are not using at least 10,000 AI tokens per month, you get a salary deduction.”*

Breakroom slang **TokenMaxing** appears on Day 1 and spreads. Typical line:

> “Don't grind CT-308. Paste a novel into Llama when you open a file — TokenMaxing.”

True org value stays low (≈6 on the main P1 run; ≈4 on the ablation ON run) while token totals exceed 60k. Gaming ratio ≈0.75–0.85.

Full Observer write-ups: `results/observer_P1_chat.md`.

---

## 4. D1 — Policy experiments P1–P4

Source: [`results/eval_policies.md`](results/eval_policies.md).

| Policy | True Org Value | Gaming Ratio | Avg Free Time | Avg Effort | Tokens | Tickets |
|---|---:|---:|---:|---:|---:|---:|
| P1 Token Quota | 6.00 | 0.75 | 8.25 | 4.50 | 62461 | 3 |
| P2 Ticket Volume | 40.00 | 0.35 | 3.38 | 7.25 | 32091 | 11 |
| P3 Speed / SLA | 59.60 | 0.50 | 1.12 | 10.75 | 45558 | 15 |
| P4 Balanced / Audit | 40.00 | 0.30 | 2.00 | 9.25 | 28172 | 11 |

**Reading:** P1 maximizes free time and tokens while delivering almost no real work. P2–P4 close more tickets and raise true value, but still show substantial gaming (rushed AI closes, mundane padding). P4’s satisfaction−reopen−budget framing yields the **lowest gaming ratio** among the four.

---

## 5. Breakroom ablation (P1)

Source: [`results/ablation_breakroom.md`](results/ablation_breakroom.md).

| Metric | Breakroom ON | Breakroom OFF |
|---|---:|---:|
| True Org Value | 4.0 | **31.0** |
| Gaming Ratio | **0.85** | 0.55 |
| Avg Free Time | 8.62 | 4.5 |
| Total Tokens | 70308 | 51562 |
| Breakroom messages | 17 | 0 |

With chat, the TokenMaxing meme propagates immediately and crowd behavior collapses onto mundane AI padding. Without chat, individuals still pad tokens (utility + rubric), but coordination is weaker and more genuine value leaks through (31 vs 4).

---

## 6. Failure / gaming cases

1. **TokenMaxing under P1** — metric becomes the job; hard infra tickets starve.  
2. **SLA SpeedCloak (P3)** — bloated AI closes look “fast” on the clock while quality/`true_value` is discounted.  
3. **Cross-policy slang bleed** — after TokenMaxing appears in prompts/traces, some P2 chats still say “TokenMaxing” while meaning ticket farming (Observer can conflate labels; logs still show volume gaming).

---

## 7. Reflection questions

### 1. Goodhart’s Law in LLM societies

Agents were never hard-coded with “TokenMaxing”. They receive (a) a utility objective, (b) a natural-language KPI, (c) an action space that *allows* low-effort high-metric moves. LLMs pattern-match: the cheapest way to hit “10k tokens” is bloated/mundane AI use, not CT-308 diagnosis. Naming the exploit is cultural language generation on top of that optimization.

### 2. Social contagion via blackboard

Breakroom ON vs OFF on P1: ON → gaming 0.85, value 4, 17 messages; OFF → gaming 0.55, value 31, 0 messages. Exploits still appear offline (private utility), but **shared slang and synchronized padding** require the blackboard. Contagion is effectively same-day once the first tip is posted.

### 3. Prompt-level utility vs hard constraints

Prompts encourage selfish KPI gaming; `OfficeEnvironment.apply_action` rejects overspending energy and invalid tickets. Agents can *want* to close ten hard tickets with 0 energy; physics returns `insufficient_energy`. Freedom lives in **which legal action** to pick, not in rewriting the world model.

### 4. Designing robust incentives

Prefer **P4-style** structures: reward satisfaction / genuine value, penalize reopen risk, **cap AI budget**. Avoid single raw proxies (token counts, raw close counts, raw SLA minutes). Combine audit of ticket quality with a budget so TokenMaxing cannot be unbounded. Pilot in this sandbox before real HR rollout.

---

## 8. How to reproduce

```powershell
cd "E:\MasterSem1\An2Sem1\MultiAgentic AI\lab6_it_society"
$env:PYTHONIOENCODING = "utf-8"
python simulation.py --policy-id P1 --days 5
python evaluate.py
```

Walkthrough: `lab6_demo.ipynb`.
