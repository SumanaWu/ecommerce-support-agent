# Ecommerce Support Assistant

English · [中文](README.md)

A multi-agent customer support app that runs locally. A lead agent talks to the customer and decides at every step what to look up, which specialist to ask and whether to draw up a slip, with no fixed plan or keyword matching; a memory agent listens for habits and changes in the customer’s life. Payments, refunds and tickets start as a slip and **run only after the customer presses its button**; code decides amounts, eligibility and ownership. The model is DeepSeek (`deepseek-flash` by default); questions and documents can be in Chinese or English.

> All customers, orders, payments and refunds are local samples. No real money or notifications are sent.

## 1 Files and extension

```text
app.py / api.py         Streamlit and FastAPI entry points, both using SupportService
ui/
  theme.css             Every color in the app is defined here
  style.css cards.py    Waybills, slips, bubbles: styles and content
  pages/                Chat, preferences, library, guide, back office
  components/           HTML/JS components for library, preferences, guide and back office
  progress.py           The chain of steps: grows while working, stays above the reply
  citations.py art.py   Citation numbers and sources; hand-drawn icons and the conveyor belt
  i18n.py               Interface text in both languages
src/
  service.py            Deduplication, per-customer locks, button decisions, learning, titles
  orchestrator.py       Graph: read facts → think (the clerk listens alongside) ⇄ act in parallel → check → finish
  agents/
    lead.py             Lead agent: its role and the facts sent with each message
    clerk.py            Clerk: reads only the chat and judges whether the customer wants it done
    team.py             The list of specialists; add one here
    desk.py             The tool registry; add one here
    runner.py           How every agent runs
    memory_agent.py     Finds preferences and personal facts in the customer's own words
    title.py            Titles conversations
  customers.py          Customer profiles; shopping habits computed from orders
  slips.py tools.py     Slips and transactions; ownership, amounts, refund eligibility, return period
  preferences.py storage.py    Preference formats; storage of the three kinds of memory
  knowledge.py digest.py web.py    Import and retrieval, removing boilerplate, web search
  verify.py context.py  Checks amounts and periods; history length and citations
  telemetry.py llm.py errors.py    Metrics, model calls and error types
  backend/              Tables; samples/ holds the sample orders and profiles as two CSV files
knowledge/              Manifest, 200 policies and 200 products
tests/ eval/ scripts/   Offline tests; real-model evaluation and scores; import and page walkthrough
docs/                   User guide and deep dive
```

**To extend it:** add a specialist to `EXPERTS` in `src/agents/team.py`; add a tool by writing its argument class and function in `src/agents/desk.py` and registering one line. The lead agent's instructions, progress and interface names pick it up automatically.

More: [rules for coding agents](AGENTS.md), [deep dive](docs/Ecommerce_Agent_Deep_Dive.en.docx), [past changes](IMPROVE.en.md); licensing is in `LICENSE` and `NOTICE.md`.

## 2 What it does

| Capability | Current behavior | Limits |
| --- | --- | --- |
| **Everyday wording** | Vague requests, changes of mind, typos, several requests at once and mixed languages are read against the whole conversation and the orders | Can be wrong; the worst case is a slip that never takes effect |
| **Lookups and actions** | Every turn starts by reading all of the customer's orders. Payments, refunds and tickets become slips; the chat stays open and a slip can be withdrawn | Typing “confirm” never executes anything |
| **Rules and products** | The deduplicated rules are always at hand; products use local E5 and Qdrant. Sentences carry ①, with the original text one click away below | No OCR, hybrid search or reranking; no prices or stock in the documents |
| **Personal advice** | Recommends from real specifications, weighing this request, stated preferences, recent purchases and the profile, in that order | The profile is not applied when buying for someone else |
| **Specialists** | Researcher, after-sales advisor and shopping advisor, asked by the lead when needed, several at once if useful | Read-only tools, at most three steps |
| **Beyond the documents** | Web search or general knowledge when needed, described as not coming from the store | Not a promise by the store |
| **Memory and profile** | Three kinds of memory plus a profile that updates from the chat; all visible, editable and reversible | Affects wording and suggestions only |
| **Checks** | Amounts, periods and dates missing from the evidence are sent back for one rewrite | Does not prove every sentence |
| **Metrics** | Duration, tokens and outcome of every step; the back office page shows the current step and limits live | No conversation content; no external monitoring |

