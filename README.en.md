# Ecommerce Support Assistant

English · [中文](README.md)

A multi-agent customer support app that runs locally. A lead agent talks to the customer and decides at every step what to look up, which specialist to ask and whether to draw up a slip; it can change its mind once it sees the results. A memory agent listens alongside for lasting habits. There is no fixed plan, and intent is never guessed from keywords.

Payments, refunds and support tickets are first drawn up as a slip and **run only after the customer presses its button**. Amounts, eligibility and ownership are decided by code and the database, not by the model.

The model is DeepSeek (`deepseek-flash` by default). Customers write in Chinese or English, and so are the documents.

**All customers, orders, payments and refunds are local samples. No real money or notifications are sent.**

## 1 Files and extension

```text
app.py / api.py         Streamlit and FastAPI entry points, both using SupportService
ui/
  theme.css             Every color in the app is defined here
  style.css cards.py    Waybills, slips, bubbles: styles and content
  pages/                Chat, preferences, library, guide
  components/           HTML/JS components for library, preferences and guide
  i18n.py               Interface text in both languages
src/
  service.py            Deduplication, per-customer locks, button decisions, learning, titles
  orchestrator.py       Graph: read facts → think ⇄ act in parallel → check → finish
  agents/
    lead.py             Lead agent: its role and the facts sent with each message
    team.py             The list of specialists; add one here
    desk.py             The tool registry; add one here
    runner.py           How every agent runs
    memory_agent.py     Finds preferences in the customer's own words
    title.py            Titles conversations
  slips.py tools.py     Slips and transactions; ownership, amounts, refund eligibility
  preferences.py storage.py    Preference formats; storage of the three kinds of memory
  knowledge.py digest.py web.py    Import and retrieval, removing boilerplate, web search
  verify.py context.py  Checks amounts and periods; history length and citations
  telemetry.py llm.py errors.py    Metrics, model calls and error types
  backend/              Tables and sample orders
tests/ eval/ scripts/   Offline tests, real-model evaluation, import and page walkthrough
knowledge/              Manifest, 200 policies and 200 products
```

**To add a specialist,** add one entry to `EXPERTS` in `src/agents/team.py`: role, tools and when to ask. **To add a tool,** write its argument class and function in `src/agents/desk.py` and register one line. The lead agent's instructions, progress and interface names pick it up automatically.

Long-term rules for coding agents are in [AGENTS.md](AGENTS.md). See the [deep dive](docs/Ecommerce_Agent_Deep_Dive.en.docx) for implementation details, [improvements](IMPROVE.en.md) for past changes, and `LICENSE` and `NOTICE.md` for licensing.

## 2 What it does

| Capability | Current behavior | Limits |
| --- | --- | --- |
| **Everyday wording** | Vague requests, changes of mind, typos, several requests at once and mixed Chinese and English are read against the whole conversation and the orders | A model judges, and can be wrong; the worst case is a slip that never takes effect |
| **Lookups and actions** | Every turn starts by reading all of the customer's orders. Payments, refunds and tickets become slips; the chat stays open while one waits, and it can be withdrawn by saying so | Typing “confirm” never executes anything |
| **Rules and products** | The deduplicated rules are always at hand; products use local E5 embeddings and Qdrant. All sources behind one sentence share one ①, listed on one row below with the original text | No OCR, hybrid search or reranking; the documents have no prices or stock |
| **Specialists** | Researcher, after-sales advisor and shopping advisor, asked by the lead when needed, several at once if useful | Read-only tools, at most three steps; not asked when the facts at hand are enough |
| **Beyond the documents** | Web search or general knowledge when needed, described as not coming from the store | Not a promise by the store |
| **Memory** | Short-term, long-term and context memory, all visible, editable and reversible | Affects wording and suggestions only, never actions |
| **Checks** | Amounts, periods and dates missing from the evidence are sent back for one rewrite | Does not prove every sentence |
| **Metrics** | Duration, tokens and outcome for every agent, model call and tool | No conversation content; no external monitoring |

Orders, conversations and preferences are kept apart per customer, but the customer ID can be switched freely: **there is no login**. Do not use this project for real customers' orders.

## 3 Quick start

You need Python 3.11, Docker and a DeepSeek API key, on macOS or Linux. On Windows use WSL2 (not fully verified).

**First-time setup:**

```bash
cp .env.example .env          # add DEEPSEEK_API_KEY; edit an existing .env instead of overwriting it
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
docker compose up -d qdrant
python -m scripts.ingest_knowledge --root ./knowledge
python -m streamlit run app.py
```

