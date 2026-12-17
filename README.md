# Financial Advisor AI Lab

An educational prototype for learning AI capabilities and how they are used in real applications. The financial-advisor scenario provides synthetic examples; this is not a production financial-advice service.

## Project documents

- [Project charter](docs/project-charter.md): objectives, scope, and boundaries.
- [Architecture](docs/architecture.md): confirmed stack direction, current implementation, proposals, and open decisions.
- [Learning roadmap](docs/learning-roadmap.md): all 15 industry-prioritized AI and supporting technology categories, with progress tracking.
- [Progress log](docs/progress-log.md): completed milestones, current focus, and remaining learning areas.
- [Development principles](docs/development-principles.md): incremental learning and project practices.
- [Lessons learned](docs/lessons-learned.md): practical notes from learning with AI and coding agents.
- [Codex instructions](AGENTS.md): persistent instructions for coding agents working in this repository.

## Current status

The original React question page sends one synthetic question to `POST /api/ask`. FastAPI calls the OpenAI Responses API and may execute one validated, read-only function to retrieve PostgreSQL `Test` records; React displays the answer and whether the function was used. Each question starts a fresh request. A separate `GET /api/test-records` endpoint reads the same table. A separate document RAG page retrieves up to three plain-text sections and optionally sends only those sources to OpenAI. See the [architecture](docs/architecture.md) and [learning roadmap](docs/learning-roadmap.md).

## Learning pages

