# 🔐 Student Record Permissions

A service that answers one question for every other system in a college group: **may this person see this student's record?** Access follows from facts, such as "Tess tutors this student" or "this parent's access ends on the 18th birthday", and from one short rule book that a safeguarding lead can read. It also answers the harder questions: who can see this student, why, who could on 3 March, and who would gain access if we changed this rule.

The design follows Google's Zanzibar paper (relationship-based access control). The engine is written from scratch in C#. Northmoor College Group is fictional and all data is generated.

## 🏛 Architecture

```mermaid
flowchart LR
    P[Portal, timetable,<br/>marks system] -- check --> A[API<br/>keys and roles]
    H[Enrolment, HR] -- facts --> A
    A --> F{How fresh?<br/>token, latest,<br/>date in the past}
    F --> C[(Answers<br/>by revision)]
    C -- not known --> E[Evaluator]
    E --> R[Rule book<br/>of that revision]
    E --> S[(Facts, all<br/>revisions, SQLite)]
    O[Data protection office] -- new rules --> I[Impact preview] -- approval code --> A
```

Design decisions, trade-offs and limits: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C# / .NET 10, ASP.NET Core minimal APIs, SQLite (versioned rows, triggers), server-sent events, xUnit + `WebApplicationFactory`

## 🧩 The problem

Colleges hold safeguarding notes, marks and attendance for thousands of teenagers. Role-based access ("teachers can see students") is far too wide, and lists of names go out of date every week. The difficult parts:

* **Access comes from relationships.** A teacher sees the students on their courses, a head of department everybody in the department, a cover teacher the same until Friday.
* **Exceptions win.** A safeguarding lead whose own child is a student must not read that child's notes.
* **Old answers leak.** Take a tutor off a student, then write a note about that tutor. A cache a few seconds behind shows it to them.
* **Rule changes are frightening.** Nobody can say who a one-word edit lets in.
* **Afterwards, people ask.** "Who could see this in March?" needs the people, the rules and the end dates of March.

## ✨ Features

* **A readable rule book** with either `+`, both `&`, but not `-`, and follow `->`. Mixing them without brackets is an error, and so is a rule that depends on its own denial
* **Example cases next to the rules** ([college.tests](policy/college.tests)), run like unit tests
* **Four questions**: check (one or 500), who can see this, what can this person see, and why
* **Tokens**: every write returns one. Send it with a question and the answer includes that write
* **End dates** on any fact. A remembered answer is dropped the second a fact behind it ends
* **Any day in the past**, with the facts and rules of that day. Triggers stop history being edited, even with SQL
* **Preview of a rule change**: names everybody who gains or loses access. Publishing needs the code from that preview, and the code stops working if the effect changes
* **Safe writes**: all or nothing, preconditions, idempotency keys, up to 1,000 changes at once
* **Live change feed** (server-sent events) that continues from any token
* **Fails closed**: groups inside groups inside each other are handled; too much depth or work is an error, never a yes

## 🚀 Quick start

```bash
dotnet build -c Release
# check the rule book against its example cases
dotnet run -c Release --project src/Gatehouse.Cli -- test policy/college.gate policy/college.tests
# the story below, in a temporary database
dotnet run -c Release --project src/Gatehouse.Cli -- demo
# the API, with the demo keys demo-reader, demo-writer and demo-admin
dotnet run --project src/Gatehouse.Api --environment Development --urls http://localhost:5190
```

```bash
# publish the rules, add a fact, ask why
python3 -c "import json;print(json.dumps({'rules':open('policy/college.gate').read()}))" |
  curl -X PUT localhost:5190/schema -H "X-Api-Key: demo-admin" -H "Content-Type: application/json" -d @-
curl localhost:5190/relationships -H "X-Api-Key: demo-writer" -H "Content-Type: application/json" \
  -d '{"changes":[{"action":"put","relationship":"student:s1#guardian@user:mum","until":"2027-03-14T00:00:00Z"}]}'
curl localhost:5190/explain -H "X-Api-Key: demo-reader" -H "Content-Type: application/json" \
  -d '{"subject":"user:mum","permission":"view_attendance","resource":"student:s1","freshness":{"latest":true}}'
```

The API description is at `/openapi/v1.json`.

## 📟 Example output

The rule for safeguarding notes, from [policy/college.gate](policy/college.gate):

```text
permission view_safeguarding =
    ((tutor & college->safeguarding_trained) + college->safeguarding_lead) - conflict
```

`gatehouse demo`:

```text
12,000 students, 109,480 relationships


Who can read the safeguarding notes of student:northmoor-s00007?
  user:northmoor-dsl

Why not the deputy safeguarding lead?
  no   student:northmoor-s00007#view_safeguarding
    no   removed by an exclusion
      yes  student:northmoor-s00007#conflict@user:northmoor-deputy-dsl

A tutor is taken off the student. A second later, a note about that tutor is written
  asked without the token: ALLOWED   (up to 5 seconds old)
  asked with the token:    denied
  as of yesterday:         ALLOWED   (for an investigation)

Somebody proposes: tutors should not need training to read safeguarding notes
  4,927 gains, 0 losses, 204 people affected
  + user:northmoor-t00000 view_safeguarding student:northmoor-s00000
  + user:northmoor-t00000 view_safeguarding student:northmoor-s00001
  + user:northmoor-t00000 view_safeguarding student:northmoor-s00002
  publish without approval: refused. 4927 gain and 0 lose access. Preview the change and send its approval code.
  publish with code ed6989026543f90e: done
```

The proposal removes one condition. The preview turns it into a number a manager can say no to.

## ⏱ Speed

`gatehouse bench` on an Apple M2, 12,000 students and 109,480 relationships in SQLite, called in process (no HTTP):

| | Median | 99th percentile |
|---|---|---|
| Check, first time | 96 µs | 271 µs |
| Check, repeated | 0.2 µs | 0.7 µs |
| Who may see a student | 133 µs | 758 µs |
| Which students may a teacher see | 2.8 ms | 36 ms |
| The same, by checking all 12,000 | 368 ms (one run) | |
| Preview of a rule change (62,000 access lists under both rule books) | 1.3 s (one run) | |

On all eight cores it makes about 17,600 first-time checks a second, less than twice the speed of one core. SQLite on one machine is the limit; the architecture notes say what would replace it.

## 🏗 Project structure

```text
policy/                 the rule book and its example cases
src/Gatehouse.Core/     rule language, evaluators, impact analysis. No database, clock or web
src/Gatehouse.Storage/  versioned SQLite store, answer cache, choice of revision
src/Gatehouse.Api/      endpoints, API keys, change feed
src/Gatehouse.Cli/      policy tests, demo, benchmark, data generator
tests/Gatehouse.Tests/
```

## 🎯 Skills demonstrated

* **Authorisation design**: relationship-based access control, least privilege, exclusions, fail-closed defaults
* **Language implementation**: lexer, recursive-descent parser and static checks with line numbers
* **Algorithms**: graph search with cycles, fixed points, stratified negation, reverse reachability
* **Consistency**: snapshot reads by revision, causal tokens, a cache that never needs invalidation
* **API engineering**: ASP.NET Core minimal APIs, authentication, problem details, idempotency, server-sent events
* **Testing**: four independent evaluators compared on 300 random worlds, and faults planted to prove the tests notice

## 🧪 Running tests

```bash
dotnet test
```

82 tests: the rule language, evaluation, storage, the policy's own examples, and the API over HTTP.

## 📄 License

MIT