The import downloads the E5 model, creates vectors and fills the library. **Start the page only after it prints** `{"documents": 400, "products": 200, "status": "ready"}`. Then open `http://localhost:8501`; the default customer is `customer_a`.

With uv, use `uv venv --python 3.11` and `uv pip install --python .venv/bin/python -r requirements.txt` for the environment and install steps.

**Every start after that** takes two commands in the project folder:

```bash
docker compose up -d qdrant                     # does nothing if it is already running
.venv/bin/python -m streamlit run app.py        # no need to activate the environment
```

After editing source code, press `Ctrl+C` and run the second command again. After updating the code, reinstall dependencies if `requirements.txt` changed, and import again if `knowledge/` changed.

### 3.1 Sample orders

Five customers and 100 orders (1001–1100), all fictional. Dates are stored as days ago, so unpaid and in-transit orders are always recent.

| Customer | Who they are | Orders | Unpaid | In transit | Can request a refund |
| --- | --- | --- | --- | --- | --- |
| `customer_a` (default) | Office worker, lives alone with a cat, often works from home | 30 | 1003 | 1002, 1007, 1092 | 20 |
| `customer_b` | Student in a dorm with limited power, on a budget | 15 | 1008 | 1010 | 12 |
| `customer_c` | Mother of two, often buys again | 28 | 1099 | 1093 | 23 |
| `customer_d` | Renovation worker, always on site | 17 | 1100 | 1091, 1094 | 12 |
| `customer_e` | Retired teacher, loves plants, buys little | 10 | none | 1095 | 7 |

To change the samples, edit the two CSV files in `src/backend/samples/`, then reset as described next.

### 3.2 Resetting data

A normal restart needs **nothing deleted**: restarting or opening a new conversation does not reset orders. Only to return to the initial state, stop the page and API, then delete from `data/` as follows.

**Safe to delete: recreated on start**

| File | Contents | After deleting |
| --- | --- | --- |
| `business.sqlite` | Orders, payments, refunds, tickets and chats | Back to the 100 sample orders, chats cleared |
| `customers.sqlite` | Profiles of the five customers and their changes | Back to the sample profiles |
| `memory.sqlite` | The three kinds of memory and conversation titles | Preferences and memory cleared |
| `runs.sqlite` | Progress of unfinished requests | Unfinished requests cannot be resumed |

For a completely fresh start delete all four, with their `-wal`, `-shm` and `-journal` files.

**Do not delete: needs another import or model download**

| Item | Contents | If deleted by mistake |
| --- | --- | --- |
| `knowledge.sqlite` | Full text and catalog of the documents | Import the documents again |
| `qdrant/` | Vector index of the documents | Start Qdrant, then import again |
| `models/` | The E5 retrieval model | Import again; the model is downloaded automatically |

`knowledge.lock` is an empty lock file that keeps the page from reading during an import; leave it alone. The source files in `knowledge/` are outside `data/` and are not affected.

**Upgrading from the ten-order version:** orders gained new columns, so the page says the sample data format has changed. Stop the page, run `rm -f data/business.sqlite*` and start again. Chats are cleared; preferences and the library are not affected.

**Left over from older versions:** `checkpoints.sqlite` was replaced by `runs.sqlite`. Delete it once the old page is stopped; new installations do not have it.

## 4 Try it

An empty conversation shows examples grouped by ability; one click sends them. The Guide page has demonstrations and check-off scripts, and can send any line to the chat. To go in order, use `customer_a` on fresh data:

| Message | What to look for |
| --- | --- |
| How much weight can the desk hold? | Answers directly with a source, without asking for a model |
| Where are all my parcels? | No order number needed; several orders become one list |
| My headphones only play on one side, what now? | Self-checks first, then the refund option; no slip without asking |
| I want to return a few things | A slip with checkboxes, newest first |
| First, who pays return shipping? | You can keep chatting while the slip waits |
| Never mind, no refund | The slip is withdrawn and nothing was submitted |
| Pay for 1003, then check if I can return it | Choose a method and press the button; it then answers the second half |
| From now on give the conclusion first, keep it short | Two entries appear in My preferences, editable and reversible |
| Switch to `customer_b` and ask about 1001 | Other customers' orders are not visible |

Longer scripts are in the [guide](docs/usage_and_scenarios.en.md).

## 5 Configuration

`.env` needs at least `DEEPSEEK_API_KEY`. Everything else has a default:

