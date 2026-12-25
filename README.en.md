# Ecommerce Support Assistant

English · [中文](README.md)

A multi-agent business application that runs locally. A planning agent splits a message into tasks, and a scheduler runs reads in parallel and prepares actions in sequence. Open-ended after-sales and shopping questions go to an advisor agent that looks things up as it answers. A separate memory agent extracts lasting preferences. Payments and refunds change the SQLite business data only after the user confirms each one with a button.

The model is DeepSeek (`deepseek-flash` by default) through OpenAI-style Chat Completions. Amounts, eligibility and ownership are decided by code and the database; the model only interprets requests and writes explanations.

**All customers, orders, payments, refunds, tickets and supplied documents are fictional. No real money or notifications are sent.**

## 1 What the application provides

| Capability | Current behavior | Limits |
| --- | --- | --- |
| Planning and agents | Four roles use a model: planner, advisor, answer writer, memory. Orders, payments and refunds are handled by deterministic executors | Database lookups are not delegated to a model |
| Collaboration | Independent reads run in parallel; dependent and conditional tasks run in order; an unclear product name is looked up through the ordered item, then its category | Brands and models outside the library are reported as such, never given another product's specification |
| After-sales and shopping advisor | Handles questions such as “my headphones crackle, what now?” or “compare some keyboards” | Read-only tools, at most four steps; the documents have no brands or prices, so it cannot filter by budget |
| Confirmation and resume | Collects the needed choices, shows each prepared action, continues the plan after confirmation or a restart | Typing “confirm” in chat never executes an action |
| Fact checks | Code checks amounts, periods, dates, “already done” claims and the reply language; a failed answer is rewritten once | Covers checkable facts only, not every sentence |
| Preferences | Four reply habits and three shopping interests, with synonym merging, conflict rules, editing and undo | Affect replies and suggestions only |
| Knowledge | Manifest import, local multilingual E5 embeddings, Qdrant retrieval, cited answers | Offline updates; no OCR, hybrid search or reranking |
| Web search | DeepSeek search with source links | Billed separately; failures are reported, not filled in |
| Metrics | Duration, tokens, retries and outcome for every agent, model call and tool | No conversation content; no external monitoring |

Editable customer IDs simulate identities; there is no authentication. A recorded refund request is not proof of settlement.

## 2 Files and reading order

### 2.1 Current files and responsibilities

```text
ecommerce-support-agent/
  app.py                      Streamlit entry: sidebar and four pages
  ui/
    pages/                    Chat, Library, Preferences, Guide
    components/library/       Scrolling, filtering and expanding library component
    cards.py                  Order slips, receipts and stamps
    art.py                    Category line drawings, logo and illustration
    progress.py               Progress driven by real workflow events
    context.py                Shared page state, styles and citation numbers
    i18n.py / style.css       Interface text and theme
  api.py                      FastAPI endpoints
  src/
    service.py                Application service shared by the pages and the API
    orchestrator.py           Scheduling graph: parallel reads, serial actions, resume
    capabilities.py           The single capability registry
    planning.py               Planner prompt, task contract and authorization checks
    experts.py                Executors for each capability
    agents/advisor.py         After-sales and shopping advisor
    agents/memory_agent.py    Memory agent
    dialogue.py               Answer agent, citation restoring and web search
    verify.py                 Checks for amounts, periods, dates and completion claims
    receipts.py               Aggregates facts into replies
    tools.py                  Orders, payments, refunds and local tickets
    actions.py                Prepared actions, transactions and replay
    preferences.py            Synonym merging, conflict rules and expiry
    memory.py                 History messages and candidate validation
    storage.py                Preferences, change log, retry queue and session state
    knowledge.py              Import, product identity, E5 and Qdrant search
    context.py                Full input budget
    telemetry.py              Unified metrics
    llm.py / errors.py        Model entry point, failure classification and retries
    payment_methods.py        Payment method list
    runtime_context.py        Customer, request and profile ContextVars
    backend/                  Tables, connections and ten sample orders
  tests/                      Offline business, API, recovery and page tests
  scripts/                    ingest_knowledge.py; check_ui.py
  eval/                       Scenarios, preference labels, runner and results
  knowledge/                  Manifest, 200 policies and 200 products
  docs/                       Usage guide and implementation deep dive
```

`data/`, `.env` and `.venv/` are local runtime files and are not committed.

### 2.2 Suggested reading order

