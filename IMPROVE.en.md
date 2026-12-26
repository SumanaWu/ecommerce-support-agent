# Improvements

English · [中文](IMPROVE.md)

Phase 10 and its follow-up are current. Earlier phases are historical records; files and behavior they mention may have been replaced.

## Phase 10 follow-up: the clerk, return periods and the back office

1. **Return periods are decided by code.** Each order says whether it is inside or past the period, and the orders still inside are listed, so the model no longer compares days.
2. **The clerk.** A small agent that reads only the conversation, alongside the lead, and judges whether the customer wants something done or is asking or describing. If not, no slip is drawn up. Replaying 50 earlier slips, it stopped one unwanted slip and none wrongly. Everyday questions are no slower; after-sales questions average 0.4 s more, because a stopped slip means answering again.
3. **Every misformatted call is caught.** Besides JSON, the `<parameter>` form is recovered; unreadable ones go back to the model instead of showing code to the customer.
4. **Back office page.** The profile now lives here. A live flow, updated every second, shows the current step and who is working; limits show how much the latest turn used, and usage is broken down by agent. It holds measurements only, never the conversation.
5. **Interface.** The home page opens at its title and fits common windows; the sidebar shows gender; the chat title appears after the reply in the timeline; two swapped buttons in the guide are fixed; the chain of steps now stays above each reply, with repeated steps counted together, and survives a refresh; the profile is grouped into basics, lifestyle and shopping with icons; the language switch moved to the top right.
6. **Conversation limit** raised from 2,500 to 10,000 tokens, so 10 rounds almost always fit in full.
7. **Verification.** 180 offline tests pass; the 24 held-out process scenarios scored 24/24 on their first run. Details and costs are in the [verification record](eval/results/README.en.md).

## Phase 10: stricter processes, 100 orders and customer profiles

Results and shortcomings are in the [verification record](eval/results/README.en.md).

1. **Asking is not deciding.** Before a slip is drawn up, the model quotes the words in which the customer decided and code checks that they were said in this conversation. None of the 12 new “only asking” scenarios produced a slip.
2. **Dates, counts and references are computed.** Days since delivery, orders per state and the order in which purchases came up are written into the facts. A full order list is produced by code, not counted by the model.
3. **A more realistic shop.** Five customers and 100 orders in two CSV files, with dates stored as days ago, covering overdue returns, cancellations, every refund stage and repeat purchases. Cancelled orders can no longer be paid.
4. **Customer profiles.** A separate store with 11 aspects, updated by the memory agent from what customers say about themselves, with quotes, editing and undo, and no extra model call.
5. **Personal recommendations.** They weigh the current need, stated preferences, recent purchases and the profile against real specifications. On 30 new questions the gain averages 0.27 points, but the interval includes zero: **the improvement is not proven**.
6. **Misformatted calls are recovered.** When the model writes a slip's arguments into its reply, code turns them into a real call, with the same check of the quote.
7. **Interface.** A customer picker with a one-line profile; the category grid is laid out at the first click and accepts custom entries; long order lists show 8 first and use two lines on phones; pages searched but not cited are listed as “Looked up”.
8. **Evaluation and documents.** Strict on processes, lenient on open questions, with 60 process scenarios and a blind comparison of recommendations. The README is about a quarter shorter.
9. **Verification.** 170 offline tests pass. Round three, first run: 29/30 process scenarios and 4.70 from 20 new simulated customers, with no unauthorized action, leak or false claim of completion. Everyday questions average 1.63 s and after-sales questions 1.96 s; input tokens are about 1.2 times phase 9.

## Phase 9: a flexible team of agents, three kinds of memory and a new look

Before/after results are in the [verification record](eval/results/README.en.md).