| Variable | Default and purpose |
| --- | --- |
| `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL` | `https://api.deepseek.com`, `deepseek-flash` |
| `SUPPORT_DATA_DIR` | `data/`; business data, memory, progress, library index and model cache |
| `SUPPORT_AGENT_DB_URL` | Empty; replaces only the business database |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_HISTORY_TOKENS` | `2500`; limit on conversation text sent to the model |
| `SUPPORT_HABIT_DAYS` | `60`; days within which a habit is counted |
| `SUPPORT_DISABLE` | Empty; any of `experts`, `memory`, `web`, comma-separated, for comparison or emergencies |

**Export `SUPPORT_DATA_DIR`, `SUPPORT_AGENT_DB_URL` and `SUPPORT_QDRANT_URL` before starting Python.** Editing `.env` alone does not reliably move all data, and import and app must use the same settings. The Compose volume `./data/qdrant` is set separately.

Web search uses the same key through `/v1/tools/search` and is billed separately; other Chat Completions services may not support it. Queries containing an order number, email or phone number are not sent.

## 6 How the agents work together

```mermaid
flowchart TD
    U[Customer message] --> G[Facts: all orders, waiting slips, all rules, products found with the original words]
    U -.at the same time.-> M[Memory agent]
    G --> L[Lead agent]
    L <-->|in parallel, repeatedly| T[Tools: search, browse, web, draft slip, withdraw slip]
    L <-->|on demand, several at once| E[Specialists: researcher, after-sales, shopping]
    E <--> T
    L --> C{Are amounts, periods and dates in the evidence?}
    C -->|no, rewrite once| L
    C -->|yes| O[Reply: text, waybills, slips, sources]
    O --> B[Customer presses a button]
    B -->|checked again in the transaction| D[(Business database)]
    B -->|something left to do| L
    O -.afterwards.-> N[Conversation title updated in the background]
