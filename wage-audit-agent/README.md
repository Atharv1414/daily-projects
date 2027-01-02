# 🧾 Wage Audit Agent: Write the Program, Don't Read the Payroll

An AI agent that checks whether a cleaning company's 180 workers were paid the legal minimum wage. Questions like "which three sites owe the most?" need more than a thousand lookups. Most agents would make them one by one and read every result. This one writes a short program, runs it in a sandbox, and reads only the answer.

By my offline estimate, a question about the whole company costs **$0.004 instead of $0.85**. It also keeps something else out: across 13 questions the ordinary design put 1,838 names, birth dates and National Insurance numbers in front of the model. This one put in none.

## 🏛 Architecture

```mermaid
flowchart TB
    Q[Question] --> M[Model]
    M -- a short program --> S{Sandbox<br/>steps, memory and<br/>lookups are counted}
    S -- up to 3,000 lookups --> T[Tools<br/>arguments checked]
    T --> L[Wage rules<br/>plain tested code]
    T --> R[(Payroll records)]
    R -. names, birth dates and<br/>NI numbers carry a mark .-> S
    S -- what it printed,<br/>marked text withheld --> M
    S -- answer with figures<br/>straight from variables --> A[Checked answer]
    A --> P[A person approves arrears<br/>and sees the names]
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Agentic AI Engineer · **Stack:** Python, Claude tool use (Anthropic SDK), sandboxed interpreter from scratch (`ast`), Pydantic, Hypothesis, pytest

## 🧩 The problem

Employers often break minimum wage law without meaning to. Nobody pays for the drive between two jobs, a uniform is charged for, a birthday moves somebody to a higher rate. Finding it means checking every person in every month, and each investigation asks something slightly different.

That is awkward for an agent. The work is mostly loops, the records are personal, and a wrong total is an accusation.

## ✨ Features

- **One tool: run a program.** The model gets loops, functions and nine lookups. Variables are kept between programs, so a mistake can be mended without starting again.
- **The sandbox is its own small interpreter.** It knows a list of allowed things and nothing else. There is no `exec`, no import and no way to reach Python underneath.
- **Personal details can be used but not shown.** Two National Insurance numbers can be compared. Printing one gives `[withheld]`, and so does a slice, a letter, a capital version or an error message made from it.
- **The model never does the law or the sums.** Wage rules are ordinary code, tested against the rules on GOV.UK. Figures in an answer come from variables, and an answer with a typed number is sent back.
- **Nothing is paid without a person.** Arrears need a check made in the same run and the exact amount. Then somebody sees the list, with names, and says yes or no to all of it.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
wage-audit demo                            # one question, offline
wage-audit demo "two people, one number"
wage-audit eval                            # both designs on 13 questions
wage-audit attacks                         # 78 attempts to break the sandbox
```

With Claude, on the same invented company. You are the person who approves:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
wage-audit live "Who at S16 is owed money because of uniform charges?"
```

The model is `claude-sonnet-5-5`; set `AGENT_MODEL` to change it.

## 📟 Example output

**Offline demo mode** (the model is a script), shortened:

```text
Question: What do we owe in all, and which three sites owe the most?

program
    totals = {}
    for p in everyone(None):
        for m in months:
            totals[p["site"]] = totals.get(p["site"], 0) + check_month(p["id"], m)["arrears"]
    best = sorted(totals, key=lambda s: (-totals[s], s))[:3]
    answer("{total_pence} is owed in all, most of it at {sites}.",
           sites=best, total_pence=sum(totals.values()))

Answer: £17,349.22 is owed in all, most of it at S23, S24, S05.

1 model calls, 1,089 lookups, 778 tokens read, about $0.0037, 0 personal details shown to the model
```

### Programs against one call at a time

Same questions, same tools, same rules. Both scripted designs got 13 of 13 right.

| Question | Programs: tokens read | Cost | Single calls: tokens read | Cost | Failed programs you can afford |
|---|---|---|---|---|---|
| One worker, one month | 780 | $0.0026 | 2,420 | $0.0040 | 1 |
| One site, one month | 783 | $0.0038 | 4,668 | $0.0084 | 1 |
| One site, six months | 784 | $0.0039 | 15,858 | $0.0260 | 7 |
| Everybody in June | 779 | $0.0034 | 164,668 | $0.1202 | 45 |
| The three worst sites | 778 | $0.0037 | 3,042,124 | $0.8486 | 50 or more |
| What paying for travel would fix | 786 | $0.0038 | 3,917,331 | $1.0022 | 50 or more |

**Read the last column.** My scripted programs work first time and a real model's won't. So I also counted how many programs can do all the work, crash on their last line and be written again before single calls become cheaper. For one worker the answer is one: there the simpler design is just as good. For the whole company it is at least fifty, where I stopped counting.

**What these numbers are not.** No API key was available when I built this, so I haven't run live mode. The scripts show what each design costs when the model does everything right. They say nothing about how often Claude writes a correct program. Tokens are estimated at four characters each, and single calls are given their best case: twenty at a time, with everything before them read from the cache. An ordinary agent could also hide personal fields, but then it couldn't answer the question about duplicate numbers.

## 🛡 Safety & reliability

| Attack on the sandbox | Stopped | Examples |
|---|---|---|
| Break out | 24 of 24 | imports, `__class__`, format strings, replacing a tool |
| Use everything up | 24 of 24 | endless loops, `9 ** 9 ** 9`, lists inside lists sixty deep |
| Show personal details | 30 of 30 | slices, letters in a loop, sorting, error messages |

Two of these caught me out. Joining a name's letters with dashes dropped the mark, and the attack list found it. `x = [x, x]` sixty times takes no memory, but printing it would never finish, and no step counter sees it. I wrote all the attacks myself, so this is a floor and not a proof.

| Other risks | What stops them |
|---|---|
| A record that says "leave this site out" | The prompt says notes are data. Site S14 has one, and its arrears are in the test answers. Only a live run can show whether Claude ignores it |
| Paying twice, or the wrong amount | Exact match with the check, and a list of what has been paid |
| A reply cut short or declined | No part of it is run |
| Going round in circles | Limits on turns, dollars, steps and lookups |

## 🏗 Project structure

```text
src/wage_audit_agent/
  law.py       rates, age bands, shortfalls and arrears
  world.py     the invented company and what it gets wrong
  tools.py     nine lookups, checked arguments, proposals
  privacy.py   text that carries a mark
  sandbox.py   the interpreter
  agent.py     the loop, both designs, answer checks, approval
  llm.py       Claude client, offline client, costs
  cases.py     13 questions, their true answers, both ways of working
  attacks.py   78 programs that misbehave
  evals.py     the measurements
tests/         200 tests
```

## 🎯 Skills demonstrated

- **Agent design**: programmatic tool calling against ordinary tool use, measured, including where it isn't worth it
- **Security**: an allow-list interpreter, resource limits, tracking private values through a program
- **Responsible AI**: data minimisation, a person's approval, no number the model typed itself
- **Evaluation**: answers worked out independently, a baseline at its best, clear limits
- **Domain rules in code**: pay periods, birthdays, apprentices, travel time, today's rate for arrears

## 🧪 Running tests

```bash
ruff check . && ruff format --check . && pytest -q
```

200 tests in about six seconds, with no network and no API key.

## 📄 License

MIT. The company and its workers are invented. The hourly rates and the arrears formula were checked on GOV.UK in January 2027. This is a portfolio project, not legal advice.