1. **A lead agent replaces the fixed plan.** The old code wrote a plan and followed it without being able to change course. The lead now decides at every step whether to answer, search, use the web, ask a specialist or draw up a slip, and does independent things at once. The plan format, dependency and condition syntax, negation lists, ticket keywords, language patterns, preference synonyms and hard-coded categories are gone.
2. **Specialists and tools need one entry.** The researcher, after-sales advisor and shopping advisor share one runner. A new specialist is one entry in `team.py`, a new tool one line in `desk.py`.
3. **Slips are the only way to act.** Payments, refunds and tickets become slips, run only when the button is pressed, and are checked again in the same transaction. The chat stays open meanwhile, and saying “never mind” withdraws a slip. A customer who wants a refund without naming the orders gets a slip to tick instead of a question.
4. **Facts first, usually one call.** Every turn starts with all orders, the documents of what the customer bought and the relevant categories. Without boilerplate the 200 rules are only about 3,100 tokens, so the whole rulebook is in the prompt and cached by the model service. Retrieval used to miss a rule or two and the model searched again: after-sales questions averaged 8.2 seconds and now take about 2. Larger rulebooks fall back to retrieval.
5. **Three kinds of memory.** Short-term (how to answer this time, and habits seen fewer than three times), long-term (preferences in effect) and context (this conversation) are stored and shown separately. The memory agent reads the meaning; code handles counts, dates and conflicts. The preferences page is one settings box plus a memory panel with quotes and progress, editable and reversible. Replies use the interface language unless the customer has chosen one in preferences or in the chat; the app no longer guesses from how they write.
6. **Grouped citations.** Documents behind one sentence share one ①, and each number has its own row below with the original text.
7. **New look.** All colors live in `theme.css`: sage green with mist blue, apricot, butter and pale rose. The finish is paper: a faint grain, layered shadows, sunken fields and buttons with some depth, all from shared variables. Both sides of the chat have portraits, the guide has five interactive modules whose examples can be sent to the chat, and conversations are titled from their last 10 rounds. Keyboard, phone width and reduced motion are supported.
8. **Tried and removed.** A reviewer agent (about one more second per reply, no better scores) and a sample-reply preview in preferences.
9. **Real problems fixed along the way.** History kept only “your slip is ready”, so the model learned to say it without making one; history now shows the actual tool call. One failing tool used to fail the whole turn. The interface returned to Chinese after jumping from the guide to the chat. Ticket numbers could not be looked up.
10. **Verification.** 153 offline tests pass. Two groups of 32 simulated customers scored the new code 4.88 on first run both times, against 4.08 and 4.20 for the old code, with no unauthorized action, leak or false claim of completion. Everyday questions average 1.64 s and after-sales questions 2.05 s. The existing scenarios give 68/79, 44/50 and 24/24; every failure is listed in the verification record of that time (see Git history).

## Phase 8: vague questions and topics outside the documents

Before/after results are in the [verification record](eval/results/README.en.md).

1. **Vague questions are answered directly.** “How much can the desk hold?” no longer triggers a question about the model, and “where are my parcels?” no longer needs an order number. The planner receives the real category list from the library every turn, matches the customer's wording by meaning, and the whole category is searched. The old hard-coded product patterns are gone, so new documents need no code change. A question back to the customer is reviewed once, and offers choices when it is really needed.
2. **The web fills gaps in the documents.** Search comes first, then the model's general knowledge, in a separate paragraph; products the store does not sell get general knowledge with a note. Code adds the source note from what was actually used, and amounts, periods and dates must appear in the search results. Prices, stock, a specific product's parameters, orders and store rules are never filled in this way. Queries with an order number, email address or phone number are not sent. `SUPPORT_DISABLE=web` turns this off.
3. **Conclusion first, no repetition.** Results that code picked out of all orders start with one sentence; one question gets one explanation; a shopping question across categories consults the advisor once, after browsing each category involved.
4. **Example questions.** An empty conversation shows six groups with twelve examples covering orders, documents, the advisor, actions, web additions and memory, built from this customer's orders and the library's categories. They swipe sideways on phones.
5. **No hot reload.** Editing source while the page runs reloaded only some modules, so one request could see two copies of the customer identity and report the customer's own order as missing. Restart after editing code.
6. **Shorter README.** From 720 to about 320 lines, with the repeated setup and reset instructions merged.
7. **Verification.** 318 offline tests pass. On 26 new questions kept out of development, the first run passed 52/52 against 32/52 for the old code. The existing 79 scenarios pass 237/237 (phase 7: 237/237), the 24 with other phrasings 48/48, and the preference labels 64/64.

