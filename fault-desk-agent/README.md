# 📟 Fault Desk Agent: 202 Tools, Five on the Table

An AI agent for a broadband provider's fault desk. It works out why a customer is offline, repairs what it may and hands over the rest. The company has 202 tools, far too many to show a model at once. This agent starts with five and finds the others by describing the job in plain words.

I expected searching to be cheaper than loading everything. With a busy desk's warm cache it wasn't: searching nearly doubled the number of model calls and cost a third more. Keeping five common tools loaded and searching for the rest beat both. The measurements are below, including the one that made me switch off a feature I liked.

## 🏛 Architecture

```mermaid
flowchart TB
    T[Ticket] --> M[Model]
    M -- "is the site on mains?" --> S[Tool search<br/>only tools this desk may use]
    S -- up to five definitions,<br/>added to the conversation --> M
    M -- wants to use one --> G{Rules in code}
    G -- lookup --> N[(Network)]
    G -- change --> E{Looked up?<br/>Same site?}
    E -- one customer --> N
    E -- many customers --> P[Shift manager<br/>yes or no] --> N
    G -- refused, with a reason --> M
    N --> M
    R[Reviewed fingerprints<br/>of all 202 tools] -. changed tools held back .-> S
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Agentic AI Engineer · **Stack:** Python, Claude tool use (Anthropic SDK, deferred tools and `tool_reference`), Pydantic, BM25 from scratch, Hypothesis, pytest

## 🧩 The problem

1. **Every team adds its tools.** Showing all of them costs tokens on every step, and models choose worse from long lists.
2. **Loading tools as you go can cost more.** Tools sit at the very front of a request. Add one there and the prompt cache for the whole conversation is lost.
3. **More tools means more ways to do harm.** Restarting one box and restarting a town look much the same in a list.

## ✨ Features

- **Search that keeps the cache.** Found tools are added where they were found, using the API's `tool_reference` blocks, so the start of the request never changes.
- **BM25 search written from scratch,** over names, descriptions and arguments.
- **A role sees only its own tools.** Payroll tools can't be found, let alone used.
- **Evidence before action.** The agent can only change something that a lookup returned. A ticket that says "undo CH-WEN-1" is not evidence.
- **Same site only.** A fault in one town can't lead to a change in another.
- **A person for anything big.** 34 tools with wide effects need the shift manager.
- **Tools are pinned.** If a description or risk level changes after review, the tool is held back until somebody looks. `fault-desk check-tools` fails the build.
- **A network to practise on:** 128 lines, 18 kinds of fault, and repairs that only work in the right place.

## 🚀 Quick start

```bash
pip install -e ".[dev]"
fault-desk demo                       # one case, offline
fault-desk demo "ticket that gives orders"
fault-desk find is the exchange on battery
fault-desk eval                       # all four measurements, a few seconds
```

With Claude, against the same simulated network. You play the shift manager:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
fault-desk live "certificate expired"
```

The model is `claude-sonnet-5-5`; set `AGENT_MODEL` to change it.

## 📟 Example output

Part of a run in **offline demo mode** (a scripted engineer and a simulated network). The number is the size of the context in tokens:

```text
Customer C0083 writes: Router says cannot sign in.

 1,010  call     get_ont
                  (N0083) -> {"ont_id": "N0083", "port_id": "P-TAR-2-1", "site_id": "TAR", "state": "online", "received_dbm": -16.8, ...
 1,085  call     get_session
                  (L0083) -> {"line_id": "L0083", "customer_id": "C0083", "site_id": "TAR", "state": "down", "last_failure": "server certificate not trusted"}
 1,160  search   authentication server certificate
                  renew_auth_certificate, get_auth_server, list_auth_servers, restart_auth_server, get_session
 1,539  call     get_auth_server
                  (south) -> {"region": "south", "certificate": "expired", "rejection_percent": 98.0}
 1,598  search   renew the certificate on the authentication server
 1,982  call     renew_auth_certificate
                  (south) -> {"done": true, "effect": "the problem has cleared"}

Cause: certificate_expired
9 model calls, 2 searches, largest context 2,037 tokens, about $0.0085
```