Start with `app.py` and `api.py`, then `service.py`, `capabilities.py`, `planning.py` and `orchestrator.py`. Read `agents/advisor.py`, `dialogue.py` and `verify.py` for answers; `tools.py` and `actions.py` for business rules; `preferences.py` and `storage.py` for memory; `telemetry.py`, `context.py` and `eval/run_quality.py` for metrics, budgets and evaluation.

### 2.3 Adding a capability

Register it in `src/capabilities.py` (name, kind, labels, planner description, executor) and implement the executor in `src/experts.py`. The planner prompt, validation, scheduling and labels are generated from the registry. Actions that change data also need preparation logic in `orchestrator.prepare()` and button confirmation.

## 3 Environment setup

Use Python 3.11 on macOS/Linux. Native Windows is not supported because the service and importer use Unix file locks; use WSL2. The complete WSL2 flow has not been verified.

### 3.1 Install and start

Configure DeepSeek as described in section 6. Start Docker before importing knowledge.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
docker compose up -d qdrant
python -m scripts.ingest_knowledge --root ./knowledge
python -m streamlit run app.py
```

Wait for import success before starting the app. The importer downloads missing E5 weights, creates embeddings and synchronizes the knowledge stores. The app alone does not initialize RAG. Open [the local UI](http://127.0.0.1:8501).

### 3.2 Windows

Run the Linux commands inside WSL2 with access to Docker. Do not run this dependency snapshot as a native Windows installation.

### 3.3 Using uv

```bash
uv venv --python 3.11
uv pip install --python .venv/bin/python -r requirements.txt
uv run --no-project --python .venv/bin/python streamlit run app.py
```

Qdrant and knowledge import are still required.

### 3.4 Verify the interpreter

```bash
python --version
python -c "import sys; print(sys.executable)"
```

Install and run with the same virtual environment.

### 3.5 Reset and rebuild

For a business/conversation reset, stop Streamlit and FastAPI, then manually remove `business.sqlite`, `memory.sqlite`, `checkpoints.sqlite` and any associated WAL/SHM/journal files from the configured data locations. Keep the knowledge SQLite, model cache, lock file and Qdrant data. Restarting alone preserves state; a new conversation does not reset orders.

Before clearing the entire data directory, also stop Qdrant. Restart Qdrant, run the import command, wait for `ready`, then start the app. Removing model caches requires a download again. The supplied corpus imports 400 documents and 200 products.

## 4 A walkthrough

Use `customer_a`: query order 1002's shipment and order 1003's payment; prepare payment for 1003, choose a method and confirm; then query its details and refund eligibility. Request a refund only when ready and confirm the current action. Ask a platform policy question and inspect its sources. Try an open-ended question such as “the headphones from order 1001 crackle, what should I do?”. Save a lasting preference, start a new conversation, and verify it persists. Open “How this was handled” under a reply to see each step.

Use the sidebar language selector for Chinese or English controls. It does not translate stored replies, evidence or source documents, and it does not change the customer's lasting response-language preference.

## 5 Verify without opening a browser

```bash
python -m pytest -q                                   # offline regression, no model calls
python -m scripts.check_ui                            # offline walk through all pages and actions
python eval/run_quality.py --dry-run --report /tmp/check.json
python eval/run_quality.py --jobs 4 --repeats 3 --report /tmp/quality.json   # real model
python eval/run_quality.py --jobs 4 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json   # new phrasings
python eval/run_quality.py --memory --report /tmp/memory.json                # real model
```

The first three need no key. The last three call DeepSeek, incur charges, and need Qdrant running with the corpus imported. Each scenario uses its own temporary business database and only reads the shared knowledge index.

Checks are made by code on operations, orders, actions and database state, including recovery after the process is killed, an unavailable library and model failures. `--only` selects categories, and `--code-root` runs the same scenarios against another checkout for before/after comparison. See the [results and limits](eval/results/README.en.md).

## 6 Connect the online model

Copy `.env.example` to `.env` only on first setup; edit existing files rather than overwriting secrets.

```dotenv
DEEPSEEK_API_KEY=your-key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash
```

DeepSeek handles planning and grounded answers; E5 handles local embeddings. The client uses Chat Completions, temperature 0, a 60-second timeout and disabled thinking. Timeouts, rate limits and server errors are retried once; key and request errors are reported immediately. An invalid plan can be repaired up to three times. A turn makes at most 8 model calls and starts no new call after 90 seconds. Availability and pricing depend on the provider.

Web search shares the key and base URL and requires `/v1/tools/search`. Chat Completions compatibility alone does not guarantee search support. Search requests allow five results with a 15-second timeout.

| Variable | Default and purpose |
| --- | --- |
| `SUPPORT_DATA_DIR` | Project `data/`; default business/session/checkpoint/knowledge files and model cache |
| `SUPPORT_AGENT_DB_URL` | Empty; overrides only the business database |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_PLANNER_TOKENS` | `8000`; planner input budget |
| `SUPPORT_ANSWER_TOKENS` | `16000`; input budget for answers and the advisor |
| `SUPPORT_CANDIDATE_DAYS` | `60`; window in which observed preferences accumulate |
| `SUPPORT_OBSERVED_DAYS` | `180`; an observed preference pauses after this long without being mentioned |
| `SUPPORT_DISABLE` | Empty; comma-separated `advisor`, `memory`, `verify` for comparison or emergencies |