```

| Role | When it runs | Job |
| --- | --- | --- |
| Lead agent | Every turn | Understands the customer, decides what to do, writes every sentence |
| Researcher, after-sales advisor, shopping advisor | When the lead finds the facts at hand insufficient | Look further on their own and report to the lead |
| Memory agent | Every turn, alongside the lead | Finds preferences in the message; counts and rules decide what takes effect |
| Titles | After the reply, in the background | One line from the last 10 rounds; the customer never waits for it |
| Code | Always | Ownership, amounts, eligibility, deduplication, transactions, number checks |

- **Facts first, usually one call.** The lead has the orders, all rules and the relevant products before it speaks, so most questions need a single model call.
- **Free to change course.** It thinks at most four times, each time using several tools or specialists at once, and must answer at the last.
- **Slips are the only way to act.** The model can only draw one up. When the button is pressed, ownership, amount and eligibility are checked again in the same transaction; pressing twice returns the existing result. A refund needs the customer's own paid order with a balance, no existing refund, and a status of placed or delivered.
- **Partial failure.** If the library or web is down, the answer uses the remaining facts and says what is missing. If the model is unavailable, the customer still sees their orders and can retry from the last step, give up, or just send a new message.
- **Limits.** At most 16 model calls per turn and none started after 90 seconds. One customer's requests run in order; different customers do not wait for each other.

## 7 Library

### 7.1 How answers are found

The project ships with 200 fictional policies and 200 products. E5 Small creates vectors locally, Qdrant finds passages, and SQLite keeps full text, catalog and aliases.

- **The whole rulebook is always at hand.** Most of the 200 policies is boilerplate. Code removes it by counting repetition, which leaves about 3,100 tokens at the start of the prompt, cached by the model service. One question often involves several rules, so nothing is missed and no repeated searching is needed. Above 6,000 tokens the rules are searched instead.
- **Products are searched by meaning.** Each message is searched once with the customer's own words, and a match brings the specifications of the whole category, so no model number is needed. The lead looks at other categories only when necessary.
- **Citations:** the model marks document IDs after a sentence, code checks that they exist and groups them into ① and ②. All documents behind one sentence share a number.
- **Languages:** both languages use the same documents; cross-language search can still miss things.

### 7.2 Beyond the documents

If the documents do not say, the assistant says so. When general knowledge helps, it can search the web or explain common practice, and makes clear that this is not the store's own information. Prices, stock, parcel location and delivery dates are not recorded, so it does not guess them.

### 7.3 Importing your own documents

UTF-8 TXT, Markdown, text PDFs and DOCX are supported. Put the files in one directory with a `manifest.json`; paths are relative to it:

```json
{
  "products": [
    {"id": "MY-001", "name": "My wireless headphones", "model": "MY-H01", "aliases": ["Wireless Headphones"]}
  ],
  "documents": [
    {"id": "MY-POL-001", "file": "policies/returns.md", "title": "Return periods and exceptions", "kind": "policy", "category": "Returns", "version": "1"},
    {"id": "MY-DOC-001", "file": "products/headphones.md", "title": "My wireless headphones", "kind": "product", "category": "Headphones", "version": "1", "product_id": "MY-001"}
  ]
}
```

To link a product to orders, register the order's item name as an alias. Stop the page and API, keep Qdrant running, then import and restart:

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

**The manifest describes the whole library, not additions:** documents missing from it are removed from the index, while the files stay. Import again after editing; unchanged files are not re-encoded. If writing the index fails, search stops until a later import succeeds. Matching passages are sent to DeepSeek to compose the answer.

## 8 Preferences and memory

| Memory | What it is | How long it lasts |
| --- | --- | --- |
| **Short-term** | How the customer explicitly wants to be answered this time, plus habits seen fewer than three times | The former for this conversation; the latter counted within 60 days |
| **Long-term** | Preferences in effect for every reply | Until changed or forgotten |
| **Context** | Orders, completed actions and messages in this conversation | This conversation; can be cleared with one click |
| **Profile** | What kind of person the customer is, used only when recommending products | Kept and updated from the chat; can be edited and undone |

It can remember level of detail, reply language, emoji, layout, tone, favorite categories, usual brands, shopping budget, contact preference and a custom style of up to 150 characters.

**The profile** covers 11 aspects: gender, age, region, occupation, household, home, interests, daily life, spending, what they look for and how they decide.

- **Updated from the chat:** when a customer says “I moved to Shanghai”, the memory agent quotes it and updates that aspect, keeping whatever still holds. The reply shows what changed.
- **Only what customers say about themselves:** temporary plans, hypotheticals, purchases for others and guesses from past orders are not recorded. Neither are phone numbers, addresses, ID documents, income, health or beliefs.
- **Stored separately** in `customers.sqlite`; the name is never sent to the model. What they bought recently, how often and how much is computed from orders, not stored again.

**Reply language:** it follows the interface by default, so “Hey” in the Chinese interface gets a Chinese reply. Choosing a language in preferences, or saying “answer in English” in the chat, changes it from then on and moves the switch in preferences too. “Just this once” applies to the current conversation only.

- **Becoming long-term:** “remember this” or “always do this” takes effect at once. A habit mentioned in passing takes three separate messages with the same meaning, or one click on “Remember now”.
- **The model reads meaning, code applies the rules.** The memory agent decides which item and what it means, and must quote the customer. Counting, dates and conflicts are handled by code.
- **Conflicts:** what is said this time wins over long-term settings. A setting the customer stated is never silently replaced by a habit; the page only points it out.
- **Not remembered:** wishes on behalf of others, descriptions of products, passing moods and requests to do something.
- **Failure never affects the reply.** Missed messages are learned later in the background and counted once.

My preferences shows settings on top (switches, choices, a budget slider, custom style), applied immediately, and the memory panel below with quotes, progress and recent changes, all editable and reversible.

The last 10 rounds go to the model in full; beyond `SUPPORT_HISTORY_TOKENS` the oldest are dropped first, and earlier rounds keep only the start of what the customer said.

| File | Contents |
| --- | --- |
| `business.sqlite` | Orders, payments, refunds, tickets, conversations, slips and metrics |
| `memory.sqlite` | Long-term settings, short-term memory, changes, learning queue, titles |
| `customers.sqlite` | Profiles and the quote behind each change |
| `runs.sqlite` | Progress of requests being handled, deleted when done |
| `knowledge.sqlite` | Full text, product aliases and index state; vectors are in `qdrant/` |

## 9 API

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
curl -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' \
  -d '{"user_id":"customer_a","session_id":"case_api","request_id":"query_001","message":"Where is order 1002?"}'
```

Request models are at `/docs`.

| Endpoint | Purpose |
| --- | --- |
| `POST /chat`, `GET /requests/{id}` | Send a message; read a request |
| `POST /requests/{id}/retry` | Continue a failed request from its last step |
| `POST /slips/{id}/decide` | Confirm or cancel a slip, same as the button |
| `GET /users/{user}/sessions` | Recent conversations with titles |
| `GET /users/{user}/memory`, `PUT` and `DELETE /…/{key}` | Read all memory; set or forget one long-term item |
| `POST` and `DELETE /users/{user}/notes/{id}…` | Move a short-term item to long-term (`/keep`) or delete it |
| `POST /users/{user}/events/{id}/undo` | Undo a change |
| `GET /requests/{id}/metrics`, `GET /metrics/summary` | Metrics for one request or overall |
| `GET /knowledge/documents`, `/{document_id}` | Browse documents and full text |