| Page | Experiment | What to try |
|---|---|---|
| [Ask the model](http://localhost:5173/) | Single question and answer | Ask “Explain compound interest.” Look for **Database function not used**. |
| [Ask the model](http://localhost:5173/) | Function calling with PostgreSQL | Ask “Which demo client has the largest savings target?” Look for **Database function used**. |
| [Evaluate the model](http://localhost:5173/evaluation) | Repeatable model evaluation | Run three preset questions. Compare expected and actual answers and see which questions used the database. Edit a fictional target to try a different expected winner. |
| [Ask the documents](http://localhost:5173/documents) | Keyword-based RAG | Retrieve passages without a model call, then ask the documents. Compare citations and answers; try a fee question to see missing evidence. |
| [Ask the documents](http://localhost:5173/documents) | Embeddings and semantic similarity | Enter "How big is your team?" and select **Compare search methods**. Look for the Employees passage in the semantic results. The comparison uses OpenAI embeddings. |
| [Ask the documents](http://localhost:5173/documents) | Hybrid search | Enter "How big is the team at the Jersey St office?" and select **Compare search methods**. Compare where Office location and Employees rank in each list. |
| [Ask the documents](http://localhost:5173/documents) | Vector database | After seeding, enter "How long has the company been in the market?" and select **Search saved vectors**. PostgreSQL returns the three closest saved passages. |
| [Ask the documents](http://localhost:5173/documents) | RAG evaluation | After seeding, select **Run RAG evaluation** to compare retrieval and answer checks for three fixed demo questions. |
| [Email automation](http://localhost:5173/automation) | Manually triggered database-to-email workflow | With SMTP configured, click **Email me the largest savings target** to read the current fictional `Test` records and send the result to your inbox. |
| [Client follow-up agent](http://localhost:5173/client-follow-up) | Bounded tool calling and follow-up proposals | Compare two runs with and without a simulated conflict. With [Google connected](#gmail-and-google-calendar), review a live proposal and save the draft or book the appointments. |
| [Gmail enquiry replies](http://localhost:5173/gmail-enquiries) | Grounded email drafts from labelled inbox messages | [Connect Gmail and label two synthetic emails](#gmail-enquiry-replies). Compare a filter-labelled website enquiry with an ordinary email you label yourself. |
| [Try MCP](http://localhost:5173/mcp) | Discover and call one local MCP tool | [Connect and discover the tool](#try-mcp), run it, and inspect the requests and responses. |
| Backend terminal | Scheduled database-to-email workflow | Run the [one-minute email demo](#one-minute-email-demo), then edit a fictional target and compare the messages that arrive. |
| [FastAPI interactive docs](http://localhost:8000/docs) | PostgreSQL read through FastAPI | Run `GET /api/test-records` to see the saved fictional records directly. |
| [FastAPI interactive docs](http://localhost:8000/docs) | Token usage and timing | Inspect `usage.calls` and `usage.totals` in a `POST /api/ask` response. Compare a direct answer with a database question. Each submission uses the paid API. |

## Run locally

Use Python 3.11 or newer for the current FastAPI release, Node.js with npm (Vite requires `^20.19.0 || >=22.12.0`), and PostgreSQL. The backend initializes its sample table at startup, so the `financial_advisor_lab` database must already exist and be owned by the `financial_advisor_app` login.

**First-time setup.** Create `backend/.env` from [the example](backend/.env.example) only if the local file is missing. Set `DB_PASSWORD` and `OPENAI_API_KEY` in that ignored file. `OPENAI_MODEL` is optional and defaults to `gpt-6.2-sol`. Run the setup commands from the project root.

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
```

**Insert the fictional function-calling examples.** This explicit, repeatable command adds missing fictional clients and goals and preserves any amounts you edited. It runs separately from application startup. From the project root after configuring `backend/.env`:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.seed_test_records
Pop-Location
```

To try a change in PostgreSQL, edit only the amount after `AUD $` on one of the five demo descriptions, using a value such as `85,000` or `85000`. The next database lookup reads the new value.

**Configure the email experiment.** In your ignored `backend/.env`, set `EMAIL_SMTP_HOST`, `EMAIL_SMTP_USERNAME`, `EMAIL_SMTP_PASSWORD`, and `EMAIL_TO` using your SMTP provider's settings and your own inbox. Use an SMTP endpoint with implicit TLS. `EMAIL_SMTP_PORT` defaults to `465`. Set `EMAIL_FROM` to your provider's authorised sender if it differs from the SMTP username. Restart FastAPI after editing the file.

**Seed the vector database experiment.** With the pgvector extension installed and enabled in the lab database, run this from the project root. It sends the fictional document passages to OpenAI in one embedding request and refreshes the dedicated table. Run it again after changing the demo documents so searches use the new text.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.seed_document_vectors
Pop-Location
```

**Daily startup on Windows.** Open two terminals in the project root and keep both running. In the first terminal, start FastAPI and wait for `Application startup complete`.

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --reload-dir backend/app --port 8000
```

In the second terminal, start Vite.

```powershell
npm.cmd --prefix frontend run dev
```

Open [the question page](http://localhost:5173). Submitting a question sends it to OpenAI and may incur API charges. Use synthetic, non-sensitive examples only.

### Try MCP

If your backend environment predates this experiment, update it from the project root and restart FastAPI.

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

With the fictional records seeded and both dev servers running, open [Try MCP](http://localhost:5173/mcp).

1. Click **Connect and discover** to send `tools/list` and see the tool's name and description.
2. Click **Run tool** to send `tools/call` and see the fictional client or tied clients with the largest target. Open **Inspect MCP request and response** to see the JSON exchanged at either step.
3. Save a different amount on a fictional `Test` record, then run the tool again. Set one target higher than the displayed maximum to see the winner change.

The browser calls the local MCP endpoint at `http://localhost:8000/mcp/` using Streamable HTTP. A compatible MCP client can connect to that same URL. The tool reads PostgreSQL and uses no model or email service.

### One-minute email demo

With PostgreSQL running and SMTP configured, run this from the project root in PowerShell:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.schedule_savings_target_email
Pop-Location
```

The runner sends a baseline email immediately, then attempts four more sends at one-minute intervals. FastAPI and Vite can be closed while it runs. Leave the runner's terminal open or press `Ctrl+C` to stop it. After the first email, commit an edit to the amount on a fictional `Test` record. Each run queries the current rows, so changing which client has the largest target will change the next email.

### Gmail and Google Calendar

For the local experiment, use a Google Cloud project with the **Gmail API** and **Google Calendar API** enabled. Configure the project's OAuth consent screen and add your Google account as a test user if the app is in Testing. Create an OAuth client of type **Web application** and add this authorised redirect URI:

```text
http://localhost:8000/api/google/google-callback
```

Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `EMAIL_TO` in the ignored `backend/.env`, then restart FastAPI. Open the [client follow-up page](http://localhost:5173/client-follow-up) using `localhost`. Click **Connect Gmail and Google Calendar** and grant the requested permissions. The connection is held in memory while the backend is running and until the Google access token expires.

Run the agent with **Use my Google Calendar** selected. It checks the primary calendar's availability. Review the results and click **Save to Gmail Drafts** or **Add to Google Calendar**. The draft is addressed to `EMAIL_TO`. Review and send it in Gmail. Calendar events are private demo appointments on the primary calendar, with no guests. Google Calendar availability is checked again before creating events.

### Gmail enquiry replies

In Gmail, create the label `Lab enquiry`. Create a filter that applies this label when the subject contains `[Lab enquiry]`. If you know the website sender address, include it in the filter. For other synthetic test messages, apply the same label manually to an inbox conversation.

On [Gmail enquiry replies](http://localhost:5173/gmail-enquiries), connect Gmail again and consent to read access. Click **Check now** for a single check or **Start automatic checks** to check approximately every 30 seconds while the page is open and the Google session is active. This experiment scans the latest 25 labelled inbox messages and processes up to three new messages per check, including separate messages in the same conversation. Use synthetic enquiries only. The selected message's plain-text question and the matching company passages go to OpenAI. Attachments and mail headers are outside the model input.

Send `[Lab enquiry] Saturday opening hours` and `Quick question about Saturday` as two separate messages. With automatic checks running, the first should get a reply draft. Apply `Lab enquiry` to the second and it should then get its own draft. The drafts stay in their original threads for review and manual sending. Messages outside the documents are counted without creating drafts.

## Troubleshooting

- **Connection refused.** Open [the local API docs](http://localhost:8000/docs). If they fail to load, check the FastAPI terminal for a startup error. If they load, compare the failed request URL with `http://localhost:8000/api/ask`. A frontend `VITE_API_URL` setting overrides the default backend address. Restart Vite after correcting it.
- **Key rejected after editing the local file.** Restart FastAPI after saving `backend/.env`. An `OPENAI_API_KEY` already set in the terminal that launches FastAPI takes precedence over the file. Keep the key in the backend environment only.

## Offline checks

From `backend`, run the question API regression tests. They exercise the FastAPI route and OpenAI SDK using a simulated provider. The suite runs without credentials or a database connection.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

From `frontend`, run the browser request helper tests and build the production bundle.

```powershell
npm.cmd test
npm.cmd run build
```
