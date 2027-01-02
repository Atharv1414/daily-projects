# 🗂 Disclosure Sifter: What Must a Person Read?

In an English lawsuit each side must hand over the emails that matter, and somebody is paid to read all of them first. Most of the pile is repetition: the same email from five mailboxes, replies that quote everything before them, drafts that differ by a number. This C++ program cuts the pile down and gives a reason for every email it takes out.

It also finds three things a tired reader misses: replies where **somebody changed the words they were quoting**, emails that are quoted but **were never handed over**, and the same advice marked both "privileged" and "disclose".

On 100,000 invented emails it leaves 25% to read in full and 9% where only the changes matter. It takes 0.7 seconds.

## 🏛 Architecture

```mermaid
flowchart LR
    F[Load file<br/>from the collector] --> P[Take each email apart<br/>own text + quoted messages]
    P --> C{Same email,<br/>another mailbox?}
    C -- yes --> S1[Skip: copy]
    C -- no --> T{A later email<br/>repeats all of it?}
    T -- yes --> S2[Skip: repeated]
    T -- no --> M[Sketches suggest<br/>similar texts] --> J[Exact comparison] --> G[Groups around<br/>a lead email]
    G --> R[Read in full]
    G --> D[Read only the changes]
    P -.-> A[Changed quotations<br/>Missing emails]
    S1 & S2 & D -.-> K[Privilege conflicts]
```

Design decisions, what I rejected and the known limits are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

**Role focus:** Software Engineer · **Stack:** C++20, CMake, GoogleTest, `std::jthread`, AddressSanitizer and UBSan. No other libraries

## 🧩 The problem

Review is usually the most expensive part of disclosure, and the other side can challenge how documents were left out. So a tool has to do two things at once: remove a lot, and never remove something it can't explain. "An algorithm thought it was similar" is not an explanation a court will enjoy.

## ✨ Features

- **Every skipped email names the one to read instead.** Results are written as an overlay in the same load file format that review platforms import.
- **Quotations are checked word for word.** Wrapping, `>` marks and curly apostrophes are ignored. A missing "not" or a changed digit is not.
- **Missing emails.** If a reply quotes an email that no mailbox contains, it is listed with its sender and time.
- **Attachments count.** An email isn't "repeated later" if the later one dropped its attachment.
- **Similar texts found fast, decided exactly.** MinHash sketches pick the pairs and an exact comparison makes the decision.
- **Groups you can rely on.** Each member was compared with the email you read, not with a friend of a friend.
- **Legal notices are ignored** without being told what they say: wording found in over 5% of texts is not evidence of similarity.
- **Strict input.** A bad date or repeated document number stops the run and names the line.

## 🚀 Quick start

```bash
cmake --preset release && cmake --build --preset release
./build/release/sifter generate mail.dat --documents 20000
./build/release/sifter review mail.dat --out overlay.dat
./build/release/sifter diff mail.dat HD-0006694 HD-0006695
./build/release/sifter measure          # every number in this file
```

## 📟 Example output

Real output, shortened:

```text
20000 emails
  read in full                          4935    24.7%
  read only the changes                 1792     9.0%
  skip: copy from another mailbox       8888    44.4%
  skip: repeated in a later email       4385    21.9%

Quotations that don't match the original: 9
  HD-0006694 as quoted in HD-0006695 by Felix Amory <felix.amory@amorylisle.example>
    ... handrail the insurers engineer measured [-83-] {+93+} mm of movement behind the ...

Emails quoted but never handed over: 401
  from ravi.menon@tideworksdesign.example, 2 March 2024 at 02:59, quoted in HD-0000010

Privileged and disclosed at once: 90
  HD-0000037 is privileged, HD-0006615 is to be disclosed (copy)
```

### Measurements

100,000 emails on an 8-core Apple laptop with 8 GB of memory.

| Question | Result |
|---|---|
| Copies, repeats, changed quotations and missing emails against what the generator planted | All found (44,136, 22,221, 72 and 2,050), none wrong |
| Similar pairs found by sketches, against comparing every pair | 16,339 of 16,339 |
| Comparisons needed | 30,831 instead of 440 million |
| Time for that step | 0.05 s instead of 32 s |
| Whole review, 1 thread and 8 threads | 1.66 s and 0.71 s |

Three choices that the measurements settled:

| Choice | Alternative | What the alternative costs |
|---|---|---|
| Groups around a lead | Join anything linked (union-find) | 4,776 of 10,838 emails would sit with a lead they don't resemble, the worst sharing 42% |
| Ignore legal notices | Compare everything | 13,787 emails called similar instead of 8,901 |
| One hash for each run of words | The textbook 128 | 11 times slower for the same error (0.026 and 0.025) |

**What these numbers are not.** I wrote both the generator and the parser, so a perfect score means the logic is right for the two email layouts they share. Real mailboxes have more layouts, other languages and HTML. The saving depends on how much people reply and copy, which I invented. Eight threads are only 2.3 times faster than one, because finding copies and following threads still run on one.

### A bug worth admitting

For a while every word hashed to zero. The copy and thread stages still gave perfect answers, because each match is confirmed on the words themselves, so only the similarity stage showed it. Later the sanitizers caught a map key pointing at a deleted string, in a build that looked fine. Both now have tests.

## 🏗 Project structure

```text
include/disclosure/   public headers
src/
  load_file.cpp   the industry load file, read strictly
  text.cpp        words, hashing, runs of words, exact similarity
  uk_time.cpp     clock changes and the two date layouts
  threading.cpp   quoted messages, repeats, changed and missing emails
  minhash.cpp     sketches, banding, candidate pairs
  cluster.cpp     groups around leads, and chains for comparison
  diff.cpp        shortest word-by-word difference (Myers)
  review.cpp      puts the stages together and checks privilege
  generator.cpp   the invented dispute and its planted truth
apps/             command line and measurements
tests/            92 tests
```

## 🎯 Skills demonstrated

- **Algorithms chosen by measurement**: MinHash, locality-sensitive hashing, Myers diff, each tested against a slow and obvious version
- **Modern, safe C++**: value types, ranges, `jthread`, no `new` or `delete`, warnings as errors, sanitizers on every test run
- **Concurrency without surprises**: the same answer on any number of threads, and a test for it
- **Domain thinking**: privilege runs one way through a quotation, attachments get dropped, UK clocks change
- **Honest evaluation**: planted truth recorded separately, baselines, stated limits

## 🧪 Running tests

```bash
cmake --preset dev && cmake --build --preset dev && ctest --preset dev
```

92 tests in about ten seconds, with AddressSanitizer and UndefinedBehaviorSanitizer on.

## 📄 License

MIT. The dispute, companies and people are invented. This is a portfolio project, not legal advice.
