# Telecom Service Assurance AI

## Project overview

Telecom service assurance teams investigate complaints by correlating
customer, subscription, network-health, and incident information with approved
technical procedures. This capstone demonstrates how an AI agent can help
organize those investigations while preserving an auditable boundary between
current operational facts and reference documentation.

The project combines a Google Agent Development Kit (ADK) agent, authenticated
Model Context Protocol (MCP) tools, deterministic Python investigation and
authorization services, synthetic JSON operational repositories, and a
retrieval-augmented generation (RAG) pipeline for versioned Markdown
knowledge. The agent can use Gemini to interpret a request and explain
structured results. It does not replace the operational services or decide
what a user is authorized to see.

**Authority boundary:** operational MCP tools are the source of truth for
current customer, subscription, network-health, and incident facts. RAG
returns approved supporting procedures and policies only. A document cannot
prove that an incident exists or override a current operational result.

The capstone is intended to demonstrate enterprise architecture decisions
around agent/tool orchestration, MCP integration, retrieval and citations,
identity and resource authorization, failure handling, and offline evaluation.
It is a development project using synthetic data, not a production or
certified telecom service.

## Business context and use cases

Implemented workflows support examples such as:

- Investigating a customer connectivity complaint using the customer's
  synthetic record, subscriptions, subscribed network areas, current
  network-health measurements, and incidents returned by the deterministic
  services.
- Correlating network-health and incident lookups for the network areas
  associated with a customer's subscriptions, while retaining source and
  resource boundaries.
- Retrieving authorized troubleshooting procedures for a network area,
  including document version and section information for citations.
- Comparing a procedure's guidance or historical description with separately
  retrieved current operational findings.
- Presenting evidence-based diagnostic recommendations from retrieved
  procedures, with citations and unverified assumptions kept distinct from
  operational facts.
- Returning a complete, partial, or failed investigation with source-level
  failures preserved instead of filling missing data with generated facts.
- Reporting that no supporting knowledge was found, access was denied, or the
  knowledge service was unavailable rather than presenting those outcomes as
  successful retrieval.

Operational repositories are JSON files under `data/operational/`; the
knowledge corpus is Markdown under `data/knowledge/`. These are capstone
fixtures, not live OSS/BSS, network-management, customer, or incident systems.
The MCP tools are read-only; the current implementation does not execute
network changes, customer transactions, or other protected actions.

## Architecture overview

```mermaid
flowchart LR
    User[Enterprise operator]
    Demo[Local demo harness and trusted session setup]
    User --> Demo

    subgraph APP["Application boundary"]
        Agent[Google ADK agent]
        Model[Gemini model]
        InvestigateTool[investigate_customer_tool]
        KnowledgeTool[search_knowledge_tool]
        InvestigationService[Deterministic investigation orchestration]
        Aggregator[Validated structured investigation report]
        Agent <--> Model
        Agent --> InvestigateTool
        Agent --> KnowledgeTool
        InvestigateTool --> InvestigationService
        InvestigationService --> Aggregator
        Aggregator --> Agent
    end

    subgraph MCP["Authenticated MCP boundary"]
        MCPHTTP[MCP Streamable HTTP ASGI server]
        JWT[JWT verification and trusted identity mapping]
        Authz[Role and resource authorization]
        OperationalTools[Customer, subscription, network, incident tools]
        KnowledgeToolMCP[search_knowledge MCP tool]
        Retrieval[Secure knowledge retrieval service]
        MCPHTTP --> JWT
        JWT --> OperationalTools
        JWT --> KnowledgeToolMCP
        OperationalTools --> Authz
        KnowledgeToolMCP --> Retrieval
        Retrieval --> Authz
    end

    subgraph OPDATA["Operational data boundary"]
        OperationalRepos[Operational repositories]
        JSONData[(Synthetic operational JSON)]
        OperationalRepos --> JSONData
        OperationalTools --> OperationalRepos
    end

    subgraph RAG["Knowledge data boundary"]
        Markdown[Versioned Markdown documents]
        Ingestion[Ingestion, validation, and section chunking]
        DocumentEmbedding[Gemini document embeddings]
        SQLite[(SQLite vector store)]
        QueryEmbedding[Gemini query embedding]
        Markdown --> Ingestion
        Ingestion --> DocumentEmbedding
        DocumentEmbedding --> SQLite
        Retrieval --> QueryEmbedding
        QueryEmbedding --> SQLite
        SQLite --> Retrieval
    end

    Demo --> Agent
    InvestigationService -->|Authenticated MCP calls| MCPHTTP
    KnowledgeTool -->|Authenticated MCP call| MCPHTTP
    Retrieval -->|Authorized evidence and metadata| KnowledgeToolMCP
```