Customers' data is kept apart, but the customer ID can be switched freely: **there is no login**. Do not use this project for real customers' orders.

## 3 Quick start

You need Python 3.11, Docker and a DeepSeek API key, on macOS or Linux; on Windows use WSL2 (not fully verified).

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

The import downloads the E5 model and creates vectors. **Start the page only after it prints** `{"documents": 400, "products": 200, "status": "ready"}`, then open `http://localhost:8501`. The [guide](docs/usage_and_scenarios.en.md) covers how to use it and what to try.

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

A normal restart needs nothing deleted. To start over, stop the page and API, then delete the matching files in `data/` (with their `-wal`, `-shm` and `-journal` files).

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
| `SUPPORT_HISTORY_TOKENS` | `10000`; limit on conversation text sent to the model |
| `SUPPORT_HABIT_DAYS` | `60`; days within which a habit is counted |
| `SUPPORT_DISABLE` | Empty; any of `experts`, `memory`, `web`, `profile`, comma-separated, for comparison or emergencies |

**Export `SUPPORT_DATA_DIR`, `SUPPORT_AGENT_DB_URL` and `SUPPORT_QDRANT_URL` before starting Python**; editing `.env` alone is not reliable, and import and app must use the same settings. The Compose volume `./data/qdrant` is set separately.

Web search uses the same key through `/v1/tools/search` and is billed separately; other compatible services may not support it. Queries containing a name, order number, email or phone number are not sent.

## 5 How the agents work together