## Phase 7: agents, interface, preference correction and metrics

Before/after results are in the [verification record](eval/results/README.en.md).

1. **Agent structure.** Added an after-sales and shopping advisor for questions that need looking things up while answering; it has read-only tools and at most four steps. Preference extraction moved out of planning into a memory agent that runs in parallel. When a product name is unclear, code looks it up through the ordered item and then its category. Orders, payments and refunds remain deterministic code. A second planning round for insufficient evidence was tried and removed because comparison runs showed no gain.
2. **Steadier planning.** JSON mode is on, derivable fields are filled by code, and a rejected plan returns with its previous output and the specific error. Payment and refund orders must come from the message or recent orders. Plans that miss a mentioned order or act against “do not” are sent back. One message creates at most one ticket.
3. **Usable when things fail.** A failed plan no longer locks the conversation. If one source fails, the remaining results are still used and the gap is stated; if all fail, the actual cause is shown. Internal exceptions are never displayed. The global lock became a per-customer lock, and each turn has call and time limits.
4. **Fact checks.** Code checks amounts, periods, dates and completion claims, asks for one rewrite, and otherwise marks what could not be confirmed. The model cites short IDs that code restores. Receipts and facts are English in English conversations.
5. **Preference quality and correction.** Synonyms are merged before counting, conflicts follow fixed rules, and manual and automatic settings produce one result. Failed writes are retried in the background, and long-unmentioned observations pause. Preferences can be edited, confirmed, forgotten and undone from the page, chat or API. Code, not the model, states whether something was saved.
6. **Evaluation and metrics.** Duration, tokens and outcome are recorded for every agent, model call, tool and retry, without conversation content. Input budgets cover the whole prompt. 79 scenarios and 64 labeled preferences replace three separate evaluations.
7. **New interface.** Four pages: chat, library, preferences and guide. The library is one scrollable page with instant search and in-place expansion. Orders appear as slips, payments and refunds as receipts that are stamped after confirmation, and progress follows real events. Recent conversations are in the sidebar.
8. **Capability registry.** The planner prompt, validation, scheduling and labels are generated from `src/capabilities.py`. A new read capability needs one entry and one function.
9. **Cleanup.** Removed the old standalone agents, confirmation graph, refund parser, logging config, page modules, three evaluators, about 12 MB of raw reports, outdated images, two payment/refund functions that bypassed confirmation, and 11 unused dependencies.
10. **Verification.** 285 offline tests pass. Real-API scenarios rose from 131/158 to 237/237, with no category below the old code. Median turn time fell from 1.76 s to 1.04 s and median input from 4654 to 2332 tokens. On 24 phrasings the code was not tuned on, the first run passed 45/48 against 36/48 for the old code. Preference labels: 64/64.

## Phase 6: historical changes

1. **Shopping memory.** Brand, category and budget candidates share the existing planning call and quoted evidence. Explicit settings activate immediately; observations need three distinct requests. Active shopping preferences require explicit changes.
2. **Modular interface.** Chat, memory, catalog and guide are separated into presentation modules. Light-theme configuration fixes sidebar contrast under dark system themes. Task summaries reflect actual state without implying a serial order for parallel reads.
3. **Catalog interaction.** Filter/document columns, real catalog categories, pagination, filter clearing and distinct empty-library/no-result states. No product brand/price matching is claimed.
4. **Earlier verification.** Earlier offline regression: 166 passed, including language switching and English payment controls. Three real DeepSeek turns verified budget saving, cross-session recall and one-off budget isolation using temporary data. Desktop empty chat, memory and empty catalog were inspected. Mobile visual checks and the entire 12-turn shopping script remain unverified; newer long-conversation records are below.
5. **Documentation and localization.** README and architecture checked against code; verbose validation, API and internal-field explanations reduced. IMPROVE filename casing standardized. English documentation and Chinese/English UI controls added. UI language does not overwrite stored response-language preferences.

6. **Cross-language knowledge answers.** One Chinese corpus supports both languages. English overviews and optional product articles are handled; planning can split compound questions and produce equivalent Chinese queries. Generated answers follow current instructions, active language preferences, then question language, retaining source text.

