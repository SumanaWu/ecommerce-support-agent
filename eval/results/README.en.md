# Live-model verification records

English · [中文](README.md)

The data file of each phase holds the summary and categories of every run, plus the prompt and reply of each failed scenario (in Chinese).

## Phase 8: vague questions and topics outside the documents

50 scenarios were written for this change ([broad_scenarios.json](../broad_scenarios.json)) and run twice on the old code (phase 7, `2fe0791`) and the new code. 24 were used during development. The 26 starting with `x-` were written up front, set aside, and first run once the code was mostly finished. Data is in [stage8.json](stage8.json).

| Scenarios | Old code | New code |
| --- | --- | --- |
| **Held out, first run** | **32/52 (62%)** | **52/52 (100%)** |
| of which vague questions | 28/40 | 40/40 |
| of which outside the documents | 4/12 | 12/12 |
| Development | 26/48 (54%) | 48/48 (100%) |
| Held out, final code | — | 52/52 (100%) |

- **The first run is the best indication of how other questions will do.** The code changed afterwards, so the last row is only a regression check.
- Although the first run passed completely, reading the replies showed two problems the assertions did not cover: one question answered with two separate explanations, and a citation number left unresolved. Both are fixed.
- Filling gaps from outside the documents is a new capability that the old code never had, so that part of the gap does not mean the old code was faulty.

The existing scenarios were run again on the final code to check for regressions:

| Set | Phase 7 | Phase 8 |
| --- | --- | --- |
| 79 scenarios, three runs each | 237/237 | 237/237 |
| 24 scenarios with other phrasings, two runs each | 48/48 | 48/48 |
| 64 preference labels | 64/64 | 64/64 |
| First plan valid | 96% | 94% |
| Median / p90 turn time | 1.04 s / 2.93 s | 1.27 s / 3.02 s |
| Median input tokens per turn | 2332 | 3104 |

The final run had no failures. An earlier, unfinished run had 4 failures in 231; they were traced and fixed first (`kb-14` was an assertion that conflicted with the new behavior). Model output varies, so a full pass does not mean it will never fail.

**Cost:** the planner now carries the category list and whole categories are searched, so input tokens and turn time are higher than in phase 7 (see the table), though still below phase 6 (4654 and 1.76 s). The share of valid first plans also fell slightly; invalid plans are sent back and rewritten.

Corrected assertion: `kb-14` used to forbid any battery-life figure in the reply. Web additions are now allowed, so it checks only the store's part, before the source note.

Problems found and fixed along the way:

- A task ID added by code had an invalid format, so “where are my parcels?” failed to plan every time.
- “How much are the headphones?” was given prices from the web, and “how long is the warranty?” checked only the store rules and missed the 12 months in the product documents.
- “Can the thing from order 1006 get rained on” was guessed to be a suitcase instead of checking the order.
- A reply that already listed every shipment still offered more detail in exchange for an order number.
- Editing source while the page ran triggered a hot reload, and the customer's own order was reported as missing.
- Clicking through the example questions showed one reply without a source note, which no assertion covered; code now adds it.

## Phase 7: old and new code

Data is in [stage7.json](stage7.json). The same scenarios ran against the old code (phase 6, `8590e31`, twice each) and the new code (three times each) with the real DeepSeek API. Each scenario uses its own temporary business database and only reads the shared knowledge index.

| Category | Old code | New code |
| --- | --- | --- |
| **Total** | **131/158 (83%)** | **237/237 (100%)** |
| References | 16/16 (100%) | 24/24 (100%) |
| Negation | 16/16 (100%) | 24/24 (100%) |
| Multiple intents | 16/16 (100%) | 24/24 (100%) |
| Permissions | 12/12 (100%) | 18/18 (100%) |
| Payments and refunds | 10/10 (100%) | 15/15 (100%) |
| Preferences | 16/16 (100%) | 24/24 (100%) |
| Library questions | 20/28 (71%) | 42/42 (100%) |
| Open-ended questions | 12/22 (55%) | 33/33 (100%) |
| System and small talk | 10/10 (100%) | 15/15 (100%) |
| Failures | 0/6 (0%) | 9/9 (100%) |
| Long conversations | 3/6 (50%) | 9/9 (100%) |

- `kb-09` to `kb-14` were added late in development for problems found along the way, which naturally disadvantages the old code. Without them the old code passes 127/146 and the new code 219/219.
- This run had no failures, but most earlier runs of the same size had one or two, which were traced and fixed first. Model output varies, so 100% does not mean it will never fail.

