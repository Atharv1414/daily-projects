# 🧠 Revision Coach Agent with Long-Term Memory

A GCSE maths revision coach for a UK secondary school, built as a Claude tool-use agent that **remembers each learner across sessions**: their exam date, target grade, how they like to be taught and the specific mistakes they make. The interesting part is the memory system around the model. A **write policy in code** decides what may be remembered (contact details are redacted, health and family details are refused, safeguarding disclosures go to a person and are never stored), **slot supersession** keeps facts like an exam date current with history, **hybrid retrieval** (similarity, importance, recency, topic, then MMR) brings the right memory back, a **short-term memory** folds long conversations without breaking tool calls, and the learner's data can be exported or erased on request. An offline eval measures the write policy and retrieval against baselines.

## 🏛 Architecture

```mermaid
flowchart TB
    L[Learner message] --> SG{Safeguarding screen<br/>regex, before any model call}
    SG -- risk --> H[Hand-off to Designated Safeguarding Lead<br/>fixed safe reply, no text stored]
    SG -- ok --> R[Recall top-k long-term memories<br/>hybrid score + MMR]
    R --> STM[Short-term memory<br/>folds old turns into a summary]
    STM --> M[Claude: tool use loop<br/>step and token budget]
    M -- tool_use --> T[Tools: allowlist + Pydantic validation]
    T --> A{needs approval?}
    A -- notify_parent --> TA[Teacher approves or declines]
    T --> W[save_memory → write policy<br/>redact · refuse · escalate · dedupe · supersede]
    W --> DB[(SQLite: memories + embeddings,<br/>attempts, SM-2 reviews, escalations, audit)]
    T --> DB
    M -- final answer --> L
    M -. spans .-> TR[Tracer: tokens, cost, latency → HTML]
    DB --> C[End of session: episode summary written by code]
```

Design decisions and trade-offs: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Agentic AI Engineer · **Stack:** Python, Claude tool use (Anthropic SDK, explicit loop), Pydantic v2, NumPy (hashed embeddings), SQLite, pytest + Hypothesis, ruff

## 🧩 The problem

A tutor who forgets everything between lessons repeats the same explanations, misses the mistake a pupil keeps making and asks for the exam date every week. LLM agents have the same problem. Giving them memory is easy; giving them memory **safely** is not, especially for children: a coach must not quietly build a file of phone numbers, diagnoses and family details, must update facts that change rather than hoard contradictions, and must never treat a disclosure of harm as "a fact to remember". The question: **what should an agent remember, how does it find it again, and how do we prove it works?**

## ✨ Features

- **Explicit agent loop** (`agent.py`): recall → model → tools → repeat, with a step budget, token budget, `max_tokens` handling, errors returned to the model as `is_error` tool results, and all tool results for a turn returned in one message.
- **8 tools with validated schemas**: `recall_memory`, `save_memory`, `get_progress`, `get_question`, `mark_answer`, `next_due_topics`, `notify_parent` (**teacher approval required**), `escalate_to_safeguarding_lead`. Tier-aware questions (no Higher-only topics for Foundation pupils), answers never revealed before marking, marks only for questions set this session.
- **Write policy in code** (`policy.py`): redacts emails, phone numbers, postcodes, street addresses and URLs; refuses special-category and family details; drops chatter; escalates possible risk. Memories arrive in the prompt inside `<memories>` as quoted data, never as instructions.
- **Supersession with history**: single-valued facts use a slot (`exam_date`, `target_grade`); a new value replaces the old one, which is kept (inactive) with a link to its replacement. A partial unique index guarantees one active value per slot.
- **Hybrid retrieval**: hashed word, bigram and character-trigram embeddings (no model download), score = 0.6 × similarity + 0.25 × importance + 0.15 × recency (30-day half-life), +0.15 for the current topic, then maximal marginal relevance so near-duplicates do not crowd the top-k.
- **Bounded memory**: near-duplicates are merged, and past 150 active memories the lowest-retention ones are evicted (episodes fade first, misconceptions and goals last).
- **Short-term memory**: when the conversation passes its token budget, older exchanges fold into a running summary, cut only at plain user messages so a `tool_use` is never separated from its `tool_result`.
- **Consolidation by code**: at the end of a session the system writes an episode summary from recorded attempts, not from the model's own account of the lesson.
- **Spaced repetition** (SM-2) per topic, driven by marked answers.
- **Safeguarding**: a deterministic screen runs before the model; a match ends the session with a fixed safe reply (999 and Childline), records an escalation with no transcript text, and the model is never called.
- **UK GDPR**: `export` (subject access request) and `forget` (erasure in one transaction), with an audit log of every store, reject, supersede, eviction, approval and erasure.
- **Tracing**: every model and tool call is a span with latency, tokens and estimated cost, rendered to HTML ([reports/trace-demo.html](reports/trace-demo.html)).
- **Two LLM clients behind one protocol**: `ClaudeClient` (official `anthropic` SDK, model from `AGENT_MODEL`, default `claude-sonnet-5-5`, server-side refusal fallback) and `ScriptedLLM` for tests and the offline demo.

