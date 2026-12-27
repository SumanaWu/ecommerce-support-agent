# Live-model verification records

English · [中文](README.md)

The data file of each phase holds the summary and categories of every run, plus the prompt and reply of each failed scenario (in Chinese).

## Guessing the next line in the message box

The lead guesses what the customer will say next along with its reply, with no extra model call. Data in [next_line.json](next_line.json).

| What | Result |
| --- | --- |
| 13 consecutive turns in Chinese and English | A guess in **12/13**; still 2 calls (3 with a slip) and no change in time |
| 8 refund route scenarios | **8/8** |
| 14 preference scenarios (75 turns) | **14/14** |

- The first version changed only the system prompt and got a guess in 6 of 13 turns: stored replies no longer carry that line, so the model copied them, and with a slip the words live in tool arguments. A short reminder at the end of each turn and a separate field on the slip tools fixed it.
- How accurate the guesses are was not scored, and no unseen set was kept for it.

## Phase 12: calls only when needed; unshipped orders refunded at once

Data: [stage12.json](stage12.json); new questions: `eval/stage12_unseen.json`.

| Content | Result |
| --- | --- |
| 8 refund-route scenarios | **8/8** |
| 108 process scenarios (131 turns) | **106/108**. Two still expected the old rule, “unshipped is only recorded”; the replies cancelled and refunded as the new rule says. The expectations are updated |
| 14 preference scenarios (75 turns) | **14/14** |
| 12 new scenarios, **first run** | Scored **7/12** by code. All five misses are a wrong expected value in the questions (a missing refund is `none` in the database, the question said null); none of the five failed anything else. Not re-run |

The same 12 everyday sentences, each in a new chat, timed on their own:

| | Before | Calls on demand | Orders also moved ahead of history |
| --- | --- | --- | --- |
| Model calls | 49 | 33 | 33 |
| Input not served from cache | 164,693 tokens | 170,101 | **62,822** |
| Mean time | 1.67 s | 1.69 s | 1.67 s |

- **This saves calls and cost, not time.** The clerk and title calls dropped already ran alongside the reply.
- “Show others” on the home page went from 1 call to 0.
- With the clerk only on demand, none of the three sets showed an unwanted or a missing slip.

## Refund routes: at once within seven days, otherwise recorded

Within seven days of delivery, and with no special product requirement, the button completes the refund; everything else is only recorded. Data: [refund_routes.json](refund_routes.json); new questions: `eval/refund_scenarios.json`.

| Content | Result |
| --- | --- |
| 8 new scenarios (10 turns), **first run** | **8/8** |
| 24 old refund scenarios, first pass | **23/24**. “Refund it if it is still within seven days” was true, yet no slip was drawn up |
| That scenario, 16 runs each | Old code with the new documents 15/16; rewording the facts only 6/16; adding “if the condition holds, do it” **16/16** |
| Last round: 49 old scenarios on refunds, asking, changing one’s mind and talking first | **49/49** |
| Timed alone, the same 8 scenarios twice | Mean 1.97 s against 1.84 s before; the same number of model calls, a small gap that does not prove a slowdown |

- **Why no slip appeared.** The order facts said “refunded once they press the button”, so the model assumed a button was already on screen. Rewording was not enough, so one general principle was added.
- The rule changed, so 9 expectations in old scenarios moved from “requested” to “completed” and those scores cannot be compared with earlier ones. For the same reason the old version scores 4/8 in the timing run; only its time is used.
- **Rerun after merging “preferences in effect everywhere”:** old refund and process scenarios 57/58, preferences 14/14, refund routes 8/8, “refund if within seven days” 16/16. The miss, `f4-18`, is a support ticket: the reply mentioned a button but no slip was drawn up. It scored 16/16 both before and after the merge, so it is occasional. Another 9 preference scenarios scored 7, missing one emoji and one polite “您”; they were not run again.
- **One more problem found while merging:** switching the refund to another order drew up no slip in 3 of 17 runs, against 16/16 on the latest main. The lead had also mentioned an order nobody asked about, which misled the clerk; it now speaks only of the order being refunded, 16/16.

## Phase 11 follow-up: long-term preferences in effect everywhere

With emoji turned on, small talk had them but order lookups and payments often did not. The model was only given a short label, “emoji: available”, and treated it as optional. Each choice is now spelled out as what to do every time, and the home greeting follows it too. Data: [stage11_preferences.json](stage11_preferences.json).

| Replies that complied | Before | After (two runs) |
| --- | --- | --- |
| Emoji on, reply has one | **4/15** | **29/30** |
| Emoji off, or “not this time”, reply has none | 4/4 | 10/10 |
| Formal tone, polite “您” | 6/8 | 16/16 |
| Custom style | 7/8 | 16/16 |
| Layout: bullets, steps, tables | 6/8 | 16/16 |