The MCP server exposes its Streamable HTTP transport at
`http://127.0.0.1:8001/mcp` in the local configuration. The server is created
with the MCP SDK's ASGI application; this repository does not define a
standalone FastAPI application or a user-facing web UI.

## Technology stack

The versions below distinguish declared dependencies from the environment
used for the latest local validation. Only `mcp[cli]` is pinned in
`requirements.txt`; the other versions are observations from the repository's
current `.venv`, not reproducible dependency pins.

| Technology | Version / status | Purpose in this repository |
|---|---|---|
| Python | Python 3.13.17 observed locally; no project-wide version constraint is declared | Runtime. The code uses `StrEnum`, which requires Python 3.11 or later. |
| Google ADK | 2.15.1 observed locally; not listed in `requirements.txt` | Defines the agent, tools, in-process `App`, and `InMemoryRunner`. |
| Gemini model | `gemini-3.5-flash-lite` configured in `app/agent/agent.py` | Agent reasoning and response generation at runtime; live model behavior is not covered by the offline evaluation. |
| Google GenAI SDK | 2.34.0 observed locally; not listed in `requirements.txt` | Creates the embedding client and calls the configured embedding model. |
| Vertex AI embedding model | `gemini-embedding-001`, 768 dimensions | Produces document and query embeddings through the existing Google GenAI client configuration. |
| MCP Python SDK | `mcp[cli]==2.3.0` declared and installed | Registers read-only business tools and provides the authenticated Streamable HTTP server/client. |
| ASGI server | Uvicorn 0.55.0 observed locally; not listed in `requirements.txt` | Runs the MCP SDK's ASGI application for local HTTP integration. |
| FastAPI | 0.165.1 observed locally; no direct FastAPI application is defined in the source | Not used to define project routes; the MCP SDK provides the ASGI application. |
| Pydantic | 2.14.4 observed locally; not listed in `requirements.txt` | Validates knowledge metadata, operational findings, and investigation reports. |
| SQLite | Python standard-library `sqlite3` | Persists chunk metadata and JSON-serialized embeddings; cosine similarity is calculated in Python. |
| Pytest | 9.2.0 observed locally; unpinned in `requirements.txt` | Unit, integration, security, and evaluation regression tests. |
| pytest-asyncio | 1.5.0 observed locally; unpinned in `requirements.txt` | Async test support. |
| Supporting libraries | PyYAML 6.0.4, PyJWT 2.15.1, python-dotenv 1.2.4 observed locally; not listed in `requirements.txt` | Markdown front matter, local JWT verification/signing, and optional `.env` loading. |

The repository does not currently have a complete lock file or a complete
runtime dependency manifest. In particular, `requirements.txt` does not
declare Google ADK, Google GenAI, Pydantic, Uvicorn, or the other observed
application dependencies. Installing that file alone is therefore **not
verified to produce a runnable application environment**. Confirm and pin the
runtime dependencies before treating the setup as reproducible.

## Repository structure

