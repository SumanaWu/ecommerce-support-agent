# Improvements

English · [中文](IMPROVE.md)

How the current architecture came about: each entry gives what the app does now, then what it replaced and why. The phase is in brackets.

## Agents working together

- **Called only when needed.** The clerk is asked only when the lead is about to prepare a slip, and judges while it is being written; titles are written after the first two turns and every fourth; “Show others” on the home page uses the spare picks first. Every turn used to make four calls. Twelve everyday sentences, each in a new chat, went from 49 calls to 33 at the same speed. (12)
- **Stable parts go first.** The order list and the sheets of owned products sit ahead of the chat history so the model service can cache them; on the same twelve sentences, input not served from cache went from 170k to 63k tokens at the same speed. (12)
- **The lead decides at every step.** Answer, look something up, search the web, ask a specialist or draw up a slip, and change course after seeing a result. It replaced a fixed plan that could not change midway, along with the word lists and regular expressions that guessed intent. (9)
- **Specialists and tools are registered in one place.** The researcher, after-sales advisor and shopping advisor share one runner and have read-only tools. (7, 9)
- **Facts first, usually one call.** All orders, the relevant products and the whole deduplicated rulebook are there before the first word. Retrieval used to miss a rule or two and search again; after-sales questions went from 8.2 s on average early in the rewrite to about 2 s. (9)
- **Dates, counts and return periods are computed by code.** Days since delivery, orders still inside the period, how many are in each state and which orders came up are written into the facts, so the model does not count. (10)
- **Misformatted tool calls are caught.** When the model writes arguments into its reply, code restores the real call with the same checks. (10)
- **Guesses the next line.** The lead guesses what the customer will say next along with its reply and shows it in the message box; Tab puts it in, with no extra model call. It used to offer buttons under the reply, and only when there was an obvious next step. (12)
- **Partial failure still gets an answer.** If one source is down the remaining facts are used; if the model is unavailable the customer can retry, give up or send something new. Locks are per customer, and each turn has call and time limits. (7)

## Actions and safety

- **Slips are the only way to act.** Payments, refunds and tickets start as a slip and run only when its button is pressed, with ownership, amount and eligibility checked again in the same transaction; pressing twice counts once. The chat stays open meanwhile, and a slip can be withdrawn. (4, 9)
- **Asking is not acting.** A slip needs two checks: the model quotes the words in which the customer decided, which code verifies, and the clerk judges separately whether they really want it done. Replaying the 50 slips drawn up before it, the clerk stopped one unwanted slip and none wrongly. (10, 12)
- **A cancelled order cannot be paid.** For an order not shipped yet, the button cancels it and refunds; within seven days of delivery, with no special product requirement, it refunds at once; late or need-to-check orders are only recorded and wait for a review reply. Unshipped orders used to wait for review too. (10, 12)
- **Fixed after reading through the code.** An order number could block a web search (“1080p” read as an order), the home page asked to pay a cancelled order, broken tool arguments from the model left an empty reply, a follow-up was lost after clicking a button, and one orphaned job stalled the whole catch-up queue. (12)

## Documents and answers

- **Local retrieval.** 200 rules and 1,000 products, encoded by E5 on this machine and searched in Qdrant; one manifest describes the whole library. Products used to be 40 categories of five similar made-up versions; now there are 200 categories of real brands, five distinct products each, with list prices and stock states. (5, 11)
- **Categories first, then products.** Each category has a line on when it is useful, so nothing has to be named; products are ordered by price, and asking about a brand lists all of it. (11)
- **Vague questions get answers.** No model number is needed to find a whole category, and categories are read from the library rather than hard-coded. (8)
- **The web fills gaps,** described as not the store's own information. Names, order numbers, emails and phone numbers never enter a query. (8, 10)
- **Grouped citations.** All documents behind one sentence share one ①, with IDs checked by code; amounts, periods and dates without evidence are rewritten once. (7, 9)

## Memory and profile

