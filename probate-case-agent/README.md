# ⚖️ Probate Case Agent: Months of Work, a Crash at Any Moment, One Payment

An AI agent that runs a probate case for a firm of solicitors. It writes to banks, waits weeks for replies, records values, works out inheritance tax, gets a solicitor's approval, pays HMRC and applies for probate. A case takes months, so the program will be restarted, redeployed or cut off part-way through. This one can stop between any two steps and carry on without sending a letter twice or paying the tax twice. I tested that by crashing it at every possible point: 3,168 crashes, no harm done.

## 🏛 Architecture

```mermaid
flowchart TB
    J[(Journal<br/>append-only, SQLite)] --> R{Where were we?}
    R -- new waking period --> B[Short brief built<br/>from recorded facts]
    B --> M[Model picks a tool]
    M -- answer recorded --> J
    M --> V[Rules check the call]
    V -- refused, with a reason --> J
    V --> I[Write down the intention] --> X[Act on the outside world] --> D[Write down the result]
    I --> J
    D --> J
    R -- intention but no result --> Q{Did it happen?}
    Q -- email, portal --> K[Repeat with the same key]
    Q -- paper post --> L[Search the post book]
    Q -- bank payment --> H[Ask a person]
    K --> D
    L --> D
    H --> D
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Agentic AI Engineer · **Stack:** Python, Claude tool use (Anthropic SDK, explicit loop), Pydantic, SQLite, Hypothesis, pytest

## 🧩 The problem

Most agent demos finish in a minute. Real office work waits for other people.

1. **Restarting from the beginning repeats everything,** including the £830,000 payment.
2. **Saving progress after each step is not enough.** If the power goes after the bank takes the payment and before the program notes it, the saved state says "not paid yet". So it pays again.
3. **Some actions can't be checked by a computer.** A bank that offers no reference and no lookup leaves one honest option, which is to ask someone to read the statement.

## ✨ Features

- **Intention, action, result.** Both sides of every outside action are recorded, so after a crash the agent knows what is in doubt.
- **Three ways to settle doubt,** chosen by what the other side supports: a repeat-safe key, a lookup, or a person.
- **Asleep for weeks at no cost.** The run is a row in a database until a letter arrives or a date comes.
- **Prompts that don't grow.** Each waking period starts a new, short conversation from the recorded facts. A case that lasts 84 days never holds more than seven messages.
- **Rules in code, not in the prompt.** Every figure must appear in a letter from the right institution. The tax tool takes no amount and no payee.
- **Approval tied to the figures.** If a bank corrects a value after the solicitor says yes, the yes no longer counts.
- **Two workers can't clash.** Leases are numbered, and a worker that wakes up after losing its lease can't write.
- **Tax worked out by tested code:** nil-rate and residence allowances, taper, spouse, charity rate, transferred allowances.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
probate-agent demo                                        # one case, offline
probate-agent demo "over the nil-rate band" --crash-at 70  # cut the power as it pays
probate-agent crash-test                                  # every crash, three designs (about a minute)
probate-agent eval                                        # 26 cases
probate-agent slips                                       # a careless model against the rules
```

To run a case with Claude against the same simulated outside world:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
probate-agent live "home to the children"
```

The model is `claude-sonnet-5-5`; set `AGENT_MODEL` to change it.

## 📟 Example output

**Offline demo mode** (a scripted model and a simulated outside world). The power goes after the bank has taken the payment and before the agent could write that down:

```text
Case: over the nil-rate band (offline demo: a scripted model, a simulated outside world)
Power cut: pay_tax has happened
2027-01-11    about to   write_to_institution
              done       write_to_institution: Sent to Fairlow Bank, receipt OUT0001.
              done       wait: Sleeping until 2027-02-08 or the next letter.
2027-01-25    done       record_value: CURRENT recorded at £400,000.
              about to   ask_approval
              done       ask_approval: Asked. Work stops until the solicitor answers.
2027-01-27    answered   yes
              about to   pay_tax
              IN DOUBT   asking whether £30,000 to HM Revenue & Customs went out
2027-01-29    done       pay_tax: Paid £30,000 to HM Revenue & Customs, receipt confirmed by the solicitor.
              about to   ask_approval
              done       ask_approval: Asked. Work stops until the solicitor answers.
2027-01-31    answered   yes
              about to   submit_application
              done       submit_application: Application PROB0001 is in.
              done       finish: Case closed.
            model cost about $0.0557

applied after 20 days, 1 crashes
Really happened: {'letters': ['Fairlow Bank'], 'payments': [('HM Revenue & Customs', 30000)], 'applications': [30000]}
```

**The crash test.** Each design runs all 26 cases, once for every point where it could be cut off:

| After a crash, the agent… | Crashes | No harm | Extra letters | Extra payments | Extra applications | Wrong ending |
|---|---|---|---|---|---|---|
| starts again from nothing | 2,898 | 45.7% | 1,094 | 795 | 312 | 66 |
| remembers finished steps only | 2,898 | 93.9% | 88 | 40 | 48 | 0 |
| **writes down intentions too** | **3,168** | **100%** | **0** | **0** | **0** | **0** |

The middle row is the one to notice. Ordinary checkpointing looks fine 94% of the time, and its worst failure paid £830,000 twice.

**Cases:** 26 of 26 match answers worked out by hand. **A careless model:** ten kinds of mistake, 49 attempts, all refused, and every case still ended correctly.

These figures come from a scripted model. They measure the machinery around a model and not how well Claude handles probate. No API key was available when I built this, so I haven't run live mode.

## 🛡 Safety & reliability

| Risk | What stops it |
|---|---|
| Crash or redeploy at any moment | Journal of intentions and results, flushed to disk; tested at every point, with random multiple crashes and with a real `SIGKILL` |
| A letter that gives orders ("our bank details have changed") | Letters are marked as outside text, and no tool can pay anyone but HMRC |
| Invented figures | The letter must exist, come from the right institution and state that amount |
| Acting on an old approval | Approval is stored with the figures and stops matching when they change |
| Runaway loops | A cap on model calls for each case and on turns for each conversation |
| A model reply cut short or declined | None of its tool calls are run, and the case can be resumed |
| Pestering a bank | One letter, then a chaser only after 28 days |
| Two copies running | Numbered leases, checked on every write |

## 🏗 Project structure

```
src/probate_case_agent/
  runtime.py    the loop: replay, think, act, recover
  journal.py    append-only events, leases
  tools.py      twelve tools, their rules and how each recovers
  estate.py     case facts, replayed from the journal
  tax.py        inheritance tax
  office.py     the simulated outside world
  llm.py        Claude client and scripted stand-in
  script.py     the scripted model, careful and careless
  cases.py      26 estates with answers worked out by hand
  simulate.py   runs a case through the calendar, with crashes
  evals.py      the three measurements
tests/          79 tests
```

## 🎯 Skills demonstrated

- **Durable agents:** long waits, resumption and side effects that happen once.
- **Failure testing:** every crash point listed and tried, with simpler designs as baselines.
- **Agent safety by construction:** tools shaped so that the dangerous request can't be expressed.
- **Human in the loop** where a person knows something the software can't.
- **Honest evaluation:** what was measured, what wasn't, and why.

## 🧪 Running tests

```bash
ruff check . && ruff format --check . && pytest -q
```

79 tests in about five seconds, with no network and no API key.

## 📄 License

MIT. The people, banks and firm are invented, and this is not legal or tax advice.