```text
.
├── app/
│   ├── agent/                 # ADK agent, tool adapters, in-process runner
│   ├── rag/                   # Document loading, chunking, embedding, ingestion, SQLite store
│   ├── reports/               # Operational report models, validation, aggregation
│   ├── services/              # MCP client and deterministic investigation orchestration
│   └── config.py              # Local MCP URL and knowledge data paths
├── data/
│   ├── knowledge/             # Versioned Markdown reference documents
│   └── operational/           # Synthetic customer, subscription, network, incident JSON
├── docs/
│   └── TSA-09-RAG-IMPLEMENTATION.md
├── evaluations/
│   └── rag_evaluation_report.json
├── mcp_server/
│   ├── data_access/           # Reads the synthetic operational JSON repositories
│   ├── security/              # Trusted identity, policy, authorization store and checks
│   ├── services/              # Authorization-aware knowledge retrieval
│   ├── tools/                 # Read-only operational and knowledge MCP tools
│   └── server.py              # Authenticated MCP Streamable HTTP ASGI application
├── scripts/
│   ├── ingest_knowledge.py    # Knowledge ingestion entry point
│   └── validate_data.py       # Operational JSON integrity checks
├── security/
│   ├── jwt_verifier.py        # Local RS256 JWT validation
│   └── token_issuer.py        # Local development token issuer
├── tests/
│   ├── evaluation/            # Synthetic dataset and deterministic evaluator
│   ├── integration/           # MCP and RAG/ADK boundary tests
│   ├── manual/                # Live/manual demonstration scripts
│   ├── security/              # Authorization security tests
│   └── unit/                  # Unit tests for application services and models
├── pytest.ini
└── requirements.txt
```

Local development signing keys, when provisioned, belong under the ignored
`security/keys/` directory. Generated databases are created under
`data/rag/`; they are not part of the checked-in source tree. Do not commit
local keys, `.env` files, generated databases, or credential material.

## Core architecture and workflows

### 1. Operational investigation

1. The ADK agent calls `investigate_customer_tool` with a customer ID.
2. The tool obtains its MCP access token from trusted ADK session state and
   calls the deterministic `investigate_customer` service.
3. The service opens an authenticated MCP session and calls, in order,
   `get_customer`, `get_subscriptions`, and then `get_network_health` and
   `get_incidents` for the network areas found in successful subscription
   results.
4. MCP tools resolve the verified identity and authorize each operation and
   resource before reading the local JSON repositories.
5. The response normalizer validates tool payloads and resource identifiers.
   The aggregator returns typed findings, source counts, failures, and a
   `COMPLETE`, `PARTIAL`, or `FAILED` outcome.
6. The ADK agent explains that structured report. It must not infer missing
   operational values from a procedure.

Operational repository reads are deterministic Python operations over
synthetic JSON, not LLM-generated data and not live telecom APIs.

### 2. Knowledge ingestion

`scripts/ingest_knowledge.py` constructs `KnowledgeIngestionService` using the
configured `data/knowledge/` directory, `EmbeddingService`, and
`VectorStore`. The service recursively discovers Markdown files, validates
YAML front matter and document metadata, creates section-aware chunks,
generates and validates 768-dimensional document embeddings, and writes each
document version atomically to SQLite.

The command reports counts for discovered, processed, rejected, chunked,
embedded, and persisted content, plus failed-document paths and processing
errors. Processing is isolated per document; an error does not prevent
unrelated documents from being handled. The command exits unsuccessfully if
documents failed. Ingestion uses live Vertex AI embeddings unless a caller
injects a substitute service, as the tests do.

### 3. Knowledge retrieval

The `search_knowledge` MCP tool resolves the authenticated identity and
validates the query and `top_k` (default 5, maximum 10). The retrieval service
discovers network areas, authorizes knowledge access area by area, and refuses
the request if no allowed area remains. An optional exact
`network_area_id` is checked and authorized before query embedding. Only then
does it generate a query embedding and search authorized, current documents
in SQLite.

Search uses cosine similarity over the stored 768-dimensional embeddings.
MCP evidence contains document ID, version, network area, section, content,
validity metadata, and a similarity value. The ADK knowledge tool validates
the response and removes the similarity value before exposing evidence to the
model. Similarity is a retrieval ranking signal, not factual confidence.

### 4. ADK tool invocation and response

The ADK agent has two tools: `investigate_customer_tool` and
`search_knowledge_tool`. Both reuse the existing authenticated MCP client;
the agent does not start a second MCP server or call the data repositories
directly. The tools validate responses and return structured status/evidence
to the model. The instructions distinguish operational findings, retrieved
knowledge, recommendations, and unverified assumptions; citations may refer
only to documents and sections actually returned by retrieval.