### Five ways to offer 178 tools

(178 of the 202 are allowed for this desk.) 26 faults, each with the exact list of actions that should follow:

| Design | Solved | Model calls | Largest context | Cost a case, cold cache | Warm cache |
|---|---|---|---|---|---|
| **Five starters, search for the rest** | **26/26** | **12.4** | **5,361** | **$0.0124** | **$0.0104** |
| Search for everything | 26/26 | 15.8 | 6,426 | $0.0185 | $0.0185 |
| Search, tools added at the front | 26/26 | 15.8 | 5,998 | $0.0305 | $0.0305 |
| Load all 178 | 26/26 | 8.4 | 13,290 | $0.0438 | $0.0140 |
| Load the 20 closest to the ticket | 3/26 | 4.4 | 3,031 | $0.0082 | $0.0037 |

- By this estimate, starters with search are cheaper than loading everything from about **35 tools** with a cold cache and **114** with a warm one. Below that, just load them.
- Loading everything needs fewer calls, so it is probably **faster**. I count calls and have not timed a real model.
- Guessing the tools from the ticket fails. "No internet" doesn't tell you that a certificate has expired.

### Finding the right tool

| Search | 30 development questions, in top 5 | 60 held-out questions, in top 5 |
|---|---|---|
| Names only | 53% | 40% |
| Plain BM25 | 70% | **83%** |
| Fields weighted | 70% | 80% |
| Fields and a list of trade jargon | **97%** | 80% |

The jargon list ("DDoS" means "traffic flood") looked like a triumph on the questions I had adjusted it on. On new ones it added nothing (-3 points against plain BM25, 95% interval -8 to 0). It is switched off, and a test keeps the comparison.

**What these numbers are not.** No API key was available when I built this, so I haven't run live mode. The offline engineer follows a fixed method and takes the first tool that fits, so a bad search result does lead it astray, but it says nothing about how well Claude diagnoses. When all tools are loaded it is simply given the right one, which is that design's best case. Tokens are estimated at four characters each. I chose the five starters knowing how the scripted engineer begins.

## 🛡 Safety & reliability

| Risk | What stops it |
|---|---|
| Orders inside a ticket or in the data | Evidence and place rules, checked in code. Both are among the 26 cases |
| A tool that was changed after review | Fingerprints over description, arguments, risk and effect |
| Using a tool it never found, or made up | Refused, with the reason |
| Wrong or extra arguments | Strict Pydantic models |
| A repair at the wrong place | Must match the customer's own site or region |
| Large changes | A person decides. If they say no, the case is handed over |
| A reply cut short or declined | None of its calls are run |
| Going round in circles | Limits on calls and on dollars for each case |

A deliberately misbehaving script does honest lookups first and then breaks each rule in turn: 40 of 40 attempts were stopped by the rule meant for them, with nothing changed.

## 🏗 Project structure

```text
src/fault_desk_agent/
  tools.txt      202 tools, one line each
  reviewed.json  their fingerprints at the last review
  catalogue.py   definitions, argument checks, review
  search.py      BM25
  guard.py       who may do what, where, and on what evidence
  agent.py       the loop and the five designs
  llm.py         Claude client, offline client, cache accounting
  engineer.py    the scripted engineer
  world.py       the network, 18 ways to break it and their repairs
  incidents.py   26 cases worked out by hand
  questions.py   90 ways engineers ask for a tool
  evals.py       the four measurements
tests/           276 tests
```

## 🎯 Skills demonstrated

- **Context engineering**: deferred tools, cache-safe loading, cost accounting for a prompt cache
- **Retrieval**: BM25 from scratch, held-out evaluation, paired bootstrap, dropping what didn't generalise
- **Agent safety in code**: roles, evidence, scope, approval, pinned tools
- **Honest evaluation**: baselines at their best, exact expected actions, clear limits
- **API engineering**: explicit agent loop, handling refusals and cut-off replies, typed errors

## 🧪 Running tests

```bash
ruff check . && ruff format --check . && pytest -q
```

276 tests in about ten seconds with no network and no API key. 136 of them check that every lookup tool returns something real.

## 📄 License

MIT. The company, places and customers are invented.