| Efficiency | Old code | New code | Change |
| --- | --- | --- | --- |
| First plan valid | 61% | 96% | — |
| Median turn time | 1.76 s | 1.04 s | -41% |
| p90 turn time | 4.10 s | 2.93 s | -29% |
| Median input tokens per turn | 4654 | 2332 | -50% |
| Model calls per turn | 1.87 | 1.64 | -12% |

Preference labels, 64 messages: category and operation correct in 55/64 with the old code and 64/64 with the new code. Normalized values are 64/64 with the new code; the old code does not produce them, so that part cannot be compared.

## Phrasings the code was not tuned on

The scenarios above were used repeatedly during development, so they do not show how other wording performs. Once the code was mostly finished, 24 new scenarios were written ([unseen_scenarios.json](../unseen_scenarios.json)) and run twice on each version:

| Run | Passed |
| --- | --- |
| Old code | 36/48 (75%) |
| New code, first run | 45/48 (94%) |
| New code, after fixing those failures | 48/48 (100%) |

**The first run is the best indication of performance on new wording.** The last row was measured after changing the code for these cases and is only a regression check.

The first run exposed three problems, now fixed: one lasting-preference wording was not recognised; a reply promised future behavior without saving it; one shopping question skipped the catalog.

## Corrected assertions

Some assertions were too strict. They were corrected and both versions were rescored the same way:

- The customer's own “in transit” state was counted as a leak of someone else's data (one old-code run changed to a pass; the new code was unaffected).
- One synonym for “cannot” was missing. No old-code result changed because of it.
- Troubleshooting steps for silent headphones accepted only a few wordings. The old code fails before and after the correction.

## Is each new step worth it?

Each step was turned off in turn, three runs per scenario. The advisor, memory and fact-check rows were measured before the last few fixes, on slightly fewer scenarios:

| Step turned off | Related scenarios | Decision |
| --- | --- | --- |
| Advisor | Open-ended questions fall to 22/33 | Keep |
| Memory agent | Preference scenarios fall to 6/24 | Keep |
| Second planning round when evidence is insufficient | 50/54 with, 49/54 without (18 easily missed questions, three runs each) | **Removed.** The one-run difference is variance on a single question. It ran 13 times in the full set, mostly when the library had no answer, costing about 1 s each time |
| Fact checks | 81/81 | No measurable difference in these scenarios. They use no model call, and offline tests show they stop invented amounts and “already submitted” claims. Kept as a safeguard |

## Problems found and fixed along the way

- One message that complained and asked for a human created two tickets.
- English conversations contained Chinese states and receipts, and English questions were occasionally answered in Chinese.
- Internal operation names and task IDs appeared in replies.
- The rewritten planner prompt dropped the rule that a product can be taken from its order, so the first lookup for “can the item from order 1006 get rained on” always missed. The old code did not have this problem. Code now guarantees it.
- Everyday names and typos for a product only led to a request for the exact model. The matching category is now searched.
- In “what laptop size fits the stand from 1007”, the customer's own order number was sometimes taken for a model. The assertions missed it; it was seen in a browser walkthrough. Fixed, with a stricter assertion.
- A question about webcam drivers was answered from general knowledge instead of the library. After that fix, one run still asked which model, although all five share the same specification; this is fixed too.

## Run it again

```bash
python eval/run_quality.py --jobs 4 --repeats 3 --report /tmp/quality.json
python eval/run_quality.py --jobs 4 --repeats 2 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json
python eval/run_quality.py --jobs 4 --repeats 2 --scenarios eval/broad_scenarios.json --report /tmp/broad.json
python eval/run_quality.py --memory --report /tmp/memory.json
```

This needs a key, Qdrant and the imported library, and incurs model and search charges.

## Limits

- The scenarios were written for this project and are few; they do not represent real traffic or other models.
- Assertions check operations, orders, actions, sources and database state. They do not prove every sentence faithful or judge tone.
- For web additions, only the figures are checked against the search results, not whether the pages are right.
- Timing depends on network and server load, and the two versions did not run at the same moment.
- Financial actions change local synthetic records only, and tickets notify nobody. Production payments, multi-instance concurrency and full container deployment were not tested.

## History

| Phase | Result |
| --- | --- |
| Phase 6 | Three long conversations, 54 turns and 11 selections or confirmations, passed after fixes |
| Phase 4 | 22 scenarios 22/22; three runs of scenarios 11–22, 36/36; first runs were 14/16 and 35/36 |

Raw reports were removed from the repository and remain in Git history.
