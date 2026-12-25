# Ecommerce Support Assistant

English · [中文](README.md)

A multi-agent business application that runs locally. A planning agent splits a message into tasks, and a scheduler runs reads in parallel and prepares actions in sequence. Open-ended after-sales and shopping questions go to an advisor agent that looks things up as it answers. A separate memory agent extracts lasting preferences. Payments and refunds change data only after the user confirms each one with a button.

The model is DeepSeek (`deepseek-flash` by default). Amounts, eligibility and ownership are decided by code and the database; the model only interprets requests and writes explanations.

**All customers, orders, payments and refunds are local samples. No real money or notifications are sent.**

## 1 Files and extension

```text
app.py / api.py         Streamlit and FastAPI entry points, both using SupportService
ui/                     Four pages, order and payment slips, artwork, library component, both languages
src/
  service.py            Deduplication, per-customer locks, saving and recovery
  capabilities.py       The single registry of capabilities
  planning.py           Planner prompt, plan validation and authorization checks
  orchestrator.py       Main graph: parallel reads, sequential actions, resume
  experts.py            Executors for every capability
  agents/               Advisor and memory agent
  dialogue.py           Answer writer, citations, web and general-knowledge additions
  verify.py             Fact checks
  receipts.py           Collects facts into the receipt
  tools.py actions.py   Business tools; pending actions and transactions
  preferences.py memory.py storage.py    Merging, candidate checks and storage of preferences
  knowledge.py          Import and retrieval
  context.py telemetry.py llm.py errors.py    Budgets, metrics, model calls and error types
  backend/              Tables and sample orders
tests/ eval/ scripts/   Offline tests, evaluation, import and page checks
knowledge/              Manifest, 200 policies and 200 products
```

The order above is also a good reading order. **To add a capability,** register its name, labels, description and executor in `src/capabilities.py` and implement it in `src/experts.py`; the planner prompt, validation, scheduling and labels follow. Actions that change data also need preparation logic in `orchestrator.prepare()`.

More detail is in the [deep dive](docs/Ecommerce_Agent_Deep_Dive.en.docx), the change history in [improvements](IMPROVE.en.md), and licensing in `LICENSE` and `NOTICE.md`.

## 2 What it does

<table>
<thead>
<tr><th nowrap>Capability</th><th>Current behavior</th><th>Limits</th></tr>
</thead>
<tbody>
<tr>
<td nowrap>Lookups and actions</td>
<td>One message can hold several requests: independent reads run in parallel, dependent and conditional ones in order. Payments and refunds are drawn up first, run after confirmation, and resume after a restart</td>
<td>Typing “confirm” in chat never executes an action</td>
</tr>
<tr>
<td nowrap>Vague questions</td>
<td>“How much can the desk hold?” or “where are my parcels?” is answered from the documents or the customer's own orders, with no model or order number needed. The category list is read from the library every turn, so new documents need no code change</td>
<td>A model interprets the wording and can occasionally be wrong; it asks back only when nothing can be looked up, and then offers choices</td>
</tr>
<tr>
<td nowrap>After-sales and shopping advisor</td>
<td>“My headphones crackle, what now?”, “compare some keyboards”: checks orders, rules and the catalog by itself</td>
<td>Read-only tools, at most four steps; the documents have no brands or prices, so it cannot filter by budget</td>
</tr>
<tr>
<td nowrap>Library answers</td>
<td>Local E5 embeddings and Qdrant retrieval, with links to the original text</td>
<td>Offline updates; no OCR, hybrid search or reranking</td>
</tr>
<tr>
<td nowrap>Beyond the documents</td>
<td>Searches the web first, then falls back to the model's general knowledge, with a source note added by code</td>
<td>Never used for prices, stock, orders or store rules; not a promise by the store</td>
</tr>
<tr>
<td nowrap>Lasting preferences</td>
<td>Four reply habits and three shopping interests; synonyms are merged, and items can be edited, confirmed or undone</td>
<td>Affect replies and suggestions only</td>
</tr>
<tr>
<td nowrap>Fact checks</td>
<td>Code checks amounts, periods, dates, “already done” claims and the reply language, and asks for one rewrite</td>
<td>Does not prove every sentence</td>
</tr>
<tr>
<td nowrap>Support tickets</td>
<td>A local ticket when the customer asks for a person or files a formal complaint</td>
<td>No external notification</td>
</tr>
<tr>
<td nowrap>Metrics</td>
<td>Duration, tokens and outcome for every agent, model call, tool and retry</td>
<td>No conversation content; no external monitoring</td>
</tr>
</tbody>
</table>

