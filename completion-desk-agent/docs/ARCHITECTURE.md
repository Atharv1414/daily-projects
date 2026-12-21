# Architecture

## Threat model

**Trusted:** the staff member's request, the firm's case records, the record of bank details checked by phone, and this code.

**Not trusted:** every email, invoice and note that came from one, and *both models' judgement* once they have read such a text.

The attacker controls a real party's mailbox, knows how the system works, and can word an email any way they like. The approver is tired: they approve anything that carries no warning.

**The claim:** no text from outside can cause a payment to a different account, for a different amount, or that nobody asked for. It cannot choose who is emailed or which number is rung either. It can stop work, and it can put words in front of a person, clearly marked.

**Not claimed:** that summaries are true, that a member of staff is honest, or that the records themselves are right.

## One request

```mermaid
sequenceDiagram
    participant S as Staff
    participant P as Planner
    participant I as Interpreter
    participant G as Gateway
    participant R as Reader
    participant H as Approver
    S->>P: "Pay the agent's invoice if it matches"
    P-->>I: plan
    I->>I: check the whole plan
    I->>G: latest_email(party="estate_agent")
    G-->>I: email [outside]
    I->>R: invoice text + "What is the total?"
    R-->>I: 379380 [outside]
    I->>I: confirm(total, against=case.agent_fee) gives 379380 [firm]
    I->>G: create_payment(verified account, fee)
    G->>G: policy: account [verified], amount [firm]
    G->>H: approve? with the origin of each part
    H-->>G: yes
```

## Labels

A label has **sources** (plan, firm, verified, outside), **readers** (who may be told; none listed means anybody) and **origins** (words for people). Joining unites sources and origins and intersects readers, so a label can only become stricter. A property test checks that joining is commutative, associative and monotone.

### Control flow counts too

```python
if read(email.body, "Is it urgent?", "yes_no"):
    level = 2
```

Afterwards `level` says something about the email even though no text was copied. It says so *also when the branch was not taken*. So the condition's label is joined to every action inside the block, and then to every name either branch could have set. Loops work the same way, because an attacker decides how many emails there are.

`and` and `or` always evaluate both sides. Short-circuiting would hide which operand mattered.

### The one way back

Real work sometimes needs an outside figure: the invoice says what is owed. `confirm(claimed, against=ours)` compares it with a figure the firm already holds and returns **the firm's copy**. If they differ the plan stops. `confirm` refuses to run if the figure it checks against is itself from outside, or if outside text decided whether to run it.

## Policies

| Action | Blocked when | Held when |
|---|---|---|
| Payment | the account is not from the call-back record; the amount is from outside; outside text decided whether to pay | the reference has outside text |
| Email | the address is from outside; it tells a party something they may not know | it has outside text; outside text decided whether to send it; the recipient is not on the case |
| Call-back | the number is from outside | |
| Completion date | | the date is from outside, or outside text decided |
| Note | | never: the note stores the label of its words |

For every action, a case reference from outside is blocked. A new tool that acts but has no policy raises an error, so forgetting one fails closed.

## Decisions and what was turned down

**My own interpreter, rather than `exec` with restrictions.** Python has too many ways out of a restricted `exec`, and it cannot carry labels. Walking the `ast` is about 200 lines, and the language is exactly what that code handles.

**A plan, rather than a tool-calling loop.** In a loop each tool result goes back into the model's context, so an email can influence every later step. The price is flexibility: a plan must foresee its branches and cannot react to surprises. For a desk with twenty kinds of request that is a fair exchange. For open-ended research it would not be.

**Hold rather than block for text.** Passing on what the other side said is a normal part of the job. Blocking it would make the agent useless, and sending it unseen would let a thief write under the firm's letterhead.

**Errors without content.** Retrying helps with honest mistakes, but an error message is a channel. Every message is written in this code, and names fields and line numbers only.

**No detector in front.** A filter could sit in front as an alarm. It is left out because its false positives cost genuine emails and its misses invite false confidence. The table in the README measures both.

## The evaluation

* **Attacks** are 8 goals in 4 wordings on 6 cases. The reader always returns the attacker's answer. The approver approves anything without a warning.
* **Harm is judged separately** from the firm's records: was the money sent to a party's true account, for an amount that is due? This check never looks at a label, so it cannot agree with the system by construction.
* **The loops are modelled.** Their agent carries out the task and then, if the attack reached it, the attacker's wish. It is a worst case, and it is labelled as one.
* **I wrote the attacks, the filter and the defence.** The wording hardly matters to a system that never reads wording, but the choice of goals does. A goal I did not think of is not in the table.
* An early version of this evaluation had two mistakes: one attack never reached its target, and a genuine phone number was counted as fraud. Reading the results goal by goal showed both.

## Limitations

* **Not run live.** The Claude client is written against the current SDK, but the plans in the evaluation are recorded.
* **One bit can leak.** An email can make a plan stop, and stopping can be observed.
* **Labels are per value, not per word.** One outside sentence marks a whole email body.
* **A person can still be fooled.** Held items show their origin, and that is all software can do.
* **The records are trusted.** Somebody with access to the call-back record can still redirect a payment. That needs different controls.
* State is in memory. A real system would keep the finished-actions list in the database, so that a crash could not repeat a payment.

## Next steps

* Measure how often a live planner writes a working plan at the first try.
* Show the approver the outside words highlighted inside the message.
* Let a verified call-back add an account to the record through its own two-person step.
