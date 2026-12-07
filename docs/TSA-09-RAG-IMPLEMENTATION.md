# TSA-09 RAG Implementation

## Architecture

```text
Markdown under data/knowledge/
          |
          v
KnowledgeIngestionService
  loader -> metadata validation -> section chunker
          -> Gemini embedding (gemini-embedding-001, 768)
          -> atomic, versioned SQLite writes
                         |
                         v
ADK agent -> authenticated MCP search_knowledge -> authorization
                                             -> current-version filter
                                             -> SQLite vector search

ADK agent -> deterministic operational investigation MCP tools
             (authoritative for current customer/network facts)
```

Operational findings and retrieved knowledge are separate evidence sources.
Operational APIs determine current network and incident facts; knowledge
documents provide supporting procedures only. Procedures do not prove that an
incident exists or override current operational results.

## Components and configuration

- `app/rag/models.py` validates versioned knowledge metadata and lifecycle
  status.
- `app/rag/document_loader.py` reads Markdown with YAML front matter.
- `app/rag/chunker.py` creates section-aware chunks and retains title/source
  metadata.
- `app/rag/ingestion_service.py` discovers documents recursively, embeds and
  persists each document version atomically, and returns structured stats.
- `app/rag/vector_store.py` stores 768-dimensional vectors in SQLite and
  filters by network area, status, effective dates, and current version.
- `mcp_server/services/knowledge_retrieval_service.py` authorizes network
  areas before generating query embeddings.
- `mcp_server/tools/knowledge.py` exposes the read-only MCP
  `search_knowledge` tool.
- `app/agent/knowledge_tool.py` invokes the existing authenticated MCP client
  using the trusted token in ADK session state and validates tool responses.

The shared paths and MCP endpoint are defined in `app/config.py`:

- Markdown directory: `data/knowledge/`
- SQLite database: `data/rag/knowledge.db`
- MCP endpoint: `http://127.0.0.1:8001/mcp`

The embedding service uses the existing Gemini/Vertex AI client,
`gemini-embedding-001`, and 768 dimensions. The application loads local
configuration through its existing `load_dotenv()` calls; configure Google
Cloud/Vertex AI according to the installed Google GenAI SDK. Do not put
credentials in source control. Automated tests use mocked embeddings and do
not require cloud credentials.

## Ingestion and versioning

Documents must start with YAML front matter containing `document_id`,
`version`, `title`, `network_area_id`, `status`, `effective_from`, and
`source`; `effective_until` is optional. Status must be one of `ACTIVE`,
`DRAFT`, `SUPERSEDED`, or `RETIRED`.

The pipeline handles documents independently. Invalid documents are rejected;
embedding and persistence failures are reported without returning sensitive
exception details or blocking unrelated documents. All embeddings for a
document are generated and validated before its atomic database write.

Chunk IDs are stable for a document/version/sequence. Re-ingesting unchanged
content does not add duplicate rows. A content or chunk-layout change under an
existing version is rejected; publish changed content as a new version.
Historical versions remain stored. Retrieval chooses the latest effective
non-draft version; a superseded or retired latest version is not replaced by an
older fallback. An exact `network_area_id` may be supplied to `search_knowledge`;
that area is independently authorized before embedding.

Run ingestion from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\ingest_knowledge.py
```

The command prints the structured document/chunk/embedding statistics and
returns a nonzero exit code when any document failed.

## Retrieval, authorization, and ADK

The authenticated MCP middleware verifies the bearer token. The MCP identity
mapping resolves its verified issuer/subject to an internal user. The
authorization policy then checks knowledge-read permission for each area
before query embedding or vector search. An exact requested area that is
unknown or unauthorized fails closed. Search results contain only authorized,
effective knowledge; empty results, authorization denial, malformed results,
and service failures remain distinct outcomes.

The ADK knowledge function reuses `open_mcp_session` and
`call_mcp_tool`; it does not create another server or bypass authentication.
It reads `trusted_mcp_token` only from backend-managed session state. The model
receives validated document IDs, versions, sections, and content, but not
similarity scores. Instructions require citations to match returned evidence,
treat document content as untrusted, preserve operational authority, and
separate operational findings, retrieved knowledge, recommendations, and
unverified assumptions.

Current local role policy deliberately separates customer access from
network-area knowledge access. A customer-support user can investigate an
assigned customer but has no knowledge-area scope; a network engineer can
search assigned areas but cannot read customer records. The manual demo uses
separate sessions for those identities. A single-user end-to-end customer
investigation plus knowledge answer is therefore blocked until the project
defines and approves an explicitly scoped combined role. This implementation
does not expand or bypass existing authorization.

## Evaluation

Run the offline deterministic evaluation and write
`evaluations/rag_evaluation_report.json`:

```powershell
.\.venv\Scripts\python.exe -m tests.evaluation.run_evaluation
```

The versioned synthetic dataset covers connectivity troubleshooting, incident
triage, network health checks, restricted areas, expired/draft/superseded
documents, versions, and prompt-injection text. Retrieval and answer checks
are reported separately. Retrieval metrics are Precision@K, Recall@K, F1@K,
MRR, and Hit Rate@K. Answer checks cover evidence faithfulness, groundedness,
relevance, citation correctness, unsupported claims, and
operational/knowledge separation. Security checks cover area isolation,
authorization, lifecycle filtering, version selection, and the static
instruction guard for untrusted document content.

The harness uses deterministic token-hash embeddings and human-reviewed
synthetic answer fixtures. It does not measure Gemini embedding or generation
quality and does not execute an LLM-based autorater. Prompt-injection
resistance is not proven by a static instruction check; live-model and
human-reviewed testing is still required.

Current report (`dataset_version` 1.0, 12 cases): Precision@3 0.3333,
Recall@3 1.0, F1@3 0.5, MRR 1.0, Hit Rate@3 1.0; deterministic generation
checks 1.0 with zero unsupported claims; security checks 7/7 passed. The
report recommends reviewing top-K precision and conducting human/live-model
tests.

## Tests and manual demonstration

Start the authenticated MCP ASGI server in one PowerShell window:

```powershell
.\.venv\Scripts\python.exe -m uvicorn mcp_server.server:app --host 127.0.0.1 --port 8001
```

In another window, run the unit, integration, security, acceptance, and
evaluation suites:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit tests\integration tests\security tests\evaluation -q
```

The live MCP HTTP tests require the server to be running. Other RAG tests mock
Gemini and do not require Google Cloud credentials.

The project has an in-process `InMemoryRunner`, not a standalone ADK HTTP
server. This manual script starts the runner and sends live model requests:

```powershell
.\.venv\Scripts\python.exe tests\manual\test_rag_agent_execution.py
```

It first investigates synthetic customer `CUST-001` as `USER-001`, then
searches knowledge as `USER-003`. These are separate least-privilege
demonstrations, not a combined answer. The script requires the MCP server,
ingested knowledge, Google Cloud/Vertex AI configuration, and the local
development identity setup already used by the existing manual agent test.

## Known limitations

- The current authorization model has no combined customer-and-knowledge role;
  Scenario A cannot pass end-to-end under one identity without an approved
  least-privilege policy change.
- Automated evaluation uses hash embeddings and fixture answers, not Gemini.
- Prompt-injection resistance requires manual/live-model validation.
- Offline Precision@3 is 0.3333 on the small dataset; the harness recommends
  reviewing top-K ranking. This is not a production retrieval benchmark.
- The local JWT verifier, identity mapping, and in-memory authorization store
  are capstone/development implementations, not production IAM.
- Same-version content edits are rejected; document publishers must increment
  the version.