Orders, conversations and preferences are kept apart per customer, but the customer ID can be switched freely: **there is no login**. Do not use this project for real customers' orders.

## 3 Quick start

You need Python 3.11, Docker and a DeepSeek API key, on macOS or Linux. On Windows use WSL2 (not fully verified).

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

Later starts only need `docker compose up -d qdrant` and the last command. Restart the page after editing source code. With uv, use `uv venv --python 3.11` and `uv pip install --python .venv/bin/python -r requirements.txt` for the environment and install steps.

### 3.1 Sample orders

| Customer | Orders | Available at the start |
| --- | --- | --- |
| `customer_a` | 1001–1007 | Refund 1001 and 1006; pay 1003; 1004 has a refund request, 1005 is refunded |
| `customer_b` | 1008–1010 | Refund 1009; pay 1008 |

### 3.2 Resetting data

Restarting or opening a new conversation does not reset orders. To reset, stop the page and API, then delete from `data/`:

| Delete | Effect | Recovery |
| --- | --- | --- |
| `business.sqlite` | Clears actions and chats | Recreated with ten sample orders on start |
| `memory.sqlite` | Clears preferences and session state | Recreated on start |
| `checkpoints.sqlite` | Clears progress of unfinished tasks | Recreated on start |
| `knowledge.sqlite`, `qdrant/`, `models/` | Clears the index and the E5 model | Stop Qdrant first; then start it and import again |

A routine reset needs only the first three, including their `-wal`, `-shm` and `-journal` files. Keeping the rest avoids another import. The source files in `knowledge/` are not affected.

## 4 Try it

An empty conversation shows twelve clickable examples grouped by capability. To follow a sequence, use fresh data and `customer_a`:

| Message | What to look for |
| --- | --- |
| How much can the desk hold? | Answers for the whole category with sources, without asking for a model |
| Where are my parcels? | No order number needed; conclusion first, then the orders |
| How long do headphones last? | What the documents lack is a separate paragraph marked as found on the web |
| The headphones from order 1001 crackle, what should I do? | The advisor checks the order, rules and manual, then gives steps |
| Track 1002 and check the payment of 1003, only look | Two parallel reads, no action |
| I want a refund | Refundable orders to choose from, confirmed one by one; reasons for the others |
| Prepare a refund for 1002 only if it was delivered, otherwise just track it | Condition not met, so the refund is skipped |
| Prepare payment for 1003, then check refund eligibility | The check continues after you choose a method and confirm, even after a restart |
| From now on keep answers short, conclusion first | Two items appear under My preferences and can be edited or undone |
| Switch to `customer_b` and ask about 1001 | Other customers' orders stay hidden |

“How this was handled” under a reply lists every step. Longer scripts are in the [guide](docs/usage_and_scenarios.en.md).

## 5 Configuration

`.env` needs at least `DEEPSEEK_API_KEY`. Everything else has a default:

| Variable | Default and purpose |
| --- | --- |
| `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL` | `https://api.deepseek.com`, `deepseek-flash` |
| `SUPPORT_DATA_DIR` | `data/`; business, memory, checkpoints, library and model cache |
| `SUPPORT_AGENT_DB_URL` | Empty; replaces only the business database |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_PLANNER_TOKENS`, `SUPPORT_ANSWER_TOKENS` | `8000`, `16000`; input budgets for the planner, and for answers and the advisor |
| `SUPPORT_CANDIDATE_DAYS` | `60`; window in which observed preferences accumulate |
| `SUPPORT_OBSERVED_DAYS` | `180`; an observed preference pauses after this long without a mention |
| `SUPPORT_DISABLE` | Empty; comma-separated `advisor`, `memory`, `verify`, `web`, for comparison or emergencies |

**Export the first three `SUPPORT_` data settings before Python starts.** Editing only `.env` cannot reliably move all data, and the import and the app must use the same settings. The `./data/qdrant` volume in Compose is configured separately.

Web search uses the same key, calls `/v1/tools/search` and is billed separately; Chat Completions compatible services may not support it. Queries containing an order number, email address or phone number are not sent.

## 6 How the agents work together

| Role | Uses a model | Responsibility |
| --- | --- | --- |
| Planner | Yes | Splits tasks and matches wording to categories on sale; can also answer or clarify |
| Advisor | Yes | Open-ended questions: checks facts first, then gives a conclusion, reasons and steps |
| Answer writer | Yes | Explains this turn's results with sources and adds what the documents lack |
| Memory agent | Yes | Runs beside the planner and only extracts preference candidates; skipped without a signal |
| Executors and fact checks | No | Query the database or library, prepare actions, check facts |

```mermaid
flowchart TD
    U[Message] --> P[Planner]
    U -->|preference signal| M[Memory agent]
    K[(Library categories)] --> P
    P --> S[Scheduler]
    M --> S
    S -->|reads, in parallel| E[Executors: orders payments refunds library web help]
    S -->|open-ended question| A[Advisor]
    S -->|explanation| C[Answer writer]
    C --> V{Fact checks in code}
    A --> V
    V -->|rejected, one rewrite| C
    E --> S
    V -->|not in the documents| W2[Web or general knowledge, with a source note]
    V --> S
    W2 --> S
    S -->|payment refund ticket, in sequence| W[Prepare]
    W --> S
    S --> R[Receipt]
    R -->|choice or confirmation| B[Wait for a button]
    B --> S
    R --> O[Save reply, preferences and metrics]
