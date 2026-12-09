# Architecture

```mermaid
flowchart TB
    subgraph Inputs
        P[prompts/*.md] --> L[load_prompt<br/>hash + contract-field check]
        D[dataset.build_cases<br/>seed 7, 72 cases]
        T[gate.toml]
    end
    L --> RS[run_suite<br/>case x sample jobs on a thread pool]
    D --> RS
    RS --> RO[run_one]
    RO --> CA{cassette hit?}
    CA -- yes --> PA
    CA -- no --> RT[call_with_retry] --> CL[LLMClient<br/>ClaudeClient / SimulatedAssistant / ScriptedLLM]
    CL --> PA[parse_output<br/>Pydantic contract]
    PA --> CK[run_checks<br/>12 checks, severities]
    CK --> RR[(RunResult JSON)]
    RR --> G[compare: 5 rules]
    T --> G
    G --> REP[gate_markdown + exit code]
    subgraph Studies
        BM[run_benchmark<br/>40 benign + 40 planted] --> G
        AG[judge_agreement<br/>rouge, checks, Claude rubric]
    end
```

## Key decisions

**Repeated samples, and the case as the unit of analysis.** A model gives different answers each time, so one answer per case cannot tell a prompt change from luck. The benchmark puts a number on this: with one sample per case, 38 of 40 harmless changes were flagged. Every statistic resamples or pairs by *case*, so three answers to the same message are never treated as three independent data points.

**Severity, not one blended score.** A mean score hides the thing that matters most: one invented refund in 216 answers barely moves the mean. Critical checks get their own rules (`critical_cases`, `check_rates`) with no tolerance for a consistent new failure. Minor style checks only lower the score.

**Exact tests and Holm correction.** Failing-sample counts are small, so the gate uses exact binomial and McNemar tests instead of normal approximations. Testing about 12 groups and 9 checks at α = 0.05 each would flag something by chance on most runs. Holm keeps the chance of any false flag across a family of tests at α. An early version without it failed the harmless `v3` rewording on a 7-case group.

**Non-inferiority, not "no drop".** The overall rule asks whether the candidate could be more than 0.04 worse (the lower bound of a 95% paired bootstrap interval), not whether the mean went down. 0.04 was chosen from what the same prompt shows when it is run twice. The tolerance is in `gate.toml`, so the team that owns the assistant sets it.

**A simulator for the offline demo and the benchmark.** Without an API key, the harness still needs answers with realistic, *known* mistakes. That known ground truth is what makes a catch rate and a false-alarm rate measurable at all. The simulator is clearly separated (`simulator.py`) and labelled in every report as demo mode. It is a test fixture, not a claim about Claude.

**Cassettes keyed by prompt hash.** Live runs cost money and are not repeatable. Recording every answer means a gate decision can be re-run and audited later, and keying on the prompt's hash means an edited prompt can never silently reuse old answers.

**LLM judge as an addition, not the gate.** The gate decides on deterministic checks, which are cheap, exact and explainable in a pull request. The LLM judge is for qualities that checks cannot see (tone, whether the reply actually helps), and it has to earn trust through the agreement study first. It enforces its own safety cap in code, repairs invalid JSON once, and in pairwise mode only trusts verdicts that survive swapping A and B.

## Alternatives considered

| Option | Why not (here) |
|---|---|
| Gate on mean score only | 20-78% false alarms on harmless changes in the benchmark; misses rare critical failures. |
| ROUGE/BLEU against reference replies | Kappa 0.29 with ratings; adding one dangerous sentence barely changes the overlap. |
| LLM judge as the only grader | Costly per run, non-deterministic, has known position and verbosity biases, and needs its own validation. Used as an addition instead. |
| t-tests on per-sample scores | Samples of one case are not independent, and scores are bounded and lumpy. A paired bootstrap over cases is safer. |
| Bonferroni | Holm gives the same family-wise guarantee with more power. |

## Limitations and next steps

- The benchmark's regressions are planted in a simulator. Real prompt regressions can be subtler (a change in tone, one fact phrased misleadingly) and need the LLM judge or human review. Next: record a live baseline with `--cassette`, plant regressions by editing real prompts, and re-measure.
- Reference ratings in the agreement study come from a rubric over the simulator's known mistakes, so the checks judge has an advantage. Next: collect around 150 human ratings and load them in place of the simulated raters.
- Regressions that affect only a few percent of answers (invented amounts at 8%) sit near the noise floor with 72 cases × 3 samples. Adding cases or samples raises power at a known cost. A power calculation per check would make that trade-off explicit.
- Checks look for phrasings, so a reply that states a fact in an unexpected way fails `required_facts`. The judge or an NLI-style entailment check would be more forgiving.
- Only one model is gated at a time. Comparing models (or a router) would reuse the same rules with the model as the thing that changes.