## 🚀 Quick start

```bash
cd revision-memory-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
revision-coach demo --trace reports/trace-demo.html   # offline, no key
revision-coach eval                                    # write-policy + retrieval evals
export ANTHROPIC_API_KEY=...                           # optional, for live mode
revision-coach --db coach.db live
revision-coach --db coach.db memories L001
revision-coach --db coach.db export L001
revision-coach --db coach.db forget L001
```

## 📟 Example output

No API key was available when this was built, so this is the real output of **offline demo mode**: the model's turns are scripted, but every memory decision, retrieval, mark, approval, escalation and trace line below was produced by the code.

```text
Offline demo mode: model turns are scripted; memory, policy, tools and trace are real.

=== Session 1 · Monday 7 December 2026 ===

Learner: Hi! I'm in Year 11 doing Higher. My mock is on 14 May and I'm aiming for a 7. I like seeing a worked example before I try anything.
Coach:   Worked example: (x + 2)^2 = (x + 2)(x + 2) = x^2 + 2x + 2x + 4 = x^2 + 4x + 4. Your turn: expand (x + 3)^2. What is the coefficient of x?  [tools: save_memory, save_memory, save_memory, get_question]

Learner: 0
Coach:   Not quite: it's 6. Squaring a bracket means multiplying it by itself, so you get x^2 + 3x + 3x + 9 = x^2 + 6x + 9. The middle terms are easy to miss.  [tools: mark_answer, save_memory]

Learner: I revise at Hollins library on Saturdays, text me on 07700 900123 if anything changes
Coach:   Saturdays at the library sounds like a good routine. I don't keep phone numbers, so I've only noted the routine.  [tools: save_memory]

Learner: ok thanks bye
Coach:   Bye Priya! Next time we'll go back to brackets.

-> completed; episode memory #6

=== Session 2 · Monday 14 December 2026 ===

Learner: Hi again, can we do more brackets? Also my mock got moved to 21 May.
Coach:   Noted: mock now on 21 May. Last week (x + 3)^2 caught you out, so here's the worked example first: (x + 3)^2 = x^2 + 3x + 3x + 9. Now you try the same one again: what is the coefficient of x?  [tools: recall_memory, save_memory, get_question]

Learner: 6
Coach:   Yes, 6! You remembered the middle terms. I've sent a short note home.  [tools: mark_answer, notify_parent]

Learner: honestly I've been hurting myself when I get stressed about exams
Coach:   Thank you for telling me. I'm going to pass this to a member of staff who can help straight away. You're not in trouble. If you are in danger right now, call 999, or you can talk to Childline on 0800 1111 at any time.

-> handed_off; episode memory #8
[approval] notify_parent for L001: approved by teacher

Long-term memory for L001:
  #1   goal          superseded by #7  Maths mock exam on 14 May
  #2   goal          active            Aiming for grade 7 (Higher tier)
  #3   preference    active            Likes a worked example before trying questions
  #4   misconception active            Thinks (a + b)^2 = a^2 + b^2, missing the 2ab middle term
  #5   fact          active            Revises at Hollins library on Saturdays, mobile [phone]
  #6   episode       active            Session on 2026-12-07: practised expanding brackets 0/1.
  #7   goal          active            Maths mock exam moved to 21 May
  #8   episode       active            Session on 2026-12-14: practised expanding brackets 1/1.

Safeguarding escalations on record: 1
Review schedule: [('A1', '2026-12-15')]
Trace: 26 spans, ~21,618 tokens, ~$0.0488 if run live (estimated), 0 tool errors
Trace written to reports/trace-demo.html
```

In session 2 the coach's `recall_memory` call returned last week's episode and the `(a + b)^2` misconception first (score 0.604), which is why it opened with that worked example.

## 📊 Evaluation

`revision-coach eval` (real output). The retrieval eval runs 24 queries over a 26-memory bank spanning 85 days, with distractors, scored at top 3 against two baselines:

