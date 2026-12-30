"""Fixed error codes with fixed messages.

Privacy rule: an error never carries text read from the LINE UI (chat names,
message text, window titles). Only these fixed codes/messages leave the server.
"""

from __future__ import annotations

MESSAGES: dict[str, str] = {
    "not_allowed": "This chat is not in the allowlist (or lacks this permission). "
    "Ask the user to allow it via set_chat_permission, config.json or the accessible-LINE "
    "settings app (tray icon or Start menu). A permission set by an agent works only after the "
    "user approves it in that app.",
    "not_visible": "The chat is allowlisted but not visible in LINE's chat list or any "
    "open window. Scroll it into view, pop it out, or open it in LINE.",
    "ambiguous": "More than one LINE chat matches this name. Rename the chat or use a "
    "more specific allowlist name.",
    "switch_failed": "Could not switch LINE's main window to this chat.",
    "switch_disabled": "The chat is not open in LINE. Ask the user to pop it out into its own "
    "window (or open it in LINE), or to turn on auto_popout in the accessible-LINE settings "
    "(tray icon). Switching chats is off because it brings LINE to the front.",
    "popout_failed": "Could not pop the chat out into its own LINE window. Ask the user to "
    "pop it out by hand.",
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
    "invalid_date_range": "Invalid since or until (see the detail). Both are optional local "
    "calendar days as YYYY-MM-DD, inclusive, and since must not be later than until.",
    "invalid_keyword": "Invalid keyword: it must be one line of 1 to 50 characters.",
    "search_unavailable": "The chat could not be searched now, and nothing was typed: the user is using "
    "LINE, has scrolled this chat up or has its search bar open, or another LINE window overlaps it. "
    "Retry in a few seconds, or ask the user to close the search bar and scroll the chat to the bottom.",
    "search_failed": "The keyword could not be typed into LINE's search bar, or the chat changed "
    "meanwhile. Nothing was sent and the search bar was closed again. Retry in a few seconds.",
    "search_not_restored": "The search failed, and its search bar may still be open or the chat may not be "
    "back at its newest message. Nothing was sent. Ask the user to close the search bar and scroll that "
    "chat to the bottom; until then read_messages may return old messages as the latest.",
    "send_disabled": "Sending is disabled (send_enabled is false in config.json).",
    "pending_review": "Sending is blocked until the user reviews the agent permission changes "
    "(agent_changes_to_review). Ask the user to open the accessible-LINE tray icon > "
    "Review changes and approve them (or run accessible-line-settings).",
    "read_pending_review": "An agent gave itself permission to read this chat, and the user has not "
    "approved it yet. Ask the user to open the accessible-LINE tray icon > Review changes and "
    "approve it (or run accessible-line-settings).",
    "empty_message": "The message text is empty.",
    "invalid_text": "The message text contains characters that cannot be sent.",
    "mention_text": "The chat is a group and the message has '@' at the start of a "
    "line or after a space, which opens LINE's mention suggestions: they could change the message when it is "
    "sent, so nothing was typed. Mentions are not supported; an '@' right after other text "
    "(e.g. in an email address) is sent.",
    "group_not_popped_out": "Group chats (group: true in config.json) can only be used in a "
    "popped-out chat window titled exactly with the chat name.",
    "attachments_not_allowed": "The user has not allowed viewing images in this chat. Only the user "
    "can, with the Images column in the accessible-LINE settings app (tray icon or Start menu).",
    "attachment_not_found": "No photo, video or sticker with this number is loaded. Call "
    "read_messages again and use its attachment_number (messages without one cannot be viewed).",
    "attachment_not_in_view": "The image is not in view and the chat could not be scrolled to it: the "
    "user is using LINE or has scrolled the chat up, or another LINE window overlaps it. Retry in a "
    "few seconds, or ask the user to scroll it into view.",
    "chat_not_popped_out": "Images and search need the chat in a popped-out window. Ask the user to pop "
    "the chat out into its own window, or to turn on auto_popout in the accessible-LINE settings.",
    "capture_failed": "LINE's window could not be captured, or it kept changing. Retry once.",
    "too_long": "The message (with message_prefix) is longer than max_length.",
    "rate_limited": "Send rate limit reached (rate_limit in config.json).",
    "line_in_use": "The user is using the keyboard or mouse (in LINE, or anywhere before LINE "
    "would be brought forward), so nothing was typed, opened or popped out (or our text was "
    "removed again). Retry in a few seconds.",
    "line_busy": "A previous read_messages call (it may scroll a chat) is still finishing. "
    "Retry in a moment; if this persists, restart the MCP server.",
    "send_busy": "A previous send is still finishing. Retry in a moment; if this persists, "
    "restart the MCP server.",
    "input_not_empty": "LINE's message box for this chat already holds text (a draft or the "
    "user typing). Nothing was typed or sent.",
    "input_focus_failed": "Could not put the cursor in LINE's message box (LINE's own focus is "
    "elsewhere). Nothing was sent, but one character may have gone into another LINE field.",
    "input_rejected": "The typed text did not read back exactly; it was removed. Nothing was sent.",
    "input_changed": "LINE's message box changed while sending (the user may be typing). Part "
    "or all of our text may still be in it: ask the user to check LINE and clear our text, or "
    "their next Enter sends it. Do NOT retry; call read_messages to check.",
    "send_key_not_enter": "LINE's send key is not Enter. Set Settings > Chats > send method to "
    "Enter in LINE. Nothing was sent; the text was removed.",
    "send_failed": "LINE did not take the message; the text was removed. It may still have been "
    "sent: do NOT retry; call read_messages to check.",
    "send_unknown": "The send did not finish in time; it may or may not have been sent. Do NOT "
    "retry; call read_messages to check.",
    "invalid_schedule": "Invalid scheduled message (see the detail: send_at must be in the "
    "future and at most 30 days ahead, window_minutes 1-240, at most 20 waiting messages).",
    "schedule_not_found": "No scheduled message with this id.",
    "schedule_not_cancellable": "This scheduled message is being sent or already finished, so "
    "it cannot be cancelled. Call list_scheduled_messages to see its state.",
    "schedule_invalid": "scheduled.json is invalid or was written by a newer version of "
    "accessible-LINE, so scheduled messages cannot be changed. Ask the user to check it.",
    "schedule_changed": "The scheduled message changed since it was shown; nothing was done.",
    "schedule_busy": "scheduled.json is locked by another process. Retry in a moment.",
    "chat_open": "The user is looking at this chat in LINE, so LINE marks new messages read at "
    "once and its unread count cannot rise. Call read_messages to check for an answer; the "
    "watch goes on once the user leaves the chat.",
    "too_many_watches": "At most 5 chats can be watched at once. Cancel one with cancel_watch "
    "(list_watches shows them).",
    "already_watching": "This chat is already being watched. Call list_watches to see it.",
    "watch_not_found": "No watch with this id.",
    "watch_invalid": "watches.json is invalid or was written by a newer version of "
    "accessible-LINE, so watches cannot be changed. Ask the user to check it.",
    "watch_busy": "watches.json is locked by another process. Retry in a moment.",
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