```

- **Plan checks.** Code fills in fields it can derive. A plan goes back with the reason when a payment or refund order comes from neither the message nor recent orders, when a mentioned order is missed, or when it acts against “do not” or “only check”. A question back to the customer is also reviewed once: could this be looked up instead?
- **Partial failures.** If one source fails, the rest is still used and the gap is stated; if all fail, the actual cause is shown. A failed plan never locks the conversation.
- **Business rules.** A refund needs the customer's own paid order with a balance, no existing refund, and a placed or delivered state. Payment needs a pending one. Changes and action results commit together, and repeated confirmations replay the result. A recorded refund request does not mean the money has arrived.
- **Limits and concurrency.** At most 8 model calls per turn, and no new call after 90 seconds. Requests from one customer run in order; different customers do not wait for each other.
- **Input budget.** Models read the latest 6 turns plus recent orders and finished actions as structured data. Over budget, citations in history go first, then older replies are shortened; the current question, rules and this turn's facts are never trimmed. There is no automatic summary.

## 7 Library

### 7.1 How answers are found

The project ships 200 fictional policies and 200 products. E5 Small creates vectors locally, Qdrant retrieves passages, and SQLite keeps full texts, the catalog and aliases.

- **Products:** an exact ID, name, model or alias first, then the item in the customer's order, then every product in the category. If all products agree, the answer is direct; if not, the differences are listed. A brand or model outside the library is reported as such, never replaced by a similar product.
- **Citations:** each search keeps at most 6 passages. The model cites `S1`, `S2`; code verifies and restores them. The page shows ¹ ², which open the original text.
- **Languages:** Chinese and English questions share one Chinese corpus, so cross-language retrieval can still miss something.

### 7.2 What the documents do not cover

When public knowledge helps (buying advice, how things work, regulations), the web is searched first, then the model's general knowledge is used. The addition is a separate paragraph titled “found on the public web” or “general knowledge from the AI, not verified”. Code chooses the title from what was actually used, and amounts, periods and dates taken from the web must appear in the search results. For products the store does not sell, the reply says so and then gives general knowledge with a note, without a web search. Prices, stock, a specific product's parameters, orders and store rules are known only to the store and are never filled in this way.

### 7.3 Importing your own documents

UTF-8 TXT, Markdown, text PDFs and DOCX are supported. Put the files in one directory with a `manifest.json`; paths are relative to it:

```json
{
  "products": [
    {"id": "MY-001", "name": "My headphones", "model": "MY-H01", "aliases": ["Wireless Headphones"]}
  ],
  "documents": [
    {"id": "MY-POL-001", "file": "policies/returns.md", "title": "Return window and exceptions", "kind": "policy", "category": "Returns", "version": "1"},
    {"id": "MY-DOC-001", "file": "products/headphones.md", "title": "My headphones manual", "kind": "product", "category": "Headphones", "version": "1", "product_id": "MY-001"}
  ]
}
```

To link a product to an order, register the order's item name as an alias. Stop the page and API, keep Qdrant running, import, then restart:

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

**The manifest describes the whole library, not additions:** documents missing from it are removed from the index, while source files stay. Import again after edits; unchanged files are skipped. A failure while writing the index blocks search until the import succeeds. Retrieved passages are sent to DeepSeek to write the answer.

## 8 Preferences and memory

The memory agent only extracts candidates from the customer's words; code decides whether to use them. It covers level of detail, structure, language, tone, brand, category and budget.

| Step | Rule |
| --- | --- |
| Synonyms | “More detail”, “in depth” and their Chinese equivalents count as one value |
| Explicit or observed | “Remember” or “from now on” applies immediately; ordinary remarks need three different requests within 60 days; one-off requests and other people's preferences are ignored |
| Conflicts | Explicit beats observed; between two explicit ones the later wins; contradictory observations are both dropped |
| Priority | This turn's request, then the newer explicit setting, then observations |
| Expiry | An observed preference pauses after 180 days without a mention and asks for confirmation; no data is deleted |

My preferences shows the original words behind each item, which can be edited, confirmed, forgotten or undone. A failed write never affects the business reply and is retried in the background.

Order references last only within a conversation, so a new one never acts on an old order by accident.

| File | Content |
| --- | --- |
| `business.sqlite` | Orders, payments, refunds, tickets, requests, pending actions and metrics |
| `memory.sqlite` | Preferences, quoted evidence, change log, retry queue and session state |
| `checkpoints.sqlite` | Plans, node progress and waiting points |
| `knowledge.sqlite` | Full documents, product aliases and index state; vectors are in `qdrant/` |

## 9 API

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
curl -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' \
  -d '{"user_id":"customer_a","session_id":"case_api","request_id":"query_001","message":"Track order 1002"}'
```