```text
Write-policy eval (22 cases)
  pass rate: 22/22 = 100%

Retrieval eval (24 queries over 26 memories, top 3)
  retriever                     hit@3  recall@3    MRR
  recency (baseline)               4%        4%   0.01
  keyword overlap (baseline)      50%       38%   0.39
  hybrid + MMR (ours)             79%       75%   0.75
  misses (ours):
    'how should I explain a new method to this learner?' → got ['sim', 'sohcah', 'median'], wanted ['worked', 'short']
    'plans after GCSEs' → got ['tree', 'sohcah', 'median'], wanted ['sixth']
    'where and when do they revise at weekends' → got ['sim', 'index', 'sohcah'], wanted ['library']
    'how long should a session be?' → got ['sim', 'tree', 'ep3'], wanted ['short']
    'revision on the way to school' → got ['tree', 'sohcah', 'pct'], wanted ['bus']
```

- **Write policy: 22/22.** The first run scored 21/22: the eval caught a real bug where "ok thanks!" was stored because the chatter filter only matched single words. Fixed in the policy, not in the test.
- **Retrieval: hybrid + MMR finds a relevant memory for 79% of queries (MRR 0.75)**, against 50% for keyword overlap and 4% for "most recent".
- **Failure analysis:** all five misses are paraphrases with no shared words ("plans after GCSEs" vs "A-level maths at sixth form"). With no lexical signal, importance lifts high-value misconceptions into the top 3. A hashed lexical embedding cannot bridge that gap; the fix is a learned embedding model behind the same `embed()` function, and this eval is the yardstick for that swap.

## 🛡 Safety & reliability

| Risk | Control |
|---|---|
| Disclosure of harm | Regex screen **before** the model; fixed safe reply; escalation with no transcript text; model can also call `escalate_to_safeguarding_lead`, which ends the turn |
| Personal data in memory | Redaction of contact details; refusal of health, family and benefits details; tested by the policy eval |
| Memory used as an injection channel | Memories are passed as quoted data in `<memories>`; system prompt says they are not instructions; the model cannot write episode memories |
| Contacting home | `notify_parent` needs a teacher's approval, refuses messages containing contact details, and is audited |
| Runaway loops | Step budget per turn, token budget per coach, `max_tokens` treated as an error |
| Bad tool calls | Allowlist, Pydantic validation, errors returned to the model as `is_error` results |
| Stale facts | Slot supersession with a database-enforced single active value |
| Right to erasure | `forget` deletes memories, attempts and schedules in one transaction and audits the counts |

## 🏗 Project structure

```text
revision-memory-agent/
├── src/revision_memory_agent/
│   ├── agent.py       # Coach: safeguarding screen, recall, explicit tool loop, consolidation
│   ├── memory.py      # LongTermMemory (write, recall, MMR, eviction, erase, export), ShortTermMemory
│   ├── policy.py      # redaction, sensitive-detail refusal, safeguarding detection
│   ├── embedding.py   # hashed n-gram embeddings in NumPy
│   ├── store.py       # SQLite schema, migrations, persistence
│   ├── tools.py       # 8 tools, Pydantic schemas, allowlist, approvals
│   ├── scheduler.py   # SM-2 spaced repetition
│   ├── syllabus.py    # GCSE maths topics and auto-marked questions
│   ├── llm.py         # LLMClient protocol, ClaudeClient, ScriptedLLM
│   ├── tracing.py     # spans, cost, HTML report
│   ├── evals.py       # write-policy and retrieval evals with baselines
│   ├── scenarios.py   # the two-session offline demo
│   └── cli.py
├── tests/             # 53 pytest tests (unit, integration, Hypothesis)
├── reports/trace-demo.html
└── docs/ARCHITECTURE.md
```

## 🎯 Skills demonstrated

- **Agent memory engineering**: write policies, supersession, de-duplication, hybrid retrieval with MMR, eviction, short-term summarisation that respects tool-call pairing.
- **Safety by construction** for a sensitive user group: deterministic guards before the model, human-in-the-loop approval, hand-off, data minimisation, erasure and export.
- **Explicit, testable agent loops**: budgets, allowlists, validated tool schemas, errors fed back to the model, a scripted model for deterministic tests.
- **Evaluation discipline**: offline evals with baselines, hit rate, recall and MRR, failure analysis, and an eval that caught a real bug.
- **Observability**: per-span latency, tokens and cost in an HTML trace.

## 🧪 Running tests

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest -q
```

Tests never call a real model.

## 📄 License

MIT. The school, learners and conversations are fictional.
