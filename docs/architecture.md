# Architecture

This document distinguishes confirmed direction, current implementation, and proposals. The application is a learning environment for AI capabilities and their use in real applications. Keep architecture purposeful: use it to make an experiment work, not as a separate programming curriculum.

## Confirmed direction

- Frontend: React.
- Backend: Python FastAPI.
- Database: PostgreSQL.
- Version control: Git and GitHub.
- Use local development first. Docker and cloud hosting may be explored later when they support a learning objective.
- Use OpenAI for the single-question text experiment. Provider and model choices for future experiments remain open.
- The system may eventually support experiments comparing models or providers. Add comparison or fallback behavior only when a concrete learning question makes it useful.
- Use synthetic data only. Keep secrets on the backend when a provider API is connected.

## Current implementation

The React pages use Vite and npm. FastAPI exposes the following experiment routes.

| FastAPI route | Request and result | External dependency |
|---|---|---|
| `POST /api/ask` | The React form submits `{"question": "..."}`. FastAPI returns the answer, `database_function_used` and request-scoped `usage`. | The backend calls the OpenAI Responses API using the official Python SDK and may execute the single allowlisted database function. |
| `GET /api/test-records` | Returns the sample rows from the introductory database experiment. | SQLAlchemy reads the PostgreSQL `"Test"` table. |
| `POST /api/evaluation` | The evaluation page sends `{"run": true}` and displays the expected answer, actual answer, tool use, and verdict for each of three preset questions. | FastAPI reads the approved PostgreSQL records once and uses the existing OpenAI question flow. |
| `POST /api/automation/savings-target-email` | The email automation page sends `{"send": true}` and displays the largest saved fictional target and matching clients after SMTP acceptance. | PostgreSQL and an authenticated SMTP server with implicit TLS. |
| `POST /api/client-follow-up` | Returns appointment proposals, an email draft, and an ordered tool trace for a Sydney Monday. Uses the simulated calendar or live Google availability. | PostgreSQL and OpenAI Responses API. Google Calendar API in live mode. |
| `/api/google/*`, `POST /api/client-follow-up/gmail-draft`, `POST /api/client-follow-up/calendar-events` | Connects a Google account and applies separately approved draft and booking actions to a saved proposal. | Google OAuth, Gmail API, Google Calendar API. |
| `POST /api/gmail-enquiries/check` | Uses the opted-in Gmail read scope to check recent inbox messages with the `Lab enquiry` label and save grounded reply drafts in their original threads. | Gmail API and OpenAI Responses API. |

| `POST /api/documents/retrieve` | Ranks plain-text sections and returns up to three passages with scores. | Local files only. |
| `POST /api/documents/ask` | Retrieves the same passages and returns an answer, citation IDs, status and passages. | OpenAI (only when passages match). |
| `POST /api/documents/compare` | Returns keyword, semantic, and hybrid rankings for the same question and document sections. | OpenAI Embeddings API. |
| `POST /api/documents/vector-search` | Embeds the question and returns the three closest saved passages by cosine similarity. | OpenAI Embeddings API and PostgreSQL with pgvector. |
| `POST /api/documents/evaluate` | Runs three labelled questions through keyword and saved-vector retrieval and the shared answer generator. | OpenAI Embeddings and Responses APIs, PostgreSQL with pgvector. |

