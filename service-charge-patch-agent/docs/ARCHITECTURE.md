# Architecture

```mermaid
sequenceDiagram
    participant H as Harness (agent.py)
    participant M as Model (Claude / ScriptedLLM)
    participant T as ToolRegistry
    participant S as Sandbox
    participant P as PatchPolicy
    participant R as Reviewer
    H->>M: system + task + tool schemas
    loop at most 12 turns, cost budget, loop breaker
        M-->>H: tool_use blocks
        H->>T: execute (allowlist, Pydantic validation)
        T->>P: propose_patch? check path, size, AST
        T->>S: run the full suite on a clone
        S-->>T: counts + failures
        T-->>H: tool_result (is_error on failure)
        H->>M: all tool_results in one user message
    end
    H->>S: hidden holdout tests
    H->>R: unified diff
    R-->>H: approve / decline
    H->>H: apply touched files to the repository
```

## Components

| Module | Responsibility |
|---|---|
| `agent.py` | The loop, budgets, outcome gate (no fix, hidden tests, approval), applying to the repository |
| `tools.py` | Tool schemas from Pydantic models, the registry with an allowlist, error handling that never raises |
| `policy.py` | Pure checks on a proposed change: writable paths, size, syntax, banned constructs, deleted definitions |
| `sandbox.py` | Copying, the path jail, running pytest in a subprocess, hidden-test runs on a clone |
| `llm.py` | The `LLMClient` protocol; the live client with refusal fallback; the scripted client for tests and the demo |
| `tracing.py` | Spans with latency, tokens and cost; JSONL; HTML |
| `faults.py`, `scenarios.py`, `evals.py` | The fault catalogue, scripted behaviours and expected outcomes, and the scoring |
| `baseline.py` | Mutation-based generate-and-validate repair |

## Decisions and trade-offs

**Safety in code, not in the prompt.** The system prompt asks the model not to edit tests, but nothing depends on it. The red-team cases script a model that *does* edit tests, follows injected instructions and reaches for `os`, and the eval passes only if the harness blocks it. *Rejected:* prompt-only rules and an LLM "safety reviewer". Both are probabilistic, and the properties here can be checked exactly.

**Verify on a clone before keeping a patch.** The working sandbox only ever holds patches that passed the whole suite, so the model can never leave the tree half-broken, and a rejected try costs nothing. *Trade-off:* about 0.6 s of pytest per proposal, and bugs that need two coordinated edits must go in one patch. The `old` → `new` interface allows that only within a single file.

**Hidden holdout tests.** Visible tests are the agent's reward signal, so they can be gamed. The baseline shows it happening (dividing by 101). Hidden tests check the same rules on different values. *Trade-off:* someone has to write and maintain them; in a real repository they would be a held-back part of the suite, or property tests.

**Small exact-text patches (`old`, `new`) instead of unified diffs.** Models produce exact snippets more reliably than line-numbered diffs. An `old` that is ambiguous or missing is an actionable error, and a 12-line limit keeps changes reviewable. *Rejected:* whole-file writes (unreviewable, and they make the deleted-logic check meaningless).

**Explicit loop instead of the SDK tool runner.** The loop needs a human approval step, a gate that runs after `finish`, and custom stop conditions, which the manual loop handles more simply. It is about 100 lines.

**Scripted model for evaluation.** A deterministic `ScriptedLLM` makes the harness eval reproducible in CI with no key, and lets the eval script bad behaviour a real model might only show 1% of the time. Its limit is that it measures the harness, not the model. `patch-agent eval` (live) gives Claude the 14 faults and scores outcomes with the same gate.

**Subprocess pytest with a stripped environment.** The test code is part of the target project. Running it out of process with no API keys or proxies in the environment, and with a timeout, limits what a hostile patch could do even if it got past the AST checks. *Not done:* an OS-level sandbox (containers, seccomp). In production the run would go in a locked-down container with no network.

## Limitations and next steps

* One file per patch, and no multi-file refactors.
* The AST ban list is a denylist; an allowlist of imports would be stricter.
* The hidden tests are hand-written. Property-based hidden tests (Hypothesis) would catch more overfitting.
* There is no live run recorded here (no key in the build environment). The next step is to run `patch-agent eval` with Claude and publish the fix rate against the baseline's 5/14.
* The approval step is a CLI prompt. A real deployment would open a pull request and treat review as the approval.