- **New conversations:** 6 scenarios scored 22/22 on their first run with the first wording. After switching to the current one, 3 more were written and scored 12/13 on their first run; the miss never addressed the customer at all, so “您” did not appear.
- **The first wording drafted the wrong slip and was dropped.** With the instructions after the customer's message, emoji appeared, but `f2-13` (paying for a cancelled order) got a payment slip for a different order in 18 of 18 runs. Moving them before the message made it right in 18 of 18.
- **Process scenarios with preferences on:** 60 were rerun with emoji, brief and conclusion-first: 59/60, and 66 of 71 replies had emoji. The failure, `f1-24`, is unrelated: over 24 runs each, the old code got it right 10 times and the new code 18, so it is still unstable.
- The other 48 process scenarios, without preferences: 48/48.
- The model still misses an emoji now and then; code does not add one.

## Phase 11: 1,000 products and the home greeting

The catalogue grew from 200 products to 1,000 from real brands, and the home page gained a greeting and picks. Data: [stage11.json](stage11.json).

| Content | Result |
| --- | --- |
| The 35 old questions with the new products | **34/35**. “The cheapest headphones” named the wrong one; it passed after products were ordered by price |
| 20 new product questions, **first run** | **19/20**. “What Dyson products do you sell” named two of four; after brands could be listed in full, 5 brand questions were all complete |
| Home greeting, 12 tuning situations | Every pick passed the checks, nothing contradicted the facts; fit 3.75, tact 4.25 |
| Home greeting, 10 new situations, **first run** | Every pick passed; **1 greeting contradicted the facts, missing the target of none**; fit 3.8, tact 3.9 |
| With and without the profile, same 10, blind | Fit 0.05 higher, **95% interval −0.35 to 0.45, so no proven gain** |
| Timed alone, the same 16 everyday questions | Mean **1.34 s**; the previous version, timed right after, 1.52 s |
| Time until the greeting is ready, real weather and search | Median **2.5 s** over 5 customers (3.2 s with the embedded test store), within the 3 s target; the page does not wait |

- **The judge misses errors.** It passed both wrong answers above; they were found by reading every reply, and the human result is the one recorded.
- **The contradiction:** on 4 January it said Lunar New Year was coming soon. With no festival or weather, the facts used to say nothing and the model guessed. They now say so explicitly, and it passed a recheck. Without weather it may still say “it’s cold” from the season.
- **Some picks still miss.** A cup-holder phone mount for cars went to a cyclist, and heat patches to a customer on a hot day (out-of-season goods are now ruled out). Code checks IDs and reasons; whether a product suits the need is up to the model.
- **What the timing found.** With more products every message rescanned the whole library, averaging 1.89 s at first. Caching the outline by file time and indexing product IDs brought it to 1.34 s.
- **Part of the greeting time is the test setup.** Finding candidates takes about 0.9 s in the embedded store and about 0.2 s with the real Qdrant server. The first greeting after the app starts also waits for the E5 model to load, about 14 s when measured.
- The 16 questions are new, not those of phase 10, so the previous version was rerun on them too.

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

## Run it again

```bash
python eval/run_quality.py --jobs 4 --report /tmp/quality.json
python eval/run_quality.py --jobs 4 --scenarios eval/flow_scenarios.json --report /tmp/flow.json
python eval/run_quality.py --jobs 4 --scenarios eval/broad_scenarios.json --report /tmp/broad.json
python eval/run_quality.py --jobs 4 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json
python eval/run_quality.py --jobs 4 --scenarios eval/preference_scenarios.json --report /tmp/preferences.json
python eval/run_quality.py --memory --report /tmp/memory.json
```

This needs a key, Qdrant and the imported library, and incurs model and search charges.

## Limits

- The scenarios were written for this project and are few; they do not represent real traffic or other models.
- Assertions check operations, orders, actions, sources and database state. They do not prove every sentence faithful or judge tone.
- For web additions, only the figures are checked against the search results, not whether the pages are right.
- Timing depends on network and server load.
- Financial actions change local synthetic records only, and tickets notify nobody. Production payments, multi-instance concurrency and full container deployment were not tested.

## History

These are scores of earlier versions. Standards and scenarios have changed since, so they cannot be compared with the current ones. Raw data and the notes on each failure were removed from the repository; `git show 62c1ec5:eval/results/README.en.md` shows them.

| Phase | First run | Not good enough |
| --- | --- | --- |
| 9 | Two groups of 32 simulated customers, 4.88 both times (old code 4.08 and 4.20) | Existing scenarios 68/79, 44/50 and 24/24: of 17 failures, 7 were real, 8 were rigid assertions and 2 were intended changes |
| 8 | 26 unused scenarios run twice, 52/52 (old code 32/52) | A reader found two more problems the assertions missed; both fixed |
| 7 | 24 new phrasings run twice, 45/48 (old code 36/48) | Three problems; 48/48 after fixes |
| 6 | Three long conversations, 54 turns and 11 selections or confirmations | Passed only after fixes |
| 4 | 22 scenarios, 14/16 and 35/36 | 22/22 and 36/36 after fixes |

**Tried and removed:** a review agent (about 1 s slower, no better score); planning again when documents were insufficient (about 1 s slower, no measurable difference). **Worth keeping:** without specialists, open questions fell to 22/33; without the memory agent, memory scenarios fell to 6/24.
