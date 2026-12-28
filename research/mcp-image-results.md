# Returning an image from an MCP tool, and who shows it to the model (2026-12-28)

For plan/030. Tags: [T] tested here, [V] read at the source, [I] inference.

## Result in short
- Return a `CallToolResult` whose `content` is one JSON `TextContent` plus one `ImageContent`,
  with **no `structuredContent` and no `outputSchema`**. Both agents then pass both blocks on.
- Claude Code 2.1.358 and codex-cli 0.180.0 showed the image to the model [T].
- The agent may keep the image on disk. The server cannot prevent that.

## Test [T]
A synthetic stdio server (no LINE) with two tools, each returning a 225x95 PNG with a random word
and number, one with and one without `structuredContent`. Headless `claude -p` (Sonnet) and
`codex exec` were asked to read the words: both read both images correctly. Whether the text
block arrived was not asked. Not tested: Claude Desktop, opencode, Ollama models, Cursor.

## SDK: mcp 2.3.0 (read in `.venv`) [V]
- `mcp.types.ImageContent(data=<base64 str>, mime_type="image/png")`; the wire name is `mimeType`.
- A tool annotated `-> CallToolResult` publishes no `outputSchema` and its result is passed
  through unchanged (`func_metadata.convert_result`) [T for the missing schema].
- `mcp.server.mcpserver` also has an `Image` helper (`data=`, `format=`), which only builds an
  `ImageContent`.

## Why no `structuredContent`
The two agents drop opposite halves when both are present:
- Claude Code: images were dropped until 2.1.128 (changelog; claude-code#54737). Images are now
  kept, but text blocks are still replaced by the structured JSON (claude-code#79944, open) [V].
- Codex 0.180.0: `CallToolResult::as_function_call_output_payload`
  (`codex-rs/protocol/src/models.rs`) returns only the structured JSON unless the feature
  `mcp_direct_call_mixed_output` is on; it is "under development" and off by default [V].
  The test above saw the image anyway, for a reason not found, so do not rely on either.

## Models without image input
Codex replaces the block with `<image content omitted because you do not support image input>`
(`codex-rs/core/src/mcp_tool_call.rs`) [V]. So a text-only model still gets the JSON block.

## Limits [V]
- Claude Code shows PNG, JPEG, GIF and WebP, possibly scaled down. `MAX_MCP_OUTPUT_TOKENS`
  (default 25,000) applies. https://code.claude.com/docs/en/mcp#images-in-tool-results
- Claude API: about `ceil(w/28) * ceil(h/28)` tokens per image, so a chat thumbnail costs little.
  https://platform.claude.com/docs/en/build-with-claude/vision

## The image is kept on disk by the agent [V]
- Claude Code (since 2.1.283) saves the original image bytes under the session's `tool-results`
  directory in `~/.claude/projects/`. Default clean-up is 30 days (`cleanupPeriodDays`); desktop
  app transcripts are kept at any age unless configured. Not written with
  `--no-session-persistence`. https://code.claude.com/docs/en/claude-directory
- Codex writes session files unless `--ephemeral` is used (research/codex-exec.md). That they hold
  the image bytes is not checked [I].

## Spec (2025-11-25 and 2026-07-28) [V]
- No rule was found on combining images with `structuredContent`, or on which one the model gets.
- `annotations.audience` is a hint only; no documentation says Claude Code honours it.
  https://modelcontextprotocol.io/specification/2026-07-28/server/tools

## Pillow's window capture on Windows [V]
- `ImageGrab.grab(window=hwnd)` needs **Pillow 11.2.1** (`versionadded`); `pyproject.toml` allows
  11.0, so the floor must rise.
- It is a `BitBlt` from the window's own DC, sized by `GetClientRect` (`src/display.c`), not
  `PrintWindow`. So image pixel (0, 0) is the client origin (`ClientToScreen`), and no message is
  sent to LINE. Nothing is written to disk on Windows (macOS uses a temp file).
