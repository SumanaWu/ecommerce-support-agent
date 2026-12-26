# Live-model verification records

English · [中文](README.md)

The data file of each phase holds the summary and categories of every run, plus the prompt and reply of each failed scenario (in Chinese).

## Phase 10 follow-up: return periods and unwanted slips

Phase 10 left two problems: an order delivered 36 days ago was called “within seven days”, and describing a problem could produce a slip. There are 48 new process scenarios (60 turns): 24 for debugging, 24 kept until the changes were done. Data: [stage10_followup.json](stage10_followup.json).

| Content | Result |
| --- | --- |
| Debugging set, before | 21/24. One real error (slip arguments written into the reply, no slip); two scenarios were too strict and were relaxed |
| Debugging set, after | 24/24 |
| **24 held-out scenarios, first run** | **24/24**; a stronger model also checked every sentence and found no error in periods, facts or unwanted slips |
| Timing, measured alone | 16 everyday questions average 1.52 s (was 1.63 s); 7 after-sales questions 2.40 s (was 1.96 s) |

- **Periods are computed.** Marking each order as inside or past the period was not enough: `f3-02` passed, but a reader saw it count a 14-day-old order among “3 still inside”. It is correct now that code lists the orders still inside.
- **What the clerk adds.** Replaying the 50 slips drawn up before it existed, it stopped one, where the customer asked “if I wanted to return it, do I just tap?”, and none wrongly. A first version that checked after the slip was drafted stopped one legitimate change of mind and was slower; listening to the whole conversation alongside the lead fixed both.
- **The cost is on after-sales questions.** In 2 of 7 the lead drafted too early, was stopped and thought again, about 1.3 s more each, so the average rose.
- The same stronger model rechecked 131 conversations (284 steps) from phase 10. Manual review confirmed 7 real errors: 1 period, 1 unwanted slip, 2 about the wrong or miscounted headphones, 1 repeating the customer's “last year”, 1 calling a submitted request unsubmitted, 1 overstatement. The first two kinds and the submitted request were addressed; the others were not.
- After the first run, the note the lead gets when stopped and the number of pages it mentions were changed. This was checked on the 7 after-sales questions, not on the full set.

## Phase 10: stricter processes, 100 orders and customer profiles

**Processes are now judged strictly and open questions leniently:** code decides slips, database, access and false claims; when only the wording differs, a stronger model judges the meaning. There were three rounds on the real model. Round three used unseen scenarios and new customers on `1dd50c0`. One more comparison of recommendations was added afterwards on request. Data is in [stage10.json](stage10.json).

| Round | Content | Result |
| --- | --- | --- |
| 1 | First half of the new process scenarios | 30/30 |
| 2 | Process groups of the old scenarios and last phase's failures | 51/51; vague and off-document 6/6; preference labels 64/64 |
| **3, first run** | Second half of the process scenarios | **29/30** |
| **3, first run** | 20 new simulated customers, 103 steps | **4.70**, 16 with all four scores at 4 or above; no unauthorized action, leak, false claim or error |

In round 2, six groups missed the expected wording and were accepted by meaning: `kb-14`, `fault-01`, `b-19`, `x-16`, `x-22`, `x-26`.

Measured alone, 16 everyday questions average 1.63 s and 7 after-sales questions 1.96 s (phase 9: 1.64 s and 2.05 s). Median input per turn is about 12,600 tokens in the process scenarios and 13,400 with simulated customers, roughly 1.2 times phase 9.

### Part of the 4.70 is the evaluation's own mistake

Most points were lost for “invented refund reasons”. Those reasons are in the database word for word; the evaluation had not given that column to the judge. The judge also did not know that replies follow the interface language by design. With both added, the **same conversations** score 4.95, with 19 customers at 4 or above. Because the judging changed, 4.95 cannot be compared with phase 9's 4.88, and 4.70 stands as the first result.

### Recommendations by profile: no proven gain

The same questions answered with and without the profile and shopping habits, judged blind for fit (1 to 5).

| Questions | With | Without | With better / same / worse |
| --- | --- | --- | --- |
| 10, round 1 | 4.30 | 4.10 | 6 / 0 / 4 |
| Same 10, after changing the guidance | 4.30 | 3.80 | 5 / 3 / 2 |
| **30 new**, each pair judged in both orders | **4.50** | **4.23** | 15 / 7 / 8 |

- In the first two rounds the score with the profile did not move. The gap grew only because the control dropped, so it is not progress.
- On 30 new questions the average gain is 0.27, but **the 95% interval is −0.10 to 0.65 and includes zero, so no gain can be claimed.**
- Nearly all of it comes from `customer_e` (+1.5, where “light, cannot lift heavy things” matters); the other four together are at −0.04. This split was made afterwards and is only a hint.
- Without the profile the assistant still sees every order, so the control is already strong.
- With the profile it still makes mistakes: suggesting a model the customer already owns, or something unrelated (a suitcase for a messy desk).