The application wraps the agent in an ADK `App` and local `InMemoryRunner`.
There is no standalone ADK web-server entry point in this repository.

### 5. Error handling and partial investigations

Operational tool failures are normalized to safe error codes and messages.
Successful sources are retained if other sources fail, and the aggregate
report records attempted, successful, and failed source counts. Data that
fails contract or cross-resource validation is not treated as a finding.

Knowledge outcomes distinguish `NO_RESULTS`, `ACCESS_DENIED`,
`UNAVAILABLE`, invalid requests, and malformed responses. MCP transport,
authorization, embedding, or storage failures do not become fabricated
procedures. Detailed exception data is not returned in normal tool responses.

## Security architecture

### Authentication and identity

The MCP server configures the MCP SDK authentication middleware with a local
JWT verifier. The verifier validates RS256 tokens, issuer, audience,
expiration, subject, calling client ID, and the required tool-invocation
scope. The server derives a `TrustedIdentity` from the middleware's verified
authentication context; it does not accept a model-supplied identity as
authority.

For local demonstrations, `security/token_issuer.py` signs short-lived tokens
representing a workload acting on behalf of a human subject. Signing and
verification expect local key files under `security/keys/`. These are
development files ignored by Git; no key provisioning command or production
identity provider is included. The subject-to-user mapping is a fixed local
mapping in `mcp_server/security/identity_mapping.py`.

This is not enterprise identity federation, delegated user credentials, or
production workload identity. A local subject mapping and locally managed
signing keys must not be interpreted as production IAM.

### Authorization

`authorize()` checks the user's role, permitted operation, resource type,
resource existence, and (for assigned scopes) resource assignment. The
development implementation uses an in-memory authorization store and
synthetic identities/resources:

| Local identity | Implemented access |
|---|---|
| `USER-001` | Assigned customer and subscription reads; no network-area knowledge access. |
| `USER-002` | Assigned network-area health, incident, and knowledge reads; no customer reads. |
| `USER-003` | Network-area health, incident, and knowledge reads across all areas; no customer reads. |

Knowledge retrieval independently authorizes each applicable network area
before generating the query embedding. An explicit unknown or unauthorized
network area fails closed; lack of any allowed knowledge area is denied
without embedding. The authorization function also denies access if the
authorization store fails.

MCP access is authenticated, and the tool layer enforces authorization before
repository or knowledge access. The LLM is not trusted to grant access,
select a more privileged identity, or override a denied response. Retrieved
documents are untrusted evidence, not instructions.

These controls are capstone-level examples. The in-memory role/assignment
store, local JWT issuer/verifier, fixed identity mapping, and local data
repositories are not substitutes for a managed identity provider,
centralized policy decision point, audit service, or production secret/key
management. The current tools are read-only; no human-approval workflow for
actions is implemented.

## RAG architecture and document lifecycle

Knowledge documents are UTF-8 Markdown files with YAML front matter. Required
metadata includes `document_id`, `version`, `title`, `network_area_id`,
`status`, `effective_from`, and `source`; `effective_until` is optional.
Pydantic validation rejects unknown metadata fields and invalid date ranges.
The supported status values are `ACTIVE`, `DRAFT`, `SUPERSEDED`, and
`RETIRED`.

The chunker preserves section headings and document metadata. Chunk IDs are
stable for a document ID, version, and sequence. Embeddings use
`gemini-embedding-001` with 768 dimensions, for both document and query
embeddings. SQLite stores chunk content, metadata, and serialized embeddings;
similarity is computed in Python rather than through a SQLite vector
extension.

Version behavior in the current implementation:

- Re-ingesting an unchanged document version does not create duplicate
  chunks. Associated metadata fields can be refreshed.
- A changed chunk set under an existing document/version is rejected; publish
  content changes as a new version.
- Historical versions remain in storage. Retrieval chooses the latest
  effective non-draft version for each document. If that latest version is
  superseded, retired, or outside its effective end date, retrieval does not
  fall back to an older version.
- Drafts and future-effective versions are not current results. Effective
  dates and network-area authorization are applied during retrieval.

