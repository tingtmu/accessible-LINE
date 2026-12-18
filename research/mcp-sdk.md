# MCP Python SDK choice (2026-12-08)

- Chosen: official `mcp` **2.3.0** (stable; Python >= 3.10). Pin `mcp>=2.3,<3`.
- v2 renamed FastMCP to `MCPServer` (`from mcp.server import MCPServer`). `mcp.server.fastmcp`
  no longer exists.
- `@mcp.tool(annotations=ToolAnnotations(read_only_hint=..., destructive_hint=...,
  idempotent_hint=..., open_world_hint=...), description=...)`.
- Plain `def` tools run in anyio worker threads, so UIA needs its own dedicated thread (see
  `worker.py`).
- Raise `mcp.server.mcpserver.exceptions.ToolError` for expected failures. Its message is
  returned with `is_error=True`. Other exceptions are logged with their traceback by the SDK, so
  we convert everything to fixed-text ToolErrors first.
- A bare `dict` return annotation yields text JSON only (no `structuredContent`). A `BaseModel`
  return annotation publishes an `outputSchema` and returns `structuredContent` plus the JSON as
  text; all tools do this since plan/013 (`results.py`, `research/mcp-structured-output.md`).
- The stdio transport redirects stray stdout to stderr.
- Alternative considered: standalone `fastmcp` 4.2.7 (more features, heavier, Python >= 3.11).
