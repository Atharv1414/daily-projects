# Architecture

```mermaid
sequenceDiagram
    participant P as Learner
    participant C as Coach (agent.py)
    participant S as Safeguarding screen
    participant LTM as LongTermMemory
    participant M as Claude (LLMClient)
    participant T as Tools
    participant DB as SQLite
    P->>C: message
    C->>S: is_safeguarding(text)?
    alt risk
        S-->>C: match
        C->>DB: escalation (no text)
        C-->>P: fixed safe reply, session ends
    else ok
        C->>LTM: recall(text, k=4)
        LTM->>DB: active memories + embeddings
        C->>M: system + <memories> + short-term history + tools
        loop until final answer or budget
            M-->>C: tool_use blocks
            C->>T: allowlist → validate → approval → run
            T->>DB: attempts, reviews, memories, audit
            C->>M: all tool_results in one message
        end
        M-->>C: final text
        C-->>P: reply
    end
    C->>LTM: episode summary from attempts (end of session)
```

## Layers

| Layer | Module | Responsibility |
|---|---|---|
| Domain | `domain.py`, `syllabus.py` | Pydantic models, memory kinds and decisions, topics and questions |
| Policy | `policy.py` | Redaction, sensitive-detail refusal, safeguarding detection |
| Memory | `memory.py`, `embedding.py` | Write path, retrieval, eviction, erasure/export, short-term folding |
| Persistence | `store.py` | Versioned SQLite schema (`PRAGMA user_version`), partial unique index for slots |
| Tools | `tools.py` | Schemas, allowlist, approval gate, execution |
| Agent | `agent.py`, `llm.py`, `tracing.py` | Loop, budgets, model clients, spans |
| Interfaces | `cli.py`, `scenarios.py`, `evals.py` | Demo, live mode, evals, memory inspection |

## Key decisions and trade-offs

| Decision | Chosen | Rejected | Why |
|---|---|---|---|
| Who decides what is remembered | Model proposes via `save_memory`; code decides | Model writes freely; or code extracts everything | The model is good at spotting what matters; code is reliable at refusing what must never be stored. Combining them gives both. |
| Safeguarding | Regex screen before the model, plus a model tool | Rely on the model | A disclosure must be handled the same way every time, even if the model is down or refuses. False positives cost a teacher a look; false negatives are unacceptable. |
| Escalation record | Category and time only | Store the message | The safeguarding lead reads the conversation in the school's own system; copying it into the agent's memory spreads sensitive data. |
| Contradicting facts | Slots with supersession and history | Keep everything and let retrieval sort it out | "Exam on 14 May" and "exam on 21 May" retrieved together confuse the model; history is still kept for audit. |
| Embeddings | Hashed n-grams in NumPy | A hosted or local embedding model | No download, no key, deterministic in CI, microseconds per call. The eval shows the cost: paraphrases without shared words are missed. The `embed()` seam allows a swap. |
| Ranking | Similarity + importance + recency + topic boost, then MMR | Pure cosine | Pure similarity returns three versions of the same mistake; importance and recency reflect how a tutor actually prioritises. |
| Episode summaries | Written by code from attempts | Ask the model to summarise | A model summary can be flattering or wrong; attempts are facts. |
| Short-term memory | Extractive fold at user-message boundaries | Ask the model to summarise; or truncate | Truncation breaks `tool_use`/`tool_result` pairs (the API rejects that); a model summary costs a call and can drift. |
| Storage | SQLite with embeddings as BLOBs | A vector database | A recall over the demo learner takes about 0.1 ms (from the trace); a few hundred memories per learner do not need an index, and one file keeps erasure atomic. |

## Evaluation

- **Write policy** (22 cases, run in order so duplicates and supersession are exercised): store, redact, refuse sensitive, refuse low value, duplicate, supersede, escalate.
- **Retrieval** (24 queries, 26 memories over 85 days): hit@3, recall@3 and MRR for recency, keyword-overlap and hybrid + MMR. Misses are printed for failure analysis.
- **Agent behaviour** is covered by tests with `ScriptedLLM`: cross-session recall, screen-before-model, model escalation, step budget, invalid and unknown tools, approval denial, memories injected as data, consolidation.

## Known limitations and next steps

- Lexical embeddings miss pure paraphrases (5 of 24 eval queries). Next: a learned embedding model, keeping the eval as the gate.
- The safeguarding screen is a keyword list: it will miss indirect disclosures and flag some false positives. A real deployment would add a classifier and, above all, the school's own safeguarding process.
- Importance is chosen by the model; a calibration study against teacher judgements would make it meaningful.
- Single-process SQLite. A multi-school deployment needs per-tenant isolation and encryption at rest.
- The demo's model turns are scripted. Live mode works with `ANTHROPIC_API_KEY`, but no live transcript is included here because no key was available at build time.