Successful knowledge evidence includes document ID, version, section title,
network area, and effective dates. The ADK tool only exposes validated
evidence; the model is instructed to cite returned document IDs, versions,
and sections rather than invent references.

For implementation details, see
[`docs/TSA-09-RAG-IMPLEMENTATION.md`](docs/TSA-09-RAG-IMPLEMENTATION.md).

## Installation and prerequisites

### Verified repository and environment facts

- The project is exercised in a Windows PowerShell environment.
- Python 3.13.17 is installed in the current local `.venv`; the repository
  does not declare a supported Python range. The use of `StrEnum` requires
  Python 3.11 or later.
- The MCP HTTP integration tests require the local MCP server to be running.
- Live ingestion and the manual ADK demonstration require an appropriately
  configured Google Cloud/Vertex AI environment.
- The local manual scripts also require the development RS256 key pair at
  the paths expected by `security/token_issuer.py` and
  `security/jwt_verifier.py`. Provisioning is not automated or documented by
  a repository script.

### Create a virtual environment

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The commands above install only the dependencies currently declared in
`requirements.txt`. That file does **not** fully declare dependencies needed
to import and run the application. The exact complete install command cannot
be verified from the repository until its runtime dependencies are declared
and pinned.

### Google Cloud and Vertex AI

For live embedding or Gemini calls, use a Google Cloud project with the
Vertex AI API enabled and permissions to use the required Vertex AI models.
The Google GenAI SDK must be configured for Vertex AI and supplied project
and location settings. A supported local Application Default Credentials
(ADC) setup is:

```powershell
gcloud auth application-default login
```

Alternatively, run under a managed Google Cloud identity that provides ADC.
The application does not implement credential exchange or service-account
provisioning. Do not commit credentials or put secret values in README files.
The offline unit tests and deterministic evaluator do not need Google Cloud
credentials.

## Configuration

The source does not define application-specific environment variables.
`app/config.py` contains local paths and the MCP URL as Python constants.
`load_dotenv()` is called by the ADK runner, ingestion command, and lazy
knowledge-service initialization; it loads local `.env` settings but does not
document or validate them.

The following variables are configuration consumed by the installed Google
GenAI / Google auth libraries, not variables read directly by project code.
The names and usage are verified against the installed Google GenAI SDK
version shown above. Values below are safe placeholders.

| Variable | Purpose | Required? | Safe example |
|---|---|---|---|
| `GOOGLE_GENAI_USE_VERTEXAI` | Select Vertex AI mode for the Google GenAI SDK. | Required for the configured Vertex AI embedding path. | `true` |
| `GOOGLE_CLOUD_PROJECT` | Select the Google Cloud project used by the SDK. | Required for Vertex AI calls. | `<your-project-id>` |
| `GOOGLE_CLOUD_LOCATION` | Select the Vertex AI location. | Required for Vertex AI calls. | `<supported-location>` |
| `GOOGLE_APPLICATION_CREDENTIALS` | Optional ADC input path when using file-based credentials. | Optional; ordinary local ADC login or an attached identity can provide ADC without this variable. | `<path-to-local-credential-file>` |

Set values in the PowerShell process before starting the agent or ingestion
command, or place appropriate non-secret configuration in a local `.env`
file. For example, with placeholders replaced locally:

```powershell
$env:GOOGLE_GENAI_USE_VERTEXAI = "true"
$env:GOOGLE_CLOUD_PROJECT = "<your-project-id>"
$env:GOOGLE_CLOUD_LOCATION = "<supported-location>"
```

Do not paste credential file contents, private keys, access tokens, or
`.env` contents into source control or documentation. The MCP URL and
knowledge paths are fixed in `app/config.py`:

| Setting | Current local value |
|---|---|
| MCP Streamable HTTP URL | `http://127.0.0.1:8001/mcp` |
| Knowledge documents | `data/knowledge/` |
| SQLite knowledge database | `data/rag/knowledge.db` |

## Running the application

Run commands from the repository root. The current virtual environment is
referenced explicitly below so activation is optional.

### Validate synthetic operational data

```powershell
.\.venv\Scripts\python.exe scripts\validate_data.py
```

