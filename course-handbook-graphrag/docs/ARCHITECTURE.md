# Architecture

```mermaid
flowchart TB
    subgraph Offline["Index time"]
        W[corpus.build_world<br/>ground truth] --> T[write_passages<br/>varied prose]
        T --> X[extraction.extract_all]
        X --> FT[FactTable: by subject+relation,<br/>staff aliases, entity home passages]
        T --> B[BM25 index]
    end
    subgraph Online["Question time"]
        Q[question] --> PL[planner.plan]
        PL --> RT{retriever}
        RT -->|flat| B
        RT -->|iterative| B
        RT -->|graph| FT
        RT --> RD[reader.read<br/>re-extracts facts from<br/>the k passages only]
        RD --> ANS[answer + citations / refusal]
        ANS -.-> LLM[llm.phrase<br/>citations re-checked]
    end
```

## Key decisions and trade-offs

1. **A generated handbook with an answer key, not a scraped one.** Multi-hop evaluation needs gold supporting passages for every question; generating the world first and the prose second gives them exactly. *Cost:* the prose is less varied than a real handbook. To keep it honest, the generator includes phrasings the extractor was never written for, so extraction recall is 0.993, not 1.0, and those misses show up as end-to-end failures.
2. **Rule-based extraction.** Handbook prose is formulaic; regular expressions give measurable, repeatable precision (1.0 here) and their failures are understandable. *Rejected:* an LLM extractor, which needs a key, costs money per rebuild and makes errors that are hard to count. The `LLMClient` seam is where one would go.
3. **One planner and one reader for every system.** If the graph system had a better reader, the comparison would say nothing about retrieval. The reader works only from facts re-extracted from the k retrieved passages, so a system gets credit only for passages it actually retrieved.
4. **People must be confirmed against the staff directory.** A module page may say "Dr Okafor"; the reader only names someone once it has their directory entry. It makes questions about convenors genuinely two-passage, which is how a careful human would answer them too.
5. **Refuse, do not guess.** A missing hop gives a refusal that names the missing link. The evaluation reports wrong answers and refusals separately, because a wrong answer about a pass mark costs a student far more than "ask your department".
6. **A strong, tuned baseline.** The iterative BM25 baseline gets up to three rounds, mines both module codes and staff names, and its BM25 k1 and b are grid-searched on dev (k1 = 1.8, b = 0.4). A straw-man baseline would inflate the graph's win.
7. **The test split is held out by department and by wording.** Dev questions are about Computing, Mathematics, Physics and Economics in the dev wordings; test questions are about the other four departments, half in paraphrased wordings. The paraphrase that trips the planner was found on test and deliberately not patched.
8. **The graph retriever fills unused budget with BM25.** When the plan fails (unknown entity or relation), the system degrades to flat BM25 instead of returning nothing.
9. **The LLM only phrases.** The answer and its support are decided deterministically; the model's reply is accepted only if its citations are a subset of the passages it saw and it contains the reader's answer.

## Data model

* `Passage(pid, kind, entity, heading, text)`: kinds are module, person, department, programme and regulation.
* `Fact(subject, relation, obj, pid)`: relations are title, credits, level, semester, department, convenor, prereq, exam, office, role, head, building, director, compulsory and pass_mark.
* `Plan(kind, start, path)`: kind is path, compare or unknown.

## Limitations and next steps

* The planner is a cue lexicon: robust to the paraphrases it covers and brittle beyond them. An LLM planner constrained to the graph's relation vocabulary, evaluated on the same held-out split, is the obvious next experiment.
* Extraction does not handle drift. A fallback that asks a model to extract only when rules find nothing, with its output validated against the schema, would close most of the remaining gap.
* Single-valued hops only: questions about modules with two prerequisites are refused at the ambiguous hop rather than answered for both.
* Regulations are a single version; a real handbook changes each year and would need the point-in-time handling of an earlier project in this portfolio.
* The corpus is small (184 passages), so latency numbers say little about scale; the graph walk is O(path length × beam) and BM25 is a posting-list scan.