Export data settings **before Python starts**. Database imports can occur before dotenv loading; editing only `.env` cannot reliably relocate all stores. Import and app must use the same configuration. Compose's `./data/qdrant` volume is configured separately.

```bash
SUPPORT_DATA_DIR=/absolute/path/support-data python -m streamlit run app.py
```

Restart after configuration changes. Never commit `.env`.

## 7 Use FastAPI

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

See [interactive API documentation](http://127.0.0.1:8000/docs). Health checks do not test the model or index.

| Endpoint | Purpose |
| --- | --- |
| `POST /chat` | Start a request; return reply, tasks, sources and action state |
| `GET /requests/{request_id}` | Read a saved request using customer and session IDs |
| `POST /requests/{chat_request_id}/select-orders` | Submit or cancel order selection |
| `POST /requests/{chat_request_id}/select-payment-method` | Select or cancel a payment method |
| `POST /requests/{chat_request_id}/resume` | Confirm or cancel the current action |
| `GET /users/{user_id}/memories` | Read preferences, observation progress, conflicts and recent changes |
| `PUT /users/{user_id}/memories/{key}` | Set a preference directly |
| `POST /users/{user_id}/memories/{key}/confirm` | Confirm an observed or paused preference |
| `POST /users/{user_id}/memories/{key}/restore` | Undo the latest change in that category |
| `DELETE /users/{user_id}/memories/{key}` | Forget a preference |
| `GET /users/{user_id}/sessions` | Recent conversations |
| `GET /requests/{request_id}/metrics` | Duration, tokens, retries and steps of one request |
| `GET /metrics/summary` | Duration percentiles, tokens, errors and outcomes of recent requests |
| `GET /knowledge/documents` | Filter and paginate the catalog |
| `GET /knowledge/documents/{document_id}` | Read document metadata and full text |

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H 'Content-Type: application/json' \
  -d '{"user_id":"customer_a","session_id":"case_api","request_id":"query_001","message":"Track order 1002"}'
```

New messages use new request IDs; retries reuse the original. Deduplication is per customer and request ID, even across sessions. Messages allow up to 2000 characters; POST bodies reject extra fields.

Selections reference the returned input ID. Confirmation references the current action ID. Recovery URLs retain the original chat request ID, while each decision has its own request ID. Available methods are `card`, `visa`, `alipay`, `wechat_pay`, `paypal`. Selecting a method is not payment authorization.

Processing chat responses use 202; most saved responses use 200. Request validation typically uses 422, conflicts 409, chat service validation 400 and propagated runtime errors 503. Business refusal can still use 200: inspect tasks and actions. When planning fails, the response is 503 with a readable reason; no action has happened, so the same request can be retried or a new message sent. There is no authentication or upload endpoint; avoid concurrent writers to the same session.

## 8 How the agents collaborate

### 8.1 Roles and scheduling

| Role | Uses a model | Responsibility |
| --- | --- | --- |
| Planner | Yes | Splits tasks, answers directly or asks |
| Advisor | Yes | Open-ended questions: checks facts first, then gives a conclusion, reasons and steps |
| Answer writer | Yes | Explains this turn's results with sources |
| Memory agent | Yes | Runs beside the planner and only extracts lasting preferences; skipped without a preference signal |
| Executors | No | Query the database or library and prepare actions |
| Fact checks | No | Amounts, periods, dates, source IDs and completion claims |

```mermaid
flowchart TD
    U[User message] --> P[Planner]
    U -->|Preference signal| M[Memory agent]
    P --> S[Scheduler]
    M --> S
    S -->|Reads, in parallel| E[Executors: orders, payments, refunds, library, web, help]
    S -->|Open-ended question| A[Advisor]
    S -->|Explanation| C[Answer writer]
    C --> V{Fact checks}
    A --> V
    V -->|Failed, one rewrite| C
    E --> S
    V --> S
    S -->|Payment, refund, ticket: serial| W[Prepare]
    W --> S
    S --> R[Reply and receipts]
    R -->|Choice or confirmation needed| B[Wait for a button]
    B --> S
    R --> O[Save reply, preferences and metrics]
```

A plan is sent back with a specific reason when a payment or refund targets an order that appears neither in the message nor in recent orders, when a mentioned order has no task, or when the user said “do not” but the plan contains an action. One message creates at most one ticket. If planning still fails, the conversation is not locked: the user can retry, dismiss or send a new message.

If one source fails, the explanation uses the remaining results and says what is missing. If all fail, the reply gives the actual cause. Requests from one customer run in order; different customers do not wait for each other.

### 8.2 Confirmation and rules

Refunds require an owned, paid order with a positive balance, no existing refund and a `placed` or `delivered` order state. Payments require `pending`. Tools recheck eligibility during preparation and execution. Only the current action can be confirmed. Business changes and action results commit together; duplicate decisions replay saved results.

### 8.3 State layers

A completed request may contain failed or skipped tasks. Cancellation does not satisfy a success dependency. Order progress and payment state are separate. Policies do not automatically change tool eligibility. Explicit human intervention or a formal complaint creates a local ticket; technical errors do not.

### 8.4 Local knowledge and citations

The supplied corpus contains 200 fictional policies and 200 fictional products. Multilingual E5 Small runs on CPU with 384-dimensional normalized vectors; Qdrant stores vectors and excerpts, while SQLite stores full documents and aliases. Product identity matches normalized IDs, names, models and aliases exactly; semantic retrieval does not replace identity matching.

Ordinary search retrieves 12 candidates and keeps up to six distinct document/section results. Evidence is limited to 6000 E5 tokens; results from several searches are merged, deduplicated and taken in turns. The model cites `S1`, `S2`, and code restores the original IDs; the page shows ¹ ² and opens the source text. Fact checks do not prove every sentence. Missing knowledge is not silently replaced by web search.

### 8.5 Import external material

Support UTF-8 TXT/Markdown, text PDFs and DOCX. There is no OCR or spreadsheet importer. Register product IDs/names/models/aliases and document IDs/files/titles/kinds/categories/versions in `manifest.json`. Product documents reference registered product IDs. Paths must stay inside the source directory.

```json
{"products":[{"id":"MY-001","name":"Headphones","model":"H01","aliases":["Wireless Headphones"]}],"documents":[{"id":"MY-DOC-001","file":"headphones.md","title":"Headphones manual","kind":"product","category":"Headphones","version":"1","product_id":"MY-001"}]}
```

Stop the app and API, keep Qdrant running, then import:

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

The manifest describes the **entire current corpus**. Documents omitted from it are removed from the catalog and vector index; source files are not deleted. Reimport after edits. Unchanged documents skip encoding. Failed index writes block search until repaired; earlier validation failures can leave an old ready index available. Version labels do not implement historical policy isolation.

Chinese and English questions share the existing Chinese corpus and manifest. The existing planning call can split compound questions and produce equivalent Chinese search queries, without a separate translation call. Product references still require exact IDs, models, registered names or aliases; an optional English article is ignored. English policy overviews are supported. Generated answers follow explicit current-turn language instructions, then active language preferences, otherwise the question's main language. Source titles and original text stay Chinese; interface language only changes controls. Cross-language retrieval can still miss evidence and must acknowledge gaps.

## 9 Memory design

### 9.1 Separate stores

Business SQLite holds orders, payments, refunds, tickets, requests and pending actions. Metrics are stored beside them in `run_spans`, without conversation content. Memory SQLite holds preferences, quoted evidence, the change log, the retry queue and session state. Graph checkpoints are separate. Knowledge SQLite and Qdrant serve different retrieval roles.

### 9.2 Recent orders

Recent order IDs come from accessible tool facts, not generated prose. A single recent order can produce a last-order value; multiple orders do not imply a unique target.

### 9.3 New sessions

New sessions do not inherit order references or conversation history. Preferences remain customer-scoped. Unspecified standalone refund requests require explicit order selection rather than automatically using a historical order.

### 9.4 Context window and input budget

The page shows the latest 50 turns; models read the latest six completed turns, plus recent orders and finished actions as structured data. The full input is estimated before every call: system prompt, history, preferences, facts and documents. When it exceeds the budget, citations in history are removed first, then older replies are shortened, then the oldest turns are dropped. The current question, rules and this turn's facts are never trimmed. There is no automatic summary.

### 9.5 Preferences are data

Preferences cannot authorize payment, bypass ownership or prove business facts. Manual response/contact settings are stored separately from automatically extracted memories. Unsubmitted UI drafts are not durable across processes.

### 9.6 How preferences are formed and merged

The memory agent only extracts candidates with a quote; code decides whether to use them.

| Step | Rule |
| --- | --- |
| Synonyms | “more detail”, “in depth” and their Chinese equivalents become one value and are counted together |
| Explicit or observed | Only wording such as “remember” or “from now on” is explicit; one-off requests and other people's preferences are ignored |
| Conflicts in one message | Explicit beats observed; between two explicit ones the later wins; contradictory observations are both dropped |
| Activation | Explicit requests apply immediately; observations need three different requests within 60 days |
| Manual and automatic | One result per category: this turn first, then the newer explicit setting, then observations |
| Expiry | An observed preference pauses after 180 days without a mention and asks for confirmation; explicit settings never expire. No data is deleted |
| Shopping | Once active, only an explicit request changes brand, category or budget |

### 9.7 Review and correction

The Preferences page has four parts: in use, still observing, needs your confirmation, and recent changes. Every item shows the original quote and can be edited, forgotten, confirmed or undone; chat and the API support the same. Whether something was remembered is stated by code from the database, not by the model.

A failed preference write never affects the business reply. It enters a queue checked every 30 seconds, with increasing delays and at most six attempts. Repeats are not counted twice.

## 10 Initialization and reset

Importing tools initializes tables and seeds ten orders only when the order table is empty. A owns 1001–1007; B owns 1008–1010. Initially A can refund 1001/1006 and pay 1003; B can refund 1009 and pay 1008. Sample amounts have no currency column. Running the seed module explicitly overwrites the sample rows; it is not a routine restart command.

Use the reset procedure in section 3.5. Preserve the complete E5 cache, not isolated weight files. Qdrant is a database service, not a language model; DeepSeek weights are not downloaded locally.

## 11 Deployment

Use a persistent absolute data directory and a single application writer. Public deployment requires authentication, HTTPS, backups and operational controls that are not implemented here.

Compose starts only Qdrant, with host port 6333 and `./data/qdrant` storage. The Dockerfile separately builds the Streamlit application on port 8501; it neither starts Qdrant nor imports knowledge. Containers must access Qdrant through a Docker network and share the complete initialized data directory. Full application-image deployment has not been verified.

Hosted Python platforms need persistent storage and long-running connections. Multi-instance operation requires shared business/session/checkpoint storage and concurrency control. Supabase is not a replacement for the Python runtime; PostgreSQL adaptation has not been implemented. Vercel would require a separate web frontend and hosted Python API.

## 12 Further improvements

Preference quality and correction, and collaboration evaluation, metrics and full input budgeting are done; see sections 9.4–9.7 and the [results](eval/results/README.en.md). Their remaining limits: rare synonyms are kept as written, extraction still depends on the model, scenarios are written for this project rather than taken from real traffic, and metrics are local only.

Still open: authentication; real payment providers and reconciliation; a reproducible retrieval benchmark (policies share long repeated passages, so embedding only titles and rules is worth testing first); deployment compatibility. Data retention, migration and history isolation need a separate scope.

## 13 Troubleshooting

- Dependency failures: check the interpreter and install using that interpreter.
- Missing knowledge: stop the app, start Qdrant and reimport; check matching data settings.
- Unchanged answers after source edits: reimport the manifest.
- Locked input: finish the selection, confirmation or cancellation; use “continue” on an unfinished request.
- “Retry” and “Dismiss” under a message: the model service failed before any action; fix the stated cause and retry, or send a new message.
- A preference stays under observation: it needs three different requests within 60 days, or confirm it on the Preferences page.
- Unexpected eligibility: inspect current payment/refund facts and previous demo changes.
- Missing conversations: restore the same customer, session and data directory.
- Model/search errors: check configuration, provider access and network; errors do not create human tickets.
- Qdrant version warnings: the pinned client and Compose server differ; alignment still needs verification.

## 14 Project description

This is an ecommerce support application backed by fictional local data. The model interprets requests and composes explanations; code controls ownership, eligibility, confirmation and state updates. Knowledge documents support explanations, and preferences guide conversation. No real payment, logistics or human notification service is connected.

This README describes use, architecture and data relationships. The [implementation deep dive](docs/Ecommerce_Agent_Deep_Dive.en.docx) explains business logic and implementation. The current source and this document define actual behavior. See LICENSE and NOTICE.md for licensing and modification information.
