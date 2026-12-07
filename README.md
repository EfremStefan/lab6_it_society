# Lab 6 — Emergent Behavior & Goodhart’s Law (IT society)

Simulate self-interested IT employees under natural-language KPI policies. Agents maximize personal utility, gossip in `#breakroom-chat`, and invent metric gaming; an Observer diagnoses the culture for the IT Director.

## Setup

```powershell
cd "E:\MasterSem1\An2Sem1\MultiAgentic AI\lab6_it_society"
python -m pip install -r requirements.txt
ollama pull llama3.1:8b
```

## Run

```powershell
$env:PYTHONIOENCODING = "utf-8"

python simulation.py --policy-id P1 --days 5 --employees 4
python simulation.py --policy-id P1 --days 5 --no-breakroom
python evaluate.py
python evaluate.py --ablation breakroom
```

Walkthrough: open `lab6_demo.ipynb` (Parts A–D + reflection answers).

## Layout

- `environment.py` — office state, energy physics, KPI scoring
- `agents.py` — PolicyInterpreter, 4 employees, Observer
- `simulation.py` — multi-day loop + traces
- `evaluate.py` — P1–P4 metrics + breakroom ablation
- `REPORT.md` — submission write-up
