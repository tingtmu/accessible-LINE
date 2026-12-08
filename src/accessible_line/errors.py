"""Fixed error codes with fixed messages.

Privacy rule: an error never carries text read from the LINE UI (chat names,
message text, window titles). Only these fixed codes/messages leave the server.
"""

from __future__ import annotations

MESSAGES: dict[str, str] = {
    "not_allowed": "This chat is not in the allowlist (or lacks this permission). "
    "Ask the user to allow it via set_chat_permission or config.json.",
    "not_visible": "The chat is allowlisted but not visible in LINE's chat list or any "
    "open window. Scroll it into view, pop it out, or open it in LINE.",
    "ambiguous": "More than one LINE chat matches this name. Rename the chat or use a "
    "more specific allowlist name.",
    "switch_failed": "Could not switch LINE's main window to this chat.",
    "switch_disabled": "The chat is not open, and opening it is disabled "
    "(read_opens_chat / switch_main_chat in settings).",
    "line_not_running": "LINE Desktop is not running.",
    "line_minimized": "LINE's window is minimized. Restore it (it may stay behind other windows).",
    "line_hidden": "LINE's window is hidden (e.g. closed to the tray). Open LINE's window "
    "(it may stay behind other windows).",
    "chat_list_unavailable": "LINE's chat list is not showing (another tab may be selected, "
    "or LINE is locked / logging in). Open the Chats tab in LINE.",
    "ui_not_recognized": "LINE's window layout was not recognized. Run "
    "accessible-line-inspect and report the redacted dump.",
    "timeout": "LINE UI Automation call timed out.",
    "internal_error": "Unexpected internal error (details are kept out of this message "
    "for privacy; see the server's stderr for the error type).",
    "invalid_setting": "Invalid setting key or value.",
    "config_invalid": "config.json is invalid.",
    "config_changed_externally": "config.json was changed on disk since it was loaded. "
    "Retry to apply your change on top of the new file.",
}


class LineError(Exception):
    """An error safe to show to the agent/user: fixed code + fixed message (+ safe detail)."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        if code not in MESSAGES:
            raise ValueError(f"unknown error code: {code}")
        self.code = code
        # `detail` must never contain UI-derived text; callers pass only
        # developer-authored strings (e.g. a setting key name).
        self.detail = detail
        super().__init__(code)

    def __str__(self) -> str:
        text = f"{self.code}: {MESSAGES[self.code]}"
        return f"{text} ({self.detail})" if self.detail else text