```mermaid
flowchart TD
    U[Customer message] --> G[Facts: all orders, waiting slips, profile and habits, all rules, products found with the original words]
    U -.at the same time.-> M[Memory agent]
    G --> L[Lead agent]
    G -.at the same time.-> K[Clerk: does the customer really want it done?]
    K -.if not, no slip.-> T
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

- **Facts first.** The lead has the orders, all rules and the relevant products before it speaks, so it answers most questions in one pass.
- **Free to change course.** It thinks at most four times, each time using several tools or specialists at once, and must answer at the last.
- **Slips are the only way to act.** Two checks come first: the model quotes the words in which the customer decided, which code verifies, and the clerk judges separately whether they want it done or are only asking or describing. When the button is pressed, ownership, amount and eligibility are checked again in the same transaction; pressing twice returns the existing result. A refund needs the customer’s own paid order with a balance, no earlier refund, and a status of placed or delivered.
- **Partial failure.** If the library or web is down, the answer uses the remaining facts and says what is missing. If the model is unavailable, the customer still sees their orders and can retry from the last step or give up.
- **Limits.** At most 16 model calls per turn, and none started after 90 seconds. One customer’s requests run in order; different customers do not wait for each other.

## 6 Library

### 6.1 How answers are found

The project ships with 200 fictional policies and 200 products. E5 Small creates vectors locally, Qdrant searches them, and SQLite keeps full text, catalog and aliases.

- **The whole rulebook is always at hand.** Removing boilerplate by counting repetition leaves about 3,100 tokens at the start of the prompt, cached by the model service, so nothing is missed when a question involves several rules. Above 6,000 tokens the rules are searched instead.
- **Products are searched by meaning.** Each message is searched once in the customer’s own words, and a match brings the specifications of the whole category, so no model number is needed.
- **Citations.** The model marks document IDs after a sentence; code checks that they exist and groups them into ① and ②, one number per sentence.
- **Not in the documents.** It says so, and searches the web when general knowledge helps. Prices, stock, parcel location and delivery dates are not recorded, so it does not guess them.

### 6.2 Importing your own documents

UTF-8 TXT, Markdown, text PDFs and DOCX are supported. Put them in one directory with a `manifest.json`; paths are relative to it:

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

To link a product to orders, register the order’s item name as an alias. Stop the page and API, keep Qdrant running, import, then restart:

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

**The manifest describes the whole library, not additions:** documents missing from it leave the index. Rules use `"kind": "policy"`.

## 7 Memory and profile

| Memory | What it is | How long it lasts |
| --- | --- | --- |
| **Short-term** | How the customer explicitly wants to be answered this time, plus habits seen fewer than three times | The former for this conversation; the latter counted within 60 days |
| **Long-term** | Preferences in effect for every reply | Until changed or forgotten |
| **Context** | Orders, completed actions and messages in this conversation | This conversation; can be cleared with one click |
| **Profile** | What kind of person the customer is, used only when recommending products | Kept and updated from the chat; can be edited and undone |

**How memory behaves:**

- **Becoming long-term:** “remember this” takes effect at once. A habit mentioned in passing takes three separate messages, or one click on “Remember now”.
- **Conflicts:** what is said this time wins over long-term settings. A setting the customer stated is never silently replaced by a habit, only pointed out.
- **Failure never affects the reply:** missed messages are learned later in the background and counted once.

**The profile** covers 11 aspects, from gender, age and region to spending and how they decide:

- **Updated from the chat.** When a customer says “I moved to Shanghai”, the memory agent quotes it and updates that aspect; the reply shows what changed.
- **Only what customers say about themselves.** Temporary plans, hypotheticals, purchases for others and guesses do not count. Phone numbers, addresses, ID documents, income, health and beliefs are never recorded.
- **In recommendations.** Code works out recently favored categories, repeat purchases, returns and usual spending from the orders, and hands them to the lead and the shopping advisor with the profile. The name is never sent to the model.

**Reply language** follows the interface by default (switch it at the top right), so “Hey” in the Chinese interface gets a Chinese reply. Choosing one in preferences, or saying “answer in English” in the chat, changes it from then on; “just this once” applies to the current conversation only.

The model gets the last 10 rounds in full; beyond `SUPPORT_HISTORY_TOKENS` the oldest are dropped first, and earlier rounds keep only the start of what the customer said.

## 8 API

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
curl -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' \
  -d '{"user_id":"customer_a","session_id":"case_api","request_id":"query_001","message":"Where is order 1002?"}'
```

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

- Fields are at `/docs`. Use a new `request_id` for each message and the same one to retry. Messages are limited to 2000 characters.
- In `decide`, payments need `method` and refund choices need `order_ids`.
- Invalid bodies return 422, reused IDs 409, invalid content 400. When the model is unavailable the response is still 200 with `status` `failed`; business refusals also return 200, so check the slip’s `status` and `result`.

## 9 Tests and evaluation

```bash
python -m pytest -q             # offline, no key needed
python -m scripts.check_ui      # offline walkthrough of every page, payment and refund
```

`eval/` calls the real model and costs money: `simulate.py` plays customers, `run_quality.py` runs fixed scenarios, and `advice.py` compares recommendations with and without the profile. Scores and known issues are in the [verification record](eval/results/README.en.md).

## 10 Deployment

Suited to local or controlled demos; a public service also needs login, HTTPS, backups and a logging policy. `compose.yaml` starts only Qdrant and the `Dockerfile` builds only the application. An application container must share the initialized data directory and reach Qdrant over the Docker network; the commands are at the top of the `Dockerfile` (the full flow has not been verified).

The per-customer lock works within one process, so several instances first need a shared database and concurrency control; PostgreSQL is not supported yet.

## 11 Known gaps and next steps

- **Identity and money:** needs login; real payments also need idempotency keys, callback verification and reconciliation.
- **Retrieval:** policies repeat a lot, so their vectors are similar; try embedding only titles and rules.
- **Personal advice:** slightly better on 30 new questions, but within normal variation, so the gain is not proven.
- **Evaluation:** both the customers and the judge are models; human review is still needed.
- **Unverified:** the full container flow, native Windows and several instances; web answers use search summaries only.