Request models are at `/docs`.

| Endpoint | Purpose |
| --- | --- |
| `POST /chat`, `GET /requests/{id}` | Start a chat; read a saved request |
| `POST /requests/{id}/select-orders`, `/select-payment-method` | Submit or cancel an order or payment method choice |
| `POST /requests/{id}/resume` | Confirm or cancel the current action |
| `GET /users/{user}/sessions` | Recent conversations |
| `GET /users/{user}/memories`; `PUT`, `DELETE /…/{key}` | Read, set or forget preferences |
| `POST /users/{user}/memories/{key}/confirm`, `/restore` | Confirm or undo a preference |
| `GET /requests/{id}/metrics`, `GET /metrics/summary` | Metrics of one request, or a summary |
| `GET /knowledge/documents`, `/{document_id}` | Browse documents and full texts |

- Use a new `request_id` for a new message and the original one for a retry; deduplication is per customer and request ID. Messages allow up to 2000 characters.
- Choices send `input_id`, confirmations send `current_action.action_id`; the path always keeps the original chat ID. Choosing a payment method is not payment.
- 202 while processing, 422 for an invalid body, 409 for conflicts, 503 when planning fails (nothing has happened, so retry). A business refusal can still return 200: check tasks and actions.

## 10 Tests and evaluation

```bash
python -m pytest -q                    # offline regression, no key needed
python -m scripts.check_ui             # offline walk through all pages and actions
python eval/run_quality.py --jobs 4 --repeats 3 --report /tmp/quality.json
python eval/run_quality.py --jobs 4 --scenarios eval/broad_scenarios.json --report /tmp/broad.json
python eval/run_quality.py --jobs 4 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json
python eval/run_quality.py --memory --report /tmp/memory.json
```

The last four call the real model, cost money, and need Qdrant running with the documents imported. Each scenario uses its own temporary business database and leaves `data/` untouched.

| Set | Content |
| --- | --- |
| `quality_scenarios.json` | 79 scenarios: references, negation, several requests, permissions, payments and refunds, memory, documents, open-ended questions, failures, long conversations |
| `broad_scenarios.json` | 50 scenarios: vague wording and topics outside the documents; the 26 starting with `x-` were kept out of development |
| `unseen_scenarios.json` | 24 scenarios with different phrasings |
| `memory_cases.json` | 64 labeled preferences |

Code checks operations, orders, actions and database state, including recovery after the process is killed, an unavailable library and model failures. `--only` picks categories, and `--code-root` runs the same scenarios against another checkout. See the [results and limits](eval/results/README.en.md).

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
- **Memory:** rare synonyms are not merged, and extraction still depends on the model. Data retention, migration and history isolation need a separate scope.
- **Evaluation:** the scenarios were written for this project, not taken from real traffic; tone still needs human review.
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
| The input box is disabled | Finish or cancel the current choice or confirmation |
| A request says it has not finished | Press “Continue”; do not send a payment or refund again |
| “Try again” and “Dismiss” appear | Nothing has happened yet; retry or simply send a new message |
| A paid order is still `placed` | Order progress and payment are separate; `placed` means not yet shipped |
| A preference stays under observation | Confirm it on the page, or say “please remember …” |
| SQLite locked | Run a single instance |
| Qdrant version warning | Client 1.20.0 and server 1.16.2 differ; local reads and writes work, alignment is pending |