Each submission sends one independent question. FastAPI reuses its OpenAI client across requests and sets `store=False` for both Responses API calls. Questions and answers stay out of PostgreSQL. The backend reads `OPENAI_API_KEY` and the optional `OPENAI_MODEL` at startup. The ignored backend environment file holds local credentials. See the [local setup instructions](../README.md#run-locally).

The dedicated `financial_advisor_app` role owns the `financial_advisor_lab` database. The `Test` table has an incrementing integer `id`, a `description` of up to 255 characters, and a `date_inserted` timestamp. Startup creates the table if needed, but does not insert rows. The explicit `python -m app.seed_test_records` command adds the missing examples from the five labelled fictional client and goal pairs. It preserves edited amounts and other rows.

The question route exposes one strict `list_test_records` function with no arguments. FastAPI accepts a single completed call with the expected name, a call ID, and an empty JSON object. It runs the synchronous SQLAlchemy query in a worker thread. The query selects descriptions containing an approved fictional client and goal followed by a valid numeric AUD amount. The amount comes from PostgreSQL on each lookup. FastAPI checks the full description again before sending it to OpenAI. It reads up to 51 matching rows in ascending ID order, sends the first 50, and adds a notice to the answer if more rows matched.

The follow-up request sends the original question, the first response’s output items (including encrypted reasoning when available), and the function result paired with its call ID. Response storage stays disabled on both requests, and the follow-up disables further calls. The model is instructed to ground record claims in the returned descriptions. React uses `database_function_used` to show whether the query ran. The direct question flow and the separate records endpoint remain available.

An evaluation run validates that its snapshot contains one record for each approved demo client and computes the expected largest target from the saved amounts. The model sees that same snapshot when it requests the function. Each of the three questions starts independently. Application rules check whether the model chose the expected tool and answered in the requested format. A provider error appears separately from an incorrect answer. The run starts only on request, uses at most six OpenAI calls, and keeps its report in the current page.

The approved RAG detour uses four synthetic text files in backend/app/documents. Headings define passage boundaries. A deterministic keyword overlap score weights headings twice as much as body text, with simple normalization and a three-passage limit. Keyword retrieval runs locally. Generation uses the existing SDK client, sends only the question and retrieved passages, requests structured answer status and source IDs, and validates that citations refer to retrieved passages. Review factual faithfulness against the displayed sources. Empty retrieval abstains locally. Insufficient evidence after retrieval requires model abstention. The page retains question results newest-first in memory and offers a fictional contact email link for unsupported questions.

The comparison reads a single snapshot of the sections for all three rankings. Each comparison batches the question and section titles and text into one request to OpenAI's `text-embedding-3-small` model. Python computes cosine similarity in memory and returns the top three semantic results alongside the keyword results. Hybrid search applies equal-weight reciprocal rank fusion to those two lists. Each list contributes `1 / (60 + rank)` for each passage it contains, with ranks starting at 1. The fusion sums contributions by passage ID and returns the top three unique passages, using passage IDs to break ties. The comparison displays evidence for inspection. The answer endpoint continues to use keyword retrieval.

The vector database experiment starts with an explicit `python -m app.seed_document_vectors` command. It embeds only the fictional document sections and refreshes the dedicated `document_embeddings` table in one PostgreSQL transaction. The table stores the passage ID, original text, source metadata, embedding model and pgvector value. This is separate from application startup. The saved-vector search embeds the question alone, filters the stored rows to the same model, and runs exact cosine distance ranking in PostgreSQL. Search results show the stored text and cosine similarity. Re-seed after document edits to refresh that snapshot.

The RAG evaluation independently checks whether an expected passage appears in the retrieved results and whether the generated answer includes the expected fact and source. For a question outside the demo documents, retrieval is unscored and the answer must say the question is not covered. This is a fixed benchmark for the original fictional corpus. Its answer rules are lightweight checks for these cases. The report shows the answers and citations for review.

The email workflow reads the same approved fictional `Test` descriptions used by the database tool and ranks their stored targets numerically. Tied clients appear together in one plain-text email. The SMTP credentials, sender and single demo recipient are configured in the backend environment. The button triggers the workflow through FastAPI and displays SMTP acceptance. A separate, foreground Python runner uses the same function for five attempts at one-minute intervals, starting immediately. Each run uses a fresh database lookup. The runner depends on PostgreSQL and SMTP and exits after the demo window.

The client follow-up agent exposes two read-only tools and allows up to one call per tool. Python ranks clients by their largest saved fictional target and provides 30-minute availability from the simulated or connected Google calendar. The model requests the tool results, selects proposed slots, and drafts an email opening and a follow-up question when the requested window is too short. Python validates the slots and assembles the factual details from the tool results. In Google mode, the backend keeps the access token and approved proposal references in memory for the local browser session. Separate buttons save an unsent Gmail draft and book private events. Calendar availability is checked again before writing, and repeated booking requests use stable event IDs.

The Gmail enquiry demo uses the same label for website filters and manual selection of synthetic test messages. The local page can poll while open. FastAPI checks for existing drafts and a stable reply message ID before using the existing document retrieval and generation service. Replies use the source message's subject, threading headers and Gmail thread ID. Only a plain-text enquiry and the retrieved company passages enter the model request. A draft requires a supported answer, and the user reviews and sends it in Gmail.

The Try MCP page acts as a client for the MCP server mounted at `/mcp/` on the local FastAPI process. The Python MCP SDK serves the endpoint over stateless Streamable HTTP. The browser sends `tools/list` to discover `get_largest_savings_target` and `tools/call` to invoke it without arguments. The page displays the exchanged JSON. The tool uses the same read-only calculation as the email workflow, reads current approved fictional records on every call, and returns the clients, exact amount, and currency. It uses PostgreSQL and no model or email service.

### Question usage and timing

Only `/api/ask` opts into collection so far. One collector lives for the duration of the question. It keeps no prompts, answers or tool data and makes no additional calls. `usage.calls` lists SDK attempts in order with the returned model, counters and elapsed milliseconds. Handled errors after an attempt retain `detail` and include usage even for incomplete answers. A failed attempt without a response has timing but no provider counters.

`usage.totals` sums each reported counter separately. A missing counter on any call makes that combined field null. Zero means a reported zero. Reasoning is part of output. Following [OpenAI's caching guide](https://developers.openai.com/api/docs/guides/prompt-caching), ordinary input subtracts cache reads and writes from input. Write lifetime counts are subdivisions of writes. Cache hit percentage divides cached input by all input across calls and is null for missing or zero denominators. Combined consumption is cumulative, not the size of a single context window.

`api_calls` counts SDK attempts. `api_time_ms` sums their elapsed times including network and SDK overhead. Request `response_time_ms` measures the question handler through answer processing, including any database lookup. It excludes browser transport and response serialisation.

## Proposed architecture

The proposed direction is a simple modular monolith, growing only when an experiment needs another component:

```text
React learning page
        │
        ▼
FastAPI application ──► Model API / SDK
        │                    │
        ├─► PostgreSQL        └─► model capabilities
        ├─► connectors, plugins, or MCP (when useful)
        └─► bounded tool execution (when explored)
```

Future experiments may compare model outputs or connect the existing FastAPI application to additional services. Application logic should handle secrets, validate structured outputs, and control any tool execution. Add persistence only if saving synthetic experiments is useful. This is a proposed shape, not a requirement to build every component.

Relevant integration learning includes:

- Calling model APIs and using provider SDKs.
- Connecting external tools and services through APIs, connectors, or plugins.
- Exploring MCP as an integration protocol when it supports a concrete experiment.
- Comparing direct model calls, reusable provider features, and application-managed behavior.

These are important parts of the learning roadmap, but do not build every integration layer in advance. Choose tools and patterns based on practical industry use and the experiment's purpose.

## Design guidance

- Keep deterministic application rules separate from model suggestions. Show suggestions as reviewable, not verified facts.
- When using an AI API, keep credentials out of the browser and repository, validate inputs/outputs, and handle provider errors.
- Introduce an abstraction only when provider comparison or a real code need justifies it.
- For tool use, define a narrow allowlist, validate arguments, and keep consequential actions under human control.
- Choose evaluation metadata that helps explain model behavior while protecting question and answer content.
- Introduce migrations when an approved experiment changes an existing schema and needs to preserve data.
- Add document extraction before retrieval over documents; retain source references when AI answers rely on sources.
- Multi-agent workflows, deployment, and infrastructure expansion should have a clear learning reason. They are not required architecture milestones.

## Open questions

- Which capability should the next experiment explore?
- Which model/provider and access path best fit that capability and its industry use?
- Should the experiment run in this page, a provider interface, or both for comparison?
- Which API, SDK, connector, plugin, or MCP integration is relevant to the chosen experiment?
- What evaluation, logging, privacy, and deployment choices would the experiment require?

Resolve these questions as they become relevant; keep proposals distinct from confirmed decisions.
