# Ecommerce Support Assistant

English · [中文](README.md)

A multi-agent customer support app that runs locally. A lead agent talks to the customer and decides at every step what to look up, which specialist to ask and whether to draw up a slip; it can change its mind once it sees the results. A memory agent listens alongside for habits and changes in the customer’s life. There is no fixed plan, and intent is never guessed from keywords.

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
    memory_agent.py     Finds preferences and personal facts in the customer's own words
    title.py            Titles conversations
  customers.py          Customer profiles; shopping habits computed from orders
  slips.py tools.py     Slips and transactions; ownership, amounts, refund eligibility
  preferences.py storage.py    Preference formats; storage of the three kinds of memory
  knowledge.py digest.py web.py    Import and retrieval, removing boilerplate, web search
  verify.py context.py  Checks amounts and periods; history length and citations
  telemetry.py llm.py errors.py    Metrics, model calls and error types
  backend/              Tables, sample orders and sample profiles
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
| **Personal advice** | Recommends from real specifications, weighing this request, stated preferences, recent purchases and the profile, in that order | The profile is not applied when buying for someone else |
| **Specialists** | Researcher, after-sales advisor and shopping advisor, asked by the lead when needed, several at once if useful | Read-only tools, at most three steps; not asked when the facts at hand are enough |
| **Beyond the documents** | Web search or general knowledge when needed, described as not coming from the store | Not a promise by the store |
| **Memory and profile** | Short-term, long-term and context memory, plus a profile that updates from the chat; all visible, editable and reversible | Affects wording and suggestions only, never actions |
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

The import downloads the E5 model, creates vectors and fills the library. **Start the page only after it prints** `{"documents": 400, "products": 200, "status": "ready"}`. Then open `http://localhost:8501`. For how to use it and things to try, see the [guide](docs/usage_and_scenarios.en.md).

**Every start after that** takes two commands in the project folder:

```bash
docker compose up -d qdrant                     # does nothing if it is already running
.venv/bin/python -m streamlit run app.py        # no need to activate the environment
```

Restart the page after editing source code, and import again after changing `knowledge/`.

### 3.1 Sample orders

Five customers and 100 orders (1001–1100), all fictional. Dates are stored as days ago, so unpaid and in-transit orders are always recent.

| Customer | Who they are | Orders | Unpaid | In transit | Can request a refund |
| --- | --- | --- | --- | --- | --- |
| `customer_a` (default) | Office worker, lives alone with a cat, often works from home | 30 | 1003 | 1002, 1007, 1092 | 20 |
| `customer_b` | Student in a dorm with limited power, on a budget | 15 | 1008 | 1010 | 12 |
| `customer_c` | Mother of two, often buys again | 28 | 1099 | 1093 | 23 |
| `customer_d` | Renovation worker, always on site | 17 | 1100 | 1091, 1094 | 12 |
| `customer_e` | Retired teacher, loves plants, buys little | 10 | none | 1095 | 7 |

Orders and profiles live in two CSV files in `src/backend/samples/`; after editing them, reset as described next.

### 3.2 Data files and resetting

A normal restart needs nothing deleted. To return to the initial state, stop the page and API, then delete the matching files in `data/` (with their `-wal`, `-shm` and `-journal` files).

| File | Contents | Can it be deleted? |
| --- | --- | --- |
| `business.sqlite` | Orders, payments, refunds, tickets, conversations and metrics | Yes; back to the 100 sample orders, chats cleared |
| `customers.sqlite` | Profiles and the quote behind each change | Yes; back to the sample profiles |
| `memory.sqlite` | Preferences, short-term memory, changes and titles | Yes; preferences and memory cleared |
| `runs.sqlite` | Progress of requests being handled | Yes; unfinished requests cannot be resumed |
| `knowledge.sqlite`, `qdrant/`, `models/` | Document text, vector index, E5 model | **No**; documents would have to be imported again |

## 4 Configuration

`.env` needs at least `DEEPSEEK_API_KEY`. Everything else has a default:

| Variable | Default and purpose |
| --- | --- |
| `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL` | `https://api.deepseek.com`, `deepseek-flash` |
| `SUPPORT_DATA_DIR` | `data/`; business data, memory, progress, library index and model cache |
| `SUPPORT_AGENT_DB_URL` | Empty; replaces only the business database |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_HISTORY_TOKENS` | `2500`; limit on conversation text sent to the model |
| `SUPPORT_HABIT_DAYS` | `60`; days within which a habit is counted |
| `SUPPORT_DISABLE` | Empty; any of `experts`, `memory`, `web`, `profile`, comma-separated, for comparison or emergencies |

**Export `SUPPORT_DATA_DIR`, `SUPPORT_AGENT_DB_URL` and `SUPPORT_QDRANT_URL` before starting Python.** Editing `.env` alone does not reliably move all data, and import and app must use the same settings. The Compose volume `./data/qdrant` is set separately.

Web search uses the same key through `/v1/tools/search` and is billed separately; other Chat Completions services may not support it. Queries containing a name, order number, email or phone number are not sent.

## 5 How the agents work together

```mermaid
flowchart TD
    U[Customer message] --> G[Facts: all orders, waiting slips, profile and habits, all rules, products found with the original words]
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