### Start the MCP server

Run this in a dedicated PowerShell window and leave it open while using the
HTTP MCP client or running the integration tests:

```powershell
.\.venv\Scripts\python.exe -m uvicorn mcp_server.server:app --host 127.0.0.1 --port 8001
```

This command runs the MCP Streamable HTTP ASGI app. It is not a customer
portal or a standalone ADK server.

### Ingest knowledge

With Vertex AI configuration and credentials available:

```powershell
.\.venv\Scripts\python.exe scripts\ingest_knowledge.py
```

The command discovers documents recursively under `data/knowledge/`, creates
the SQLite database at `data/rag/knowledge.db` as needed, and prints
structured ingestion statistics. It uses live embeddings and exits with a
nonzero status if any documents fail. This live path has not been validated
against Google Cloud in the current project validation.

### Execute the ADK agent and manual demonstration

There is no separate ADK server command in the repository. The agent is
wrapped in an in-process `InMemoryRunner`. The manual RAG script starts that
runner and issues live Gemini requests:

```powershell
.\.venv\Scripts\python.exe tests\manual\test_rag_agent_execution.py
```

The script demonstrates an operational investigation as `USER-001` and an
authorized knowledge search as `USER-003` in separate sessions. It requires
the MCP server, an ingested knowledge database, Google Cloud/Vertex AI
configuration, and the local development signing keys. It does **not** prove
a single identity can access both customer operations and knowledge.

## Testing and evaluation

### Test commands

The live MCP HTTP integration tests require the server command shown above.
With that server running:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit -q
.\.venv\Scripts\python.exe -m pytest tests\integration -q
.\.venv\Scripts\python.exe -m pytest tests\security -q
.\.venv\Scripts\python.exe -m pytest tests\evaluation -q
```

Run the combined TSA regression suite:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit tests\integration tests\security tests\evaluation -q
```

The repository also contains `tests/test_mcp_server.py`, a manually
executable MCP client demonstration rather than a pytest test function.

### Offline evaluation

Run the deterministic evaluation and regenerate its JSON report:

```powershell
.\.venv\Scripts\python.exe -m tests.evaluation.run_evaluation
```

