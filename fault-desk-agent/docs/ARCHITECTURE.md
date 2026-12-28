# Architecture

## Where tools go in a request

```mermaid
flowchart LR
    subgraph front [Front of the request, cached]
      A[find_tools, finish,<br/>five starters] --> B[Instructions]
    end
    B --> C[Ticket] --> D[Lookups] --> E[find_tools result:<br/>definitions appear here] --> F[More lookups] --> G[...]
```

A prompt cache matches from the front and stops at the first difference. Tools come first. So a tool added to the list at the front makes the model pay again for the whole conversation, on every search. That is the "swap" design, and it costs about 2.5 times as much as the one I use.

The API has an answer for this. Every tool is sent with `defer_loading: true`, which keeps it out of the model's context. My search tool returns `tool_reference` blocks, and the API puts the definitions at that place in the conversation. The front stays the same.

## Decisions

**My own search tool, not the built-in one.** The API offers regex and BM25 tool search, and for most projects that is the right choice. I wanted three things around it: a search that only sees what the role may use, a refusal for any tool that was not found first, and a retrieval step I could measure offline. The client-side form is documented and returns the same blocks.

**Five starters.** Pure search spent a call finding `get_line` in every single case. The starters are the tools a fault begins with. A real desk should choose them from its own logs.

**BM25, not embeddings.** Tool descriptions are short and share words with the questions. An embedding model would mean another service or a download. The held-out misses are where it would help: "the exchange has no electricity" shares nothing with "mains". The search is one class with one method, so it can be replaced.

**The jargon list is switched off.** It lifted recall at five from 70% to 97% on 30 development questions and did nothing on 60 held-out ones. That is what fitting to a small set looks like. I left the code in, because the comparison is the useful part.

**Rules in code.** The instructions tell the model what is expected. The guard makes it true. Its checks run in this order, cheapest first, and the manager is only asked about calls that pass all the others:

1. held back after a change
2. not a tool for this role
3. not found yet
4. wrong arguments
5. a value no lookup has returned
6. outside the customer's site or region
7. needs the shift manager

**Evidence is a value, not a judgement.** The guard remembers every text value that a lookup returned. A change may only use those. It is blunt, and it stops both invented identifiers and ones planted in a ticket. It does not stop the model acting on the wrong value from the right lookup. That is what rule 6 and the manager are for.

**Fingerprints cover more than the description.** Someone who controls a tool server can change what a tool says after you have approved it. Someone in a hurry can change its risk from "major" to "read". Both change the fingerprint.

**The world keeps its own record.** The evaluation compares what really happened on the network with a list written by hand. What the agent says it did is not used.

## A bug the cases found

The place rule looked up which site a value belongs to. For a region, it found the first site in it and refused repairs that were right for the customer at the second. Two of 26 cases failed. Regions now have their own check.

## How the costs are worked out

`CacheMeter` splits each request into pieces, finds how many match the previous request from the front, and charges those at the cached price ($0.10 a million tokens for Claude Sonnet 5.5) and the rest at the price of a cache write ($2.50). "Warm" assumes another case has just used the same tools and instructions. Then the front of the first request is cached too. This matters most for loading everything, whose front is large, and leaving it out would have made my design look better than it is.

The break-even points move the size of the catalogue and hold the number of calls fixed.

## Known limits

- **Not run with a real model.** The live client follows the documentation and is typed, but no key was available here.
- **Choosing from a long list is not measured.** Models are known to choose worse from many tools. The scripted engineer is given the right one in that design, so its 26 of 26 is a ceiling.
- **Simulated network.** Each fault has one cause and clean symptoms.
- **One author** wrote the tools, the questions and the cases.
- **Up to 20 rows** come back from a list, with the full count. The agent can't ask for the next page.
- **Repairs clear a fault at once.** A real crew takes hours. The [Probate Case Agent](../../probate-case-agent/) in this repository deals with waiting.