- **Three kinds of memory, stored apart.** Short-term, long-term and context. The memory agent judges meaning; code handles counts, time and conflicts. All can be viewed, edited and undone. (5, 7, 9)
- **Replies follow the interface language** unless the customer has chosen another; it is never guessed from what they write. (9)
- **Customer profile.** 11 aspects, updated from what customers say about themselves and used only for recommendations. On 30 new questions it averaged 0.27 points higher, but the interval crosses 0, so **the gain is not proven**; the repository owner chose to keep it. (10)

## Home greeting and picks

- **The assistant speaks first.** It writes a greeting from the time, weather, festivals, orders and past messages and suggests three products, in the background so the page never waits. The home page used to show only fixed example questions. (11)
- **Search, then choose.** Each fact is searched once for candidates, the model sees a few dozen products, and code checks each pick's ID, reason and category. The first idea, putting the whole catalogue in the prompt, does not scale. (11)
- **The belt celebrates.** Each interface language follows its own calendar: 18 festival looks and 4 kinds of weather, starting a few days early. (11)

## Interface and metrics

- **Five pages.** Chat, preferences, library, guide and back office share one set of colors and textures; orders are waybills, actions are receipts. (7, 9, 10)
- **A visible process.** The chain of steps stays above each reply, and the process view lists the time of each step. The back office shows the live flow, the limits and usage by agent: measurements only, never the conversation. (7, 10)
- **Details.** The home page fits one screen, the sidebar picks a customer and shows a line about them, and the language switch is at the top right. (10)
- **Close and rename.** Opened lists, documents and earlier turns can be closed again; refundable orders can all be ticked, or only the instant ones; past chats can be renamed; hovering a pick shows what it is based on. (12)
- **Diagrams.** The flow, call counts, refund routes, recommendations and memory are drawn as paper-style figures instead of text diagrams. (12)

## Evaluation

- **Strict on processes, lenient on open questions.** Code judges slips, the database and access; open questions are judged by meaning. Only the first run counts for scenarios not used in debugging. (9, 10)
- **Latest scores.** 106/108 process scenarios (the two misses expected the old rule), 14/14 preference, 8/8 refund routes; 12 new scenarios scored 7/12 on their first run, all five misses being wrong expected values in the questions; 250 offline tests pass. Home picks are still sometimes a poor fit. See the [verification record](eval/results/README.en.md). (12)

## Tried and removed

| What | Why |
| --- | --- |
| A review agent checking drafts | About 1 s slower each time, no better score |
| Planning again when documents were insufficient | About 1 s slower, no measurable difference |
| A separate check after a slip was drawn up | Stopped one legitimate change of mind and was slower; it now runs alongside the lead |
| Sample reply preview in preferences | No measurable benefit |
| Clerk and title on every turn | Most turns had no use for them |
| Hot reloading of source code | Editing while running could read two versions of the customer's identity |
| Six cards on the home page | Too crowded; now six plain lines without backgrounds, borders or rules |

## Phases at a glance

| Phase | Main content |
| --- | --- |
| 1–3 | Deduplicated messages, order ownership, refund eligibility per order, web search, local tickets |
| 4 | One graph; button confirmation for payments and refunds; resuming from the last step |
| 5 | Local library with citations; reply preferences learned from the customer's words |
| 6 | Shopping preferences; interface and document answers in both languages |
| 7 | Specialists and a separate memory agent; number checks; metrics; rebuilt interface |
| 8 | Vague questions answered directly; the web beyond the documents |
| 9 | The lead replaces the fixed plan; three kinds of memory; a new look |
| 10 | 100 orders and customer profiles; the clerk and return periods; back office |
| 11 | Home greeting and picks; 1,000 real-brand products; festivals for each language |
| 12 | Calls on demand and caching; unshipped orders refunded at once; reliability fixes; closing and renaming; diagrams |

Earlier entries in full: `git show 68ea236:IMPROVE.en.md`.
