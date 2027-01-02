# Architecture

```mermaid
sequenceDiagram
    participant M as Model
    participant A as Agent
    participant S as Sandbox
    participant T as Tools
    M->>A: run_program(code)
    A->>S: parse, then walk
    loop every lookup
        S->>T: check_month("W001", "2026-04")
        T-->>S: result, personal text marked
    end
    alt it printed
        S-->>M: output with marked text withheld
    else it failed
        S-->>M: the line and the reason
    else it called answer()
        S-->>A: summary + figures from variables
        A->>A: every number named? every name given?
        A-->>M: accepted, or what to change
    end
```

## Decisions

### Why let a model write programs?
In the ordinary loop each result goes into the conversation and is read again on every later turn. A thousand lookups means three million tokens, even if most come from a prompt cache. In a program the results stay in variables.

It isn't always better. For one worker and one month the two designs cost about the same, and a second failed program loses the advantage. A question asked every month shouldn't go to an agent at all: it should become a report.

### Why not use the API's own version?
Claude can already call tools from code in Anthropic's hosted container (programmatic tool calling). For many projects that is the right choice: nothing to maintain and real Python. Here I wanted payroll records to stay in the company's own process, and to control what leaves it. The price is a smaller language and an interpreter that I have to get right.

### An interpreter, not a filter
The common shortcut is to scan the code for bad words and then `exec` it. Python has too many ways round that. This sandbox parses the program and walks the tree. Anything without a branch in the code is refused, so a new Python feature is refused too. Methods come from a short list for each type, and only functions placed in the table can be called.

*Rejected:* a subprocess with operating-system limits. It is stronger against bugs in the interpreter and should be added around this one in production. On its own it can't tell a name from a job title.

### Counting the work
Every node visited is a step. That misses work done inside one Python operation, so those have their own limits: number size, text length, rounding digits, and the *weight* of nested values. `x = [x, x]` repeated sixty times holds sixty small lists, but printing or comparing it visits 2⁶⁰ items. Containers are weighed before any operation that would walk them.

### Marks on personal text
`Private` is a kind of text. Tools return names, birth dates and National Insurance numbers as `Private`, and everything made from one is `Private` again: slices, letters, upper case, f-strings, joins. Printing, answers and error messages replace it.

Comparisons are allowed, because "do two people share a number?" is a fair question. That leaves a slow leak: a program could ask `name < "M"` again and again and print the results. Stopping it would mean refusing useful questions. The attack needs a model that is trying to cheat, and each program is kept in the run's record, so it can be seen.

*Rejected:* searching the output for known names. It misses "Aisha" printed backwards, and would hide the word "Una" in an innocent sentence.

### Numbers don't pass through the model
The summary may only name its figures: `{people} are owed {total_pence}`. In the program design they come from variables. In the single-call design the model has to copy them, and the check can only see that they are named.

### The law is not the model's job
`check_month` applies the rules. Three are easy to get wrong:

- A new rate or a birthday counts from the first pay period that starts on or after it.
- An overtime premium doesn't count towards the minimum wage, so gross pay can look fine and not be.
- Arrears are repaid at today's rate for the band the worker was in at the time.

Pay and the legal minimum are rounded the same way. My first version rounded the minimum up, and accused the company of a penny here and there.

### Approval is for the whole list
One yes or no covers everything proposed in a run. Names are added at that point, for the person, after the model has finished. If the run stops early, nobody is asked. Amounts above £600 for one month are refused and left for a person to look at.

## Known limits

- Live mode is untested. See the README.
- Accommodation charges, salaried and piece-rate work, and sleep-in shifts are not covered.
- Pay periods are calendar months.
- There is no `try` in programs, so one refused proposal stops the program at that line.
- The mark covers text. Private text can't be turned into a number, so a program can't work out an age from a birth date.
- The interpreter runs in the agent's own process. A bug in it would be a bug with access to payroll.

## Next steps

1. Run the 13 questions live several times each, and count wrong programs.
2. Put the sandbox in a separate process with memory and time limits.
3. Offer the best programs back to the team as saved reports.
