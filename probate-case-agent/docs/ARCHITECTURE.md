# Architecture

## What the journal looks like around a payment

```mermaid
sequenceDiagram
    participant A as Agent
    participant J as Journal
    participant B as Bank
    participant S as Solicitor
    A->>J: intent: pay_tax, key K
    A->>B: pay £30,000
    Note over A: power cut
    A->>J: (restarted) read the journal
    J-->>A: K has an intent and no result
    A->>S: did £30,000 to HMRC go out?
    Note over A: sleeps
    S-->>A: yes, it is on the statement
    A->>J: done: K, paid £30,000
```

## Decisions

### Record both sides of an action
With only results recorded, a crash after acting looks the same as a crash before acting. Recording the intention first splits the two. It costs one more disk write for each outside action, and there are only a handful of those in a case.

Tools that only learn or work something out don't need it. Their facts and their result are one database write, which happens or doesn't.

### Recovery depends on the other side
No protocol makes an action happen exactly once if the other side takes no part. So each tool says what its other side offers:

| Other side offers | Used for | After a crash |
|---|---|---|
| An idempotency key | email, portal, solicitor's desk | Repeat with the same key |
| A way to look things up | paper post | Search for our reference, then send only if it is missing |
| Neither | bank payment | Ask a person |

Asking costs a day or two, and only when a crash lands inside the payment. If the person says it didn't happen, the retry is recorded as a new intention with its own question. Otherwise a second crash would be settled by the answer to the first.

### Rebuild the conversation, don't re-run the code
Workflow engines often resume by running the program again from the top and feeding it recorded results. That requires the code to make the same calls in the same order for as long as the case lives. Here the journal holds the conversation itself. Resuming means reading it back, finding any tool call without a result, and going on from there. Recorded model answers are returned exactly as received, including thinking blocks, which the API requires.

*Rejected:* a workflow framework such as Temporal. It would be the right choice in production, but the recovery logic is what this project is about.

### A fresh conversation for each waking period
One conversation for the whole case would grow for months and cost more with every turn. Each period starts from a brief built out of the recorded facts, and no model is asked to summarise anything. It also gives a safe place to change versions: if the prompt, tools or model change during a case, the calls in progress are settled and the next conversation uses the new ones.

What this loses is any reasoning the model did last month that it didn't turn into a fact. If that starts to matter, the answer is a tool for recording notes.

### Facts, not a state table
The case state is worked out by replaying facts. There is one source of truth, and no update can be half applied. A case has tens of facts, so replaying is instant.

### Rules live in the tools
The prompt explains the job. The tools enforce it. `pay_tax` takes no inputs: the payee is fixed and the amount comes from the approved figures. A letter that talks the model into paying someone else has nothing to call. A refusal says why, so the model can correct itself.

## How it was tested

- **Every single crash.** The code calls a hook before and after each record, after each outside action and after each model reply. A clean run counts them. Then the case is run again once for each, cut off there and restarted. The outside world keeps its own record, and the two are compared.
- **Many crashes.** Hypothesis picks up to twelve crash points in one case, which includes crashes during recovery.
- **A real kill.** A child process is stopped with `SIGKILL` while writing. Everything it had reported as written is there, with no gaps.
- **Two baselines** use the same code with less recorded, so the difference comes from the design. They have no stable key to give the outside world, because a key that survives a crash is part of what the journal provides.
- **A careless model** makes one kind of mistake at every chance.

## Known limits

- **Not run with a live model.** The scripted model shows that the harness holds. It says nothing about Claude's judgement on real letters.
- **The outside world is simulated,** in one process with the agent. Real integrations would add timeouts, where a call may have worked although no answer came. The "in doubt" path covers that, but nothing here exercises it.
- **A model call can be paid for twice** if the crash falls between the answer and the record. It costs a fraction of a penny and changes nothing outside.
- **SQLite** suits one machine. The leases would carry over to PostgreSQL unchanged; the single-writer transactions would need row locks.
- **The tax is simplified:** no lifetime gifts, business relief, trusts or downsizing.
- **The amount check is literal.** It confirms that a letter states a figure, not that the figure is for the right account when one bank holds two.

## Next steps

Live runs with a graded set of messier letters, a notes tool, and timeouts as a second kind of fault in the crash test.