- **Facts first, usually one call.** The lead has the orders, all rules and the relevant products before it speaks, so most questions need a single model call.
- **Free to change course.** It thinks at most four times, each time using several tools or specialists at once, and must answer at the last.
- **Slips are the only way to act.** The model can only draw one up, and must quote the words in which the customer decided; code checks the quote first. When the button is pressed, ownership, amount and eligibility are checked again in the same transaction; pressing twice returns the existing result. A refund needs the customer's own paid order with a balance, no existing refund, and a status of placed or delivered.
- **Partial failure.** If the library or web is down, the answer uses the remaining facts and says what is missing. If the model is unavailable, the customer still sees their orders and can retry from the last step, give up, or just send a new message.
- **Limits.** At most 16 model calls per turn and none started after 90 seconds. One customer's requests run in order; different customers do not wait for each other.

## 6 Library

### 6.1 How answers are found

The project ships with 200 fictional policies and 200 products. E5 Small creates vectors locally, Qdrant finds passages, and SQLite keeps full text, catalog and aliases.

- **The whole rulebook is always at hand.** Most of the 200 policies is boilerplate. Code removes it by counting repetition, which leaves about 3,100 tokens at the start of the prompt, cached by the model service. One question often involves several rules, so nothing is missed and no repeated searching is needed. Above 6,000 tokens the rules are searched instead.
- **Products are searched by meaning.** Each message is searched once with the customer's own words, and a match brings the specifications of the whole category, so no model number is needed. The lead looks at other categories only when necessary.
- **Citations:** the model marks document IDs after a sentence, code checks that they exist and groups them into ① and ②. All documents behind one sentence share a number.
- **Not in the documents:** it says so, and may search the web when general knowledge helps, making clear this is not the store's own information. Prices, stock, parcel location and delivery dates are not recorded, so it does not guess them.

### 6.2 Importing your own documents

UTF-8 TXT, Markdown, text PDFs and DOCX are supported. Put the files in one directory with a `manifest.json`; paths are relative to it:

```json
{
  "products": [
    {"id": "MY-001", "name": "My wireless headphones", "model": "MY-H01", "aliases": ["Wireless Headphones"]}
  ],
  "documents": [
    {"id": "MY-DOC-001", "file": "products/headphones.md", "title": "My wireless headphones", "kind": "product", "category": "Headphones", "version": "1", "product_id": "MY-001"}
  ]
}
```

To link a product to orders, register the order's item name as an alias. Stop the page and API, keep Qdrant running, then import and restart:

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

**The manifest describes the whole library, not additions:** documents missing from it are removed from the index. Rules use `"kind": "policy"`.

## 7 Memory and profile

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
- **In recommendations:** code works out recently favored categories, repeat purchases, returns and usual spending from the orders, with recent ones counting more, and hands them to the lead and the shopping advisor with the profile. The name is never sent to the model.

**Reply language:** it follows the interface by default, so “Hey” in the Chinese interface gets a Chinese reply. Choosing a language in preferences, or saying “answer in English” in the chat, changes it from then on and moves the switch in preferences too. “Just this once” applies to the current conversation only.

- **Becoming long-term:** “remember this” or “always do this” takes effect at once. A habit mentioned in passing takes three separate messages with the same meaning, or one click on “Remember now”.
- **Conflicts:** what is said this time wins over long-term settings. A setting the customer stated is never silently replaced by a habit; the page only points it out.
- **Failure never affects the reply.** Missed messages are learned later in the background and counted once.

The last 10 rounds go to the model in full; beyond `SUPPORT_HISTORY_TOKENS` the oldest are dropped first, and earlier rounds keep only the start of what the customer said.

## 8 API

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

## 9 Tests and evaluation

```bash
python -m pytest -q                    # offline, no key needed
python -m scripts.check_ui             # offline walkthrough of the four pages, payment and refund
# Simulated customers: a model plays different people, a stronger model judges
python eval/simulate.py people --count 32 --seed 7 --out /tmp/people.json
python eval/simulate.py run --people /tmp/people.json --report /tmp/result.json --jobs 6
# Fixed scenarios: pick a file with --scenarios; --memory runs only the memory labels
python eval/run_quality.py --jobs 4 --scenarios eval/flow_scenarios.json --report /tmp/flow.json
# Does advice fit the customer? Answered with and without the profile, judged blind
python eval/advice.py --out /tmp/advice.json
```

Commands under `eval/` call the real model and cost money; start Qdrant and import the documents first. Every customer and scenario uses its own temporary database and never touches `data/`.

| Evaluation | What it covers |
| --- | --- |
| `simulate.py` | The main evidence, without model answers; `--code-root` compares two versions of the code |
| `flow_scenarios.json` | 60 process cases on all 100 orders: asking without deciding, overdue returns, cancelled orders, repeat purchases, changes of mind, permissions |
| `advice.py` | 10 shopping questions, with and without the profile |
| `quality_scenarios.json` | 79 groups: references, negation, multiple requests, permissions, money, memory, documents, faults, long chats |
| `broad_scenarios.json`, `unseen_scenarios.json` | 50 vague or off-document questions; 24 rephrased scenarios |
| `memory_cases.json` | 64 labeled preferences |

Processes are judged strictly by code: slips, database and memory. Open questions are judged by meaning when the wording differs. Scores and known issues are in the [verification record](eval/results/README.en.md).

## 10 Deployment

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

The per-customer lock works within one process, so several instances first need a shared database and concurrency control; PostgreSQL is not supported yet.

## 11 Known gaps and next steps

- **Identity and money:** add login; real payments need provider idempotency keys, callback verification and reconciliation.
- **Retrieval:** policies repeat long passages, so their vectors are similar; try embedding only titles and rules first.
- **Evaluation:** both the customers and the judge are models, not real traffic; human review is still needed.
- **Web content:** only search summaries are used, not full pages.
- **Deployment:** the full container flow, native Windows and several instances are unverified.