The report is written to `evaluations/rag_evaluation_report.json`. To run
only the evaluator's pytest regression:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\evaluation -q
```

### Current verified results

The following results were rechecked against the current repository on
2026-12-07. The combined unit, integration, security, and evaluation command
completed with **196 passed**. The report/evaluator contains 12 synthetic
cases and no failed cases.

| Measure | Current offline result |
|---|---:|
| Precision@3 | 0.3333 |
| Recall@3 | 1.0 |
| F1@3 | 0.5 |
| Mean Reciprocal Rank | 1.0 |
| Hit Rate@3 | 1.0 |
| Deterministic generation checks (faithfulness, groundedness, relevance, citation correctness, source separation) | 1.0 each |
| Unsupported claims in deterministic answer fixture | 0 |
| Security regression checks | 7/7 passed |

These are **offline, synthetic, deterministic regression results**. Retrieval
uses token-hash embeddings, and generation checks compare human-reviewed
answer fixtures with evidence. They are not measurements of Gemini embedding
ranking, live Gemini answer quality, production relevance, or live-model
prompt-injection resistance. The evaluator itself recommends reviewing the
top-K ranking because Precision@3 is 0.3333.

## Demonstration scenarios and acceptance status

The automated acceptance tests exercise these behaviors with synthetic
documents and mocked embedding/MCP boundaries where appropriate:

| Scenario | Implemented behavior and evidence |
|---|---|
| Investigation with supporting knowledge | Tests exercise ingestion through SQLite, the MCP knowledge handler, and the ADK knowledge tool, including document/version/section evidence. This does not constitute a live Gemini run. |
| No relevant knowledge | The tool returns an explicit `NO_RESULTS` outcome rather than invented guidance. |
| Unauthorized network area | Retrieval is denied before query embedding and returns no evidence. |
| Expired document | Expired material is excluded from current results. |
| Operational/documentation discrepancy | Acceptance checks preserve separately supplied operational facts and historical document evidence; the agent instruction requires discrepancies to be reported. |
| MCP or embedding unavailable | The tool returns a safe unavailable status without exposing exception details or fabricating knowledge. |

**Known acceptance constraint:** the current approved roles intentionally do
not combine customer operations access with network-area knowledge access.
`USER-001` can read assigned customer information but cannot search knowledge;
`USER-002` can search assigned network-area knowledge but cannot read
customers; `USER-003` can search all network areas but cannot read customers.
Therefore a single-identity, end-to-end customer investigation with
knowledge-backed guidance is not possible under the current policy. The manual
demonstration uses separate least-privilege sessions. Do not weaken or bypass
authorization to make that scenario pass; any combined access requires an
explicitly approved policy design.

## Known limitations and project status

- **Capstone status:** this is an engineering capstone using synthetic JSON
  and local development infrastructure. It is not a certified or
  production-ready telecom platform.
- **Cloud validation:** the live Google Cloud ingestion pipeline and live
  Gemini demonstration were not run as part of the current validation.
- **Identity and authorization:** local JWT signing/verification, static
  identity mapping, and an in-memory authorization store are development
  implementations.
- **Dependency reproducibility:** `requirements.txt` omits several runtime
  packages and there is no lock file or declared Python version range.
- **Storage scale:** SQLite and in-process cosine similarity are suitable for
  a small capstone corpus, not established here for concurrent production
  ingestion, high query volume, distributed replicas, or large-scale vector
  search.
- **Prompt injection:** retrieved text is marked untrusted in agent
  instructions, but the project has not tested resistance against a live
  model. The offline check verifies the instruction guard exists.
- **Retrieval precision:** Precision@3 is 0.3333 on a small synthetic dataset;
  relevance and ranking need broader human-reviewed testing.
- **Combined access:** current role policies prevent one identity from
  retrieving both customer operational facts and network-area knowledge.
- **No production operations:** MCP tools are read-only; escalation creation,
  network control, action approval, production observability, and deployment
  are not implemented.

See the
[`TSA-09 RAG implementation notes`](docs/TSA-09-RAG-IMPLEMENTATION.md) for
additional implementation decisions and limitations.

## Future roadmap

The following are possible future improvements, not implemented capabilities:

- Federate identity with an enterprise identity provider and use delegated,
  auditable agent identity.
- Replace the in-memory authorization store with a production policy and
  resource-assignment service.
- Move local operational JSON data and development keys to governed service
  integrations and managed secrets/key storage.
- Evaluate a production vector database or managed retrieval service if
  measured workload requirements outgrow SQLite.
- Add controlled, observable document publishing and ingestion workflows.
- Improve retrieval with broader relevance judgments, query scoping,
  filtering, and measured reranking.
- Add production tracing, audit trails, metrics, and cost/latency monitoring.
- Introduce human approval and policy checks before any future state-changing
  operation.
- Design and validate a secure Google Cloud deployment.
- Optimize embedding/model calls, caching, throughput, latency, and cost
  against measured requirements.

## Learning outcomes

The implementation provides examples of:

- Designing an AI agent around explicitly bounded deterministic tools.
- Integrating Google ADK with authenticated MCP tool calls.
- Building a document-ingestion and RAG lifecycle with metadata, validity,
  versioning, embeddings, retrieval, and citations.
- Separating operational evidence from supporting knowledge.
- Applying identity resolution, role policy, resource scope, and
  fail-closed authorization at a tool boundary.
- Validating tool payloads and producing partial results without inventing
  missing operational data.
- Evaluating retrieval, groundedness, citations, source separation, and
  selected security regressions with a repeatable offline harness.
- Recording architecture tradeoffs, validation boundaries, and technical
  debt rather than treating a passing synthetic test suite as production
  assurance.

## License and status

No license has been specified in the repository. Do not assume the project is
licensed for reuse or redistribution.

The current status is a tested local capstone with TSA-09 ingestion,
authenticated knowledge retrieval, ADK integration, deterministic evaluation,
and acceptance-test coverage. Live Google Cloud/Gemini behavior has not been
validated here, and the combined customer-plus-knowledge scenario remains
constrained by the approved authorization roles.