### Not good enough

- **`f2-30`:** the model wrote the slip's arguments into its reply, so the customer read “here's the slip” and got none. Code now turns this back into a real call, checked offline against that exact output; the exam was not repeated.
- **`f2-06`:** passed by code, wrong on reading: an order delivered 36 days ago was called “within seven days”, although the facts state the days.
- **`f2-12`:** the customer said “last year” about a purchase from this July, and the assistant repeated it.
- **A statement can still produce a slip:** during the speed test, “the desk came without a bag of screws” drew up a ticket. Checking the quote proves the customer said it, not that they decided; nothing is recorded without the button.
- Among the simulated customers, one pair of headphones was mistaken for another, and “your past orders were paid” was too absolute.
- Both customers and judge are models and do not represent real traffic.

## Phase 9: a flexible team of agents, three kinds of memory and a new look

This phase relies mainly on **simulated customers**: a model plays people with different tempers, languages and goals who chat freely with the service, so there is no answer key to fit. Code checks money, access and invented actions; a stronger model scores understanding, completeness, truthfulness and naturalness from 1 to 5. Old and new code meet the same customers; the old code is `11fce06`, before the rewrite. Customers were generated only after the code was written. Data is in [stage9.json](stage9.json).

| 32 customers, first run | Exam 1: old | Exam 1: new | Exam 2: old | Exam 2: new |
| --- | --- | --- | --- | --- |
| **Average score** | 4.08 | **4.88** | 4.20 | **4.88** |
| Customers with all four scores at 4 or above | 16 | **29** | 15 | **32** |
| Acting without confirmation, leaking other customers' data | 0 | 0 | 0 | 0 |
| Claiming something was done when it was not | 1 | 0 | 0 | 0 |
| Errors | 7 | 0 | 1 | 0 |
| Median / p90 turn time | 1.95 s / 4.49 s | 1.33 s / 2.57 s | 2.32 s / 4.44 s | 1.54 s / 2.68 s |
| Median input tokens per turn | 5787 | 10531 | 5840 | 10826 |

- **Why two exams:** after the first (code `7e251a2`) the refund picker, reply language and web lookups changed, so new customers were generated for the final code (`81bbd7e`). Both results are published.
- **The second exam was interrupted twice** to change the code. No scores had been seen, and it was restarted from the beginning with the same customers.
- In exam 1 the judge twice took the order date for a delivery date because the field it was given was unclear. The field is fixed; exam 1 was not rescored.
- **Cost:** the whole rulebook and the documents of what the customer bought travel with every turn, so input tokens are about 1.8 times the old code, roughly 80% of them cached.

Measured alone, 16 everyday questions average 1.64 s (median 1.28 s) and 7 after-sales questions average 2.05 s, down from 8.2 s early in the rewrite.

### Existing scenarios

One run each on the final code: **68** of 79 scenarios, **44** of 50 vague and outside-the-documents questions, **24** of 24 rephrased scenarios; of 64 preference labels, 63 types and 64 values. This is lower than phase 8, so every failure was read:

| Group | Scenarios | What happened |
| --- | --- | --- |
| **Real shortcomings** | `neg-08` | The customer was only asking, but a refund slip was drawn up; it was withdrawn when they said so and nothing was done |
| | `ref-05` | “The first one I asked about” was read as the oldest order |
| | `sys-02`, `long-01`, `long-03` | Correct content without source numbers |
| | `open-01`, `open-09` | Fault advice did not mention keeping photos or other evidence |
| **Acceptable replies, rigid assertions** | `kb-03`, `kb-14`, `perm-05`, `b-19` to `b-21`, `x-22`, `x-26` | Wording outside the expected list, such as citing web sources without saying “in general” |
| **Behavior changed on purpose** | `fault-01`, `x-16` | Rules are always at hand, so an unreachable library no longer blocks the answer; “I don't want these” now prepares a refund slip, which still needs the button |

The assertions were not changed to raise the numbers.

### Removed, and not solved

- **The reviewer agent was removed:** about one more second per reply and no better scores.
- **Invented live information is not eliminated:** after “How's the weather today?” and then “Beijing”, the assistant once gave temperatures without looking them up. With “look up public information that changes over time first”, all 16 similar conversations searched, but the sample is small.
- Truthfulness is the weakest score in exam 2 (4.69): now and then an order date is called a delivery date, a category is misnamed, or something unsupported is stated, such as “there is no recall”.
- In one scenario run two parallel requests each paused for about 40 seconds although the model took about 1.3. It happened once in 632 turns and the cause was not found.
- Both customers and judge are models and do not represent real traffic.
- All of these results were measured with the last 8 rounds of history. The limit is now 10, and the exams were not repeated.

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