7. **Live long conversations and fixes.** Added a three-group real-API runner; 54 turns and 11 interaction submissions passed across all 13 registered capabilities using isolated synthetic databases. Fixed internal repair errors treated as user input, missing refund selection, answer language and complaint-policy routing, citation JSON retry, duplicate tickets on progress questions, invented currencies, empty-evidence synthesis, false-positive claim guards and repeated answers. Habit observations are distinguished from permanent settings. Offline regression: 176 passed. Initial and repeated runs are retained; see [results and limits](eval/results/README.en.md).

## Phase 5: historical changes

1. Response preference extraction was added to the existing planning call, originally with two candidates and four categories. Quotes must occur in the current input; invalid candidates do not invalidate the business plan.
2. Explicit preferences activate directly; repeated same-value observations activate after three distinct requests. Evidence is deduplicated by customer/request/category. No semantic clustering or full profile history was introduced.
3. Revocation preserves state. Completed-request memory failures stay pending for replay without rolling back business actions. Financial flows finish before memory writes.
4. Memory UI shows real candidate progress, evidence, active/revoked counts and recent extraction records; empty states contain no fabricated preferences.
5. Local multilingual E5 Small and Qdrant provide CPU embeddings, filtered retrieval and cached models; DeepSeek remains online for answers.
6. Manifest import supports TXT, Markdown, text PDF and DOCX; uses exclusive import/shared app locks, synchronizes removed files and skips unchanged encoding. No OCR or historical rule isolation.
7. Knowledge search and dependent synthesis were registered in the existing graph. Exact product aliases and upstream order products identify targets. Ordinary retrieval keeps six deduplicated results from twelve candidates within an evidence budget.
8. Citation schema and source-ID checks were added. They do not prove every claim is grounded. Platform policy gaps do not silently fall back to FAQ/web knowledge or alter refund eligibility.
9. Added 200 fictional policies and 200 fictional products, full-text browsing and read/revoke/catalog APIs. No authentication, upload editor or real orders were added.
10. Replaced the old 16 UI examples with five long scenarios totaling 77 turns. Consolidated import/cache/reset guidance and distinguished Qdrant service from the app image.
11. Offline regression: 161 passed. Historical live E5/DeepSeek answers and local Qdrant import/search checks were recorded. Full manual execution, app-image deployment and 100,000-chunk performance were not verified.

## Phase 4: historical changes

1. Structured capability-based plans support owned-order lists, upstream targets, dependencies and conditions; format errors can be repaired three times.
2. UI/API use one persistent graph; independent reads run in parallel and action preparation/execution are serial.
3. Full order details combine order and payment executors. Placed status does not imply unpaid.
4. Payment methods became a shared UI/backend registry with explicit selection before confirmation.
5. Mixed operations bind tasks and inputs separately; only the current action can execute. Cancellation preserves independent work.
6. Conditional tasks resume after confirmed actions; unmet/unknown conditions and failed prerequisites skip dependent work.
7. Grounded explanation and search preserve evidence boundaries; status enums prevent invented planning values.
8. Responses expose actual tasks, agents, inputs and tool traces for inspection.
9. SQLite checkpoints, stable action positions, transactional action results and replay protect recovery. Unfinished reads/model calls may repeat.
10. Fresh-store initialization was simplified without introducing migration, ownership backfill or archive machinery.
11. Offline regression: 141 passed. Historical real-model checks passed 22 scenarios and 36 repeated runs; initial failures were retained. These samples do not guarantee arbitrary language correctness.
12. README, architecture, scenarios and evaluator were synchronized. Legacy Word/images are not current implementation specifications.

## Retained early results

- Phase 1: immediate user-message display, stable request replay and local-only tickets.
- Phase 2: customer/order isolation, independent conversations, owned-order refund selection, shared eligibility checks, manual preferences, 50 displayed turns and six completed context turns.
- Phase 3: shared DeepSeek credentials for model/search, bounded search with sources, and explicit-only human/complaint escalation. Technical errors and ordinary dissatisfaction do not create tickets.