- Use a new `request_id` for each message and the same one to retry; deduplication is per customer and request. Messages are limited to 2000 characters.
- In `decide`, payments need `method` and refund choices need `order_ids`.
- Invalid bodies return 422, reused IDs 409, invalid content 400. When the model is unavailable the response is still 200 with `status` `failed` and `retryable` true. Business refusals also return 200; check the slip's `status` and `result`.

## 10 Tests and evaluation

```bash
python -m pytest -q                    # offline, no key needed
python -m scripts.check_ui             # offline walkthrough of the four pages, payment and refund
# Simulated customers: a model plays different people, a stronger model judges
python eval/simulate.py people --count 32 --seed 7 --out /tmp/people.json
python eval/simulate.py run --people /tmp/people.json --report /tmp/result.json --jobs 6
# Fixed scenarios, used only as an alarm
python eval/run_quality.py --jobs 4 --report /tmp/quality.json
python eval/run_quality.py --jobs 4 --scenarios eval/broad_scenarios.json --report /tmp/broad.json
python eval/run_quality.py --jobs 4 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json
python eval/run_quality.py --memory --report /tmp/memory.json
```

Commands under `eval/` call the real model and cost money; start Qdrant and import the documents first. Every customer and scenario uses its own temporary database and never touches `data/`.

| Evaluation | What it covers |
| --- | --- |
| `simulate.py` | The main evidence. No model answers; `--code-root` lets the same customers talk to two versions of the code |
| `quality_scenarios.json` | 79 groups: references, negation, multiple requests, permissions, money, memory, documents, faults, long chats |
| `broad_scenarios.json`, `unseen_scenarios.json` | 50 vague or off-document questions; 24 rephrased scenarios |
| `memory_cases.json` | 64 labeled preferences |

Scenarios check only what the customer sees and the database, not which tools were used. Scores and known issues are in the [verification record](eval/results/README.en.md).

## 11 Deployment

The current code suits local or controlled demos. A public service also needs login, HTTPS, backups and a logging policy.

`compose.yaml` starts only Qdrant. The `Dockerfile` builds only the application; it neither starts Qdrant nor imports documents. An application container must share the initialized data directory and reach Qdrant over the Docker network (the complete container flow has not been verified):

```bash
docker build -t ecommerce-support-agent .
docker run --rm --network ecommerce-support-agent_default \
  -p 127.0.0.1:8501:8501 --env-file .env \
  -e SUPPORT_DATA_DIR=/app/data -e SUPPORT_AGENT_DB_URL= \
  -e SUPPORT_QDRANT_URL=http://qdrant:6333 \
  -v "$PWD/data:/app/data" ecommerce-support-agent
```

Hosted platforms need long-running Python and a persistent volume. The per-customer lock works within one process, so several instances first need a shared database and concurrency control; PostgreSQL is not supported yet. Vercel cannot run Streamlit directly.

## 12 Known gaps and next steps

- **Identity and money:** add login; real payments need provider idempotency keys, callback verification and reconciliation.
- **Retrieval:** policies share long repeated passages, so their vectors are very similar. Try embedding only titles and rules before hybrid search or reranking.
- **Memory:** recognizing preferences and matching synonyms depends on the model. Data retention needs a separate scope.
- **Evaluation:** both the customers and the judge are models, not real traffic; tone still needs human review.
- **Web content:** only search summaries are used; pages are not read in full, and the authority of a source is not guaranteed.
- **Deployment:** the full container flow, native Windows and several instances are unverified.

## 13 Troubleshooting

| Symptom | What to do |
| --- | --- |
| Import errors for dependencies | Run `python -c "import sys; print(sys.executable)"` and check that it is this `.venv` |
| The library is not imported | Stop the app, start Qdrant and import again |
| The import asks you to stop the app first | The app holds a file lock; stop the page and API, do not delete the lock file |
| Documents changed but answers did not | Import again, and check that both use the same data directory |
| `.env` changed but data stays in the old directory | Export data settings before Python starts; see section 5 |
| Model or web search errors | Check the key, balance, model name and network |
| “Try again” and “Dismiss” appear | The message was not finished; retrying continues from the last step, or simply send a new message |
| A paid order is still `placed` | Order progress and payment are separate; `placed` means not yet shipped |
| A habit stays in short-term memory | Press “Remember now”, or say “please remember …” |
| Errors or wrong colors after editing source code | Restart the page; a running process does not load new code |
| SQLite locked | Run a single instance |
| Qdrant version warning | Client 1.20.0 and server 1.16.2 differ; local reads and writes work, alignment is pending |
