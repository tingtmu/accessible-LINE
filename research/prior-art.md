# Prior art (surveyed 2026-12-08)

| Project | Approach | Take | Avoid |
|---|---|---|---|
| [dtwang/line-desktop-mcp](https://github.com/dtwang/line-desktop-mcp) (Node, MIT) | AutoHotkey; WinActivate, pixel offsets, Ctrl+A/C clipboard read, clipboard paste send | Tool surface; manual vs. auto send modes; loopback-only HTTP mode | Foreground, coordinates, clipboard, no allowlist |
| [cluic/wxauto](https://github.com/cluic/wxauto) (WeChat, Python UIA) | Window by class at searchDepth=1; message `ListControl` items; new-message detection by RuntimeId; ValuePattern read-back | All of these | `_show()` foregrounding, clipboard paste |
| [mwl313/KatokMCP](https://github.com/mwl313/KatokMCP) (KakaoTalk, LOCO) | Write off by default (env flag), 3 req/s limit, hash-only audit, bot prefix | Safety defaults | Protocol-level access (account risk) |
| [channprj/kmsg](https://github.com/channprj/kmsg) (macOS AX) | AX path cache with self-healing, opaque chat ids, dry-run default | Ideas for M2+ | - |
| [kronenz/kakaotalk-mcp](https://github.com/kronenz/kakaotalk-mcp) (Python) | server/controller/parser split, mocked controller tests, uvx | Structure, tests | Foreground-only |
| [wonderwhy-er/DesktopCommanderMCP](https://github.com/wonderwhy-er/DesktopCommanderMCP) | `get_config` / `set_config_value` with a closed key set, full config returned | Transparent settings tools | Unaudited self-modification |
| [CursorTouch/Windows-MCP](https://github.com/CursorTouch/Windows-MCP) | Single UIA worker thread, per-call timeouts, tree budget, client rebuild on COMErrors | Worker design | - |

No UIA-based LINE tool existed before this project.
