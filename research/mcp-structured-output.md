# MCP structured output: spec and client behaviour (researched 2026-12-18)

For plan/013 (typed tool results). Tags: [V] read at the source, [S] seen only in a search
snippet or a third-party page, [I] inference.

## Spec
Revisions read: 2025-06-18, 2025-11-25, 2026-07-28 (`/specification/<rev>/server/tools`).
- [V] Same text in all three: "Servers MUST provide structured results that conform to this
  schema." "Clients SHOULD validate structured results against this schema." "For backwards
  compatibility, a tool that returns structured content SHOULD also return the serialized JSON
  in a TextContent block."
- [V] Up to 2025-11-25 `structuredContent` is a JSON object; 2026-07-28 (SEP-2106) allows any
  JSON value, but old clients may reject non-objects. We keep object roots.
- [V] Error results (`isError: true`): no requirement to carry `structuredContent`; the
  examples carry only `content`.
- [V] JSON Schema: 2020-12 by default when `$schema` is absent; same-document `$ref`
  (`#/$defs/...`) is fine; network refs must not be dereferenced.
  https://modelcontextprotocol.io/specification/2026-07-28/basic/index

## Clients
- Claude Code: forwards `structuredContent` to the model, reportedly in preference to the text
  [V, anthropics/claude-code#54197 + a Cursor-forum test]. `outputSchema` is not sent to the
  model (no tool-listing token cost) [V, #54197]. Validates results [S, #10606].
- Claude Desktop: tools vanished when an `outputSchema` root had no `type` (`anyOf` root)
  [V, claude-code#10031]; a draft-07 `$schema` in `outputSchema` broke every tool of a server
  [V, claude-code#86142].
- Cursor: only `content` reaches the model; a result with only `structuredContent` arrives
  empty. Staff advice: always include the text block [V, forum.cursor.com/t/167346].
- Codex CLI, VS Code Copilot, Gemini CLI: no primary source found. [S] reports of Gemini CLI
  validating strictly and of VS Code not showing `outputSchema` to the model.

## Rules we follow (results.py, tests/test_results.py)
- Root `type: "object"`, no `$schema`, only local `#/$defs` refs, no root union.
- Always the JSON text block too (the SDK does it).
- Never return a result that fails the schema: every tool returns exactly its annotated model
  (`server.guarded` checks the type), and nullable fields are optional so omitted `None`
  values stay valid.
- No `structuredContent` on errors.

## SDK notes (mcp 2.3.0, read in `.venv`)
- `func_metadata.convert_result`: text = `pydantic_core.to_json(result, indent=2)`, structured =
  `model_dump(mode="json", by_alias=True)`; an instance of the exact model is not revalidated.
- If a tool returns something that fails output validation, the SDK logs the traceback with
  the offending input values (`mcpserver/server.py`, `logger.exception`): this is why
  `guarded` refuses any other type before the SDK sees it.
- `mcp.Client` validates `structuredContent` with `jsonschema` (skipped for `isError`) and can
  run an `MCPServer` in-process, lifespan included.
