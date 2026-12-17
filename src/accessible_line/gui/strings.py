"""UI strings: Traditional Chinese when Windows' UI language is Chinese, else English."""

from __future__ import annotations

import ctypes
import os

_LANG_CHINESE = 0x04  # primary language id

EN: dict[str, str] = {
    "app_title": "accessible-LINE settings",
    "menu_open": "Open settings",
    "menu_review": "Changes to review ({n})",
    "menu_quit": "Quit",
    "toast_title": "accessible-LINE",
    "toast_body": "{n} agent change(s) to review. Open the tray icon to approve.",
    "review_title": "Agent changes to review",
    "review_hint": "An agent widened these permissions. Sending is blocked until you approve.\n"
    "You can adjust the settings below first.",
    "approve_all": "Approve all",
    "approve_confirm": "Approve these {n} change(s)?\n\n{items}\n\nSending will be allowed again.",
    "approved": "Approved. Sending is allowed again.",
    "approve_stale": "config.json changed while you were deciding, so nothing was approved.\n"
    "Check the list again.",
    "general_title": "General",
    "send_enabled": "Allow sending messages",
    "dry_run_default": "Dry run by default (check only, do not send)",
    "auto_popout": "Auto pop out chats (LINE comes to the front once per chat)",
    "start_tray": "Start this tray icon with the MCP server",
    "message_prefix": "Message prefix",
    "max_length": "Max message length",
    "min_interval": "Min seconds between sends",
    "per_hour": "Max sends per hour",
    "advanced_title": "Advanced (bring LINE to the front)",
    "read_opens_chat": "Reading may open the chat",
    "switch_main_chat": "Allow switching the main window's chat",
    "subtitle": "What your AI agent may read and send in LINE",
    "chats_title": "Chats the agent may use",
    "chats_hint": "Click a Read / Send / Group cell to switch it.",
    "pick_from_line": "Pick from LINE…",
    "picker_title": "Pick chats from LINE",
    "picker_hint": "Chats LINE shows right now (its chat list and popped-out windows).\n"
    "Click to choose, then Add. Only names are read, never messages.",
    "picker_loading": "Reading LINE…",
    "picker_add": "Add",
    "picker_count": "{n} chats found. Not listed? Scroll LINE's chat list, or type the name.",
    "picker_empty": "No chats found. Open LINE's chat list, or type the name.",
    "picker_error": "Could not read LINE. Is it running, not minimized, on the Chats tab?",
    "already": "already added",
    "search": "Search",
    "cancel": "Cancel",
    "col_name": "Chat name",
    "col_read": "Read",
    "col_send": "Send",
    "col_group": "Group",
    "add": "Type a name…",
    "remove": "Remove",
    "add_prompt": "Exact chat name as LINE shows it:",
    "saved": "Saved automatically.",
    "reloaded": "config.json was changed elsewhere (maybe by an agent) and was reloaded.",
    "stale": "config.json was changed elsewhere (maybe by an agent) and was reloaded.\n"
    "Your last change was not saved: please make it again.",
    "invalid": "Some values are not valid: {keys}",
    "config_invalid": "config.json is not valid. Fix or delete it; this window reloads it.",
    "duplicate": "That chat is already in the list.",
    "error": "Something went wrong. Details are in tray.log.",
    "new_mark": "NEW  ",
}

ZH: dict[str, str] = {
    "app_title": "accessible-LINE 設定",
    "menu_open": "開啟設定",
    "menu_review": "待審核的變更 ({n})",
    "menu_quit": "結束",
    "toast_title": "accessible-LINE",
    "toast_body": "有 {n} 項 agent 變更待審核，請點 tray 圖示核准。",
    "review_title": "待審核的 agent 變更",
    "review_hint": "agent 擴大了以下權限，核准前無法傳送訊息。\n可以先在下方調整設定再核准。",
    "approve_all": "全部核准",
    "approve_confirm": "核准以下 {n} 項變更？\n\n{items}\n\n核准後就可以再傳送訊息。",
    "approved": "已核准，可以再傳送訊息。",
    "approve_stale": "你在確認時 config.json 又被修改了，所以這次沒有核准任何項目。\n請重新檢查清單。",
    "general_title": "一般",
    "send_enabled": "允許傳送訊息",
    "dry_run_default": "預設只檢查、不實際傳送 (dry run)",
    "auto_popout": "自動以個別視窗開啟聊天（每個聊天會讓 LINE 跳到前景一次）",
    "start_tray": "MCP server 啟動時一併啟動此 tray 圖示",
    "message_prefix": "訊息前綴",
    "max_length": "訊息長度上限",
    "min_interval": "兩次傳送最少間隔（秒）",
    "per_hour": "每小時最多傳送數",
    "advanced_title": "進階（會讓 LINE 跳到前景）",
    "read_opens_chat": "讀取時可開啟聊天",
    "switch_main_chat": "允許切換主視窗的聊天",
    "subtitle": "設定 AI agent 可以在 LINE 讀取與傳送什麼",
    "chats_title": "agent 可以使用的聊天",
    "chats_hint": "點「讀取 / 傳送 / 群組」格子即可切換。",
    "pick_from_line": "從 LINE 挑選…",
    "picker_title": "從 LINE 挑選聊天",
    "picker_hint": "以下是 LINE 目前顯示的聊天（聊天清單與個別視窗）。\n"
    "點選後按「加入」。只讀取名稱，不會讀取訊息內容。",
    "picker_loading": "正在讀取 LINE…",
    "picker_add": "加入",
    "picker_count": "找到 {n} 個聊天。沒看到？請在 LINE 捲動聊天清單，或手動輸入名稱。",
    "picker_empty": "沒有找到聊天。請打開 LINE 的聊天清單，或手動輸入名稱。",
    "picker_error": "讀不到 LINE。請確認 LINE 開著、沒有縮到最小，並在「聊天」分頁。",
    "already": "已在清單中",
    "search": "搜尋",
    "cancel": "取消",
    "col_name": "聊天名稱",
    "col_read": "讀取",
    "col_send": "傳送",
    "col_group": "群組",
    "add": "手動輸入…",
    "remove": "移除",
    "add_prompt": "輸入 LINE 顯示的完整聊天名稱：",
    "saved": "已自動儲存。",
    "reloaded": "config.json 在別處被修改（可能是 agent），已重新載入。",
    "stale": "config.json 在別處被修改（可能是 agent），已重新載入。\n剛才的修改沒有存到，請再改一次。",
    "invalid": "有些值不正確：{keys}",
    "config_invalid": "config.json 格式錯誤，請修正或刪除；此視窗會自動重新載入。",
    "duplicate": "這個聊天已在清單中。",
    "error": "發生錯誤，詳細資訊在 tray.log。",
    "new_mark": "新  ",
}


def ui_is_chinese() -> bool:
    if os.name != "nt":
        return False
    langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    return (langid & 0x3FF) == _LANG_CHINESE


_TABLE = ZH if ui_is_chinese() else EN


def t(key: str, **fmt: object) -> str:
    text = _TABLE.get(key) or EN[key]
    return text.format(**fmt) if fmt else text
