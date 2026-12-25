# OpenAI-compatible API and MCP gateway

## Version and scope

The gateway is added alongside the current IAlocal Agent API. It does not replace native browser routes, the existing NDJSON chat stream, or model-executor contracts.

- `GET /v1/models`: OpenAI-style model inventory.
- `POST /v1/chat/completions`: text chat and request-scoped SSE.
- `GET /v1/openapi.json`: OpenAPI 3.1 document for compatibility endpoints.
- `POST /v1/mcp`: stateless MCP Streamable HTTP for protocol `2026-07-28`.
- `python agent/ialocal_agent.py --mcp-stdio`: MCP stdio transport.

## Model routing

Model IDs are dispatched by their canonical prefix/ID:
- `llama.cpp:` → managed llama.cpp runtime.
- `rustingstrata:` → managed RustingStrata runtime.
- other exact available IDs → Ollama.

Unready models and agent-pack capability entries are omitted from `/v1/models`. A GGUF model is never forwarded to Ollama. Unsupported per-backend sampling or tool-call combinations return a clear error.

## OpenAI compatibility subset

Supported: text messages, `temperature`, `top_p`, `seed`, `stop`, `max_tokens` / `max_completion_tokens`, SSE streaming, and non-streaming function-tool schemas forwarded to Ollama. The gateway returns model-generated `tool_calls` to the API consumer; it does not execute client-defined functions. The consumer is responsible for execution and must send the result correlated by `tool_call_id` in the next request. MCP separately exposes a fixed set of IAlocal-owned tools with explicit local handlers.

Explicitly rejected rather than silently ignored:
- Streaming tool calls.
- Function-specific or required `tool_choice` (only `auto` and `none`).
- Multiple completions (`n != 1`).
- `response_format`, multimodal parts, unknown parameters.
- Tool calling on llama.cpp and RustingStrata.
- Sampling options unsupported by a selected executor adapter.

Tool results must reference a preceding assistant tool call through `tool_call_id`, and tool names must match the call declaration. The gateway validates the conversation and forwards tool results to Ollama; it does not execute the external function itself.

If `IALOCAL_API_KEY` is set, non-browser clients must send `Authorization: Bearer <key>`. Browser requests are accepted only from configured local origins and are still bound to loopback Host validation. The compatibility CORS preflight is narrowly allowlisted; legacy routes retain their existing client-header/session requirements.

## MCP

### Current stateless HTTP protocol

The HTTP endpoint implements stateless Streamable HTTP for MCP `2026-07-28`:
- POST `/v1/mcp`.
- `Accept` contains both `application/json` and `text/event-stream`.
- `Content-Type: application/json`.
- `MCP-Protocol-Version` must match request `_meta.io.modelcontextprotocol/protocolVersion`.
- Modern requests include `_meta.io.modelcontextprotocol/clientCapabilities`.
- `Mcp-Method` must match the JSON-RPC method.
- `Mcp-Name` is checked for tool calls and resource reads, including the Base64 sentinel form for non-ASCII values.
- The stateless HTTP transport does not perform an initialize handshake and rejects client notifications; cancellation is performed by closing the request stream.
- No server-side session ID is created.

The stdio transport also accepts the legacy initialize flow. Legacy HTTP initialization is supported only when the caller explicitly selects a supported legacy protocol version.

Tools exposed: `ialocal_health`, `ialocal_list_models`, `ialocal_hardware_diagnostics`, `ialocal_search_memory`, and `ialocal_chat`. They do not expose arbitrary shell, file-write, Git commit, or system-administration actions.

## Download integrity

The manifest separates:
1. `local_integrity_verified`: current bytes match the local SHA-256 directory manifest.
2. `source_integrity_verified`: every regular file in the selected snapshot directory matches the immutable Hugging Face revision's LFS SHA-256 or canonical Git blob SHA-1 for small, non-weight files. The directory file set must match the download plan exactly; stale or unplanned files block completion.

Git blob SHA-1 is not accepted for model weights or files at least 64 MiB. Missing source hashes block completion. Source hashes and local SHA-256 are recorded per file. Download completion polling checks the manifest and metadata without re-reading multi-gigabyte weights on every UI update. A deep re-check validates local hashes, the aggregate manifest digest and persisted per-file source proof. The manifest is local evidence, not a cryptographically signed statement; protect the model directory with OS filesystem permissions.

The managed download target is not yet swapped atomically as a whole directory. Partial bytes from a failed transfer can remain in the managed download area, but they are not recorded as completed/ready. A staging-directory swap is a separate future hardening step.

## Packaging

The full IAlocal application is installed through its manifest-driven installer. The root `pyproject.toml` configures Ruff and mypy only; the repository is intentionally not advertised as a pip-installable Python package.

## References

- [MCP Streamable HTTP 2026-07-28](https://modelcontextprotocol.org/specification/2026-07-28/basic/transports/streamable-http)
- [MCP 2026-07-28 schema](https://modelcontextprotocol.org/specification/2026-07-28/schema)
