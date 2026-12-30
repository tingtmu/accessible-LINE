"""UI strings: Traditional Chinese when Windows' UI language is Chinese, else English."""

from __future__ import annotations

import ctypes
import os

_LANG_CHINESE = 0x04  # primary language id

EN: dict[str, str] = {
    "app_title": "accessible-LINE settings",
    "menu_open": "Open settings",
    "menu_review": "Check agent changes ({n})",
    "menu_quit": "Quit",
    "menu_version": "Version {v}",
    "version": "Version {v}",
    "toast_welcome": "accessible-LINE is ready. Add the chats your AI agent may read in the settings window. Sending needs the Send tick on a chat. An agent's first read of a chat pops it out and marks its messages read.",
    "toast_title": "accessible-LINE",
    "toast_body": "The AI agent changed {n} permission setting(s). Sending is paused, and newly added "
    "chats cannot be read, until you check them: click the accessible-LINE tray icon.",
    "review_title": "Please check: the AI agent changed permissions",
    "review_hint": "The AI agent gave itself more permissions. Until you approve, it cannot "
    "send messages or read the chats it gave itself.\nYou can change the settings below first, then approve.",
    "approve_all": "Approve all",
    "approve_confirm": "The AI agent made {n} change(s):\n\n{items}\n\nIf you approve, the agent "
    "keeps these permissions, and can send messages again and read chats it added.\nIf something looks wrong, choose "
    "\u201cNot now\u201d and change it in the settings first.",
    "approve_yes": "Approve",
    "approve_no": "Not now",
    "approved": "Approved. The permissions work now, and sending is allowed again.",
    "approve_stale": "config.json changed while you were deciding, so nothing was approved.\n"
    "Check the list again.",
    "general_title": "General",
    "send_enabled": "Allow sending messages",
    "dry_run_default": "Dry run by default (check only, do not send)",
    "auto_popout": "Auto pop out chats (LINE comes to the front once per chat)",
    "hand_back_focus": "After a pop out, give the screen back to the window you were using",
    "start_tray": "Start this tray icon with the MCP server",
    "redact_messages": "Hide likely secrets in messages from the AI agent (recommended)",
    "redact_off_confirm": "Turn off hiding of likely secrets?\n\nThe AI agent will then see "
    "message text and previews exactly as LINE shows them, including passwords, card numbers "
    "and keys that people post in your chats.",
    "redact_off_yes": "Turn off",
    "message_prefix": "Message prefix",
    "max_length": "Max message length",
    "min_interval": "Min seconds between sends",
    "per_hour": "Max sends per hour",
    "advanced_title": "Advanced (bring LINE to the front)",
    "advanced_hint": "Pop-outs wait until you are idle and mark the chat's messages read.\n"
    "The last two switch the main window's chat.",
    "read_opens_chat": "Reading may open the chat",
    "switch_main_chat": "Allow switching the main window's chat",
    "subtitle": "What your AI agent may read and send in LINE",
    "chats_title": "Chats the agent may use",
    "chats_hint": "Click a Read / Send / Group / Images cell to switch it. Click a chat's name or ○\n"
    "(or press Space) to select it for removal.",
    "pick_from_line": "Pick from LINE…",
    "picker_title": "Pick chats from LINE",
    "picker_hint": "Chats LINE shows right now (its chat list and popped-out windows).\n"
    "Click to choose, then Add. Only names are read, never messages.",
    "picker_loading": "Reading LINE…",
    "picker_add": "Add",
    "picker_add_n": "Add ({n})",
    "picker_select_all": "Select all",
    "picker_clear": "Clear",
    "picker_confirm": "Add {n} chat(s). The AI agent can read them.\n"
    'Also allow sending? Sending still needs "Allow sending messages" on, and keeps its limits.',
    "picker_read_only": "Read only",
    "picker_read_send": "Read and send",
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
    "col_attachments": "Images",
    "attachments_confirm": "Let the AI agent see photos, video covers and stickers in "
    "\u201c{name}\u201d?\n\nImages go to the AI provider as they are: passwords, ID cards and faces in "
    "them cannot be hidden. An image also shows the sender\u2019s name and picture, and sometimes "
    "message text.\n\nThe agent\u2019s app may keep a copy on this PC (Claude Code: in its .claude "
    "folder).",
    "attachments_yes": "Allow images",
    "attachments_need_read": "Turn on Read for this chat first.",
    "col_watch": "Watching",
    "watch_until": "until {time}",
    "watch_until_day": "until {date} {time}",
    "watch_replied": "replied {time}",
    "watch_replied_day": "replied {date} {time}",
    "watch_paused_chat_open": "chat in use",
    "watch_paused_line_minimized": "LINE minimized",
    "watch_paused": "paused",
    "add": "Type a name…",
    "remove": "Remove",
    "remove_n": "Remove ({n})",
    "remove_none": "Click the names of the chats to remove first.",
    "remove_confirm": "Remove these {n} chats? They can no longer be read or sent to.",
    "add_prompt": "Exact chat name as LINE shows it:",
    "saved": "Saved automatically.",
    "approve_scheduled": "Messages the AI agent schedules need my approval",
    "menu_scheduled": "Scheduled messages",
    "menu_scheduled_pending": "Scheduled messages ({n} to approve)",
    "toast_scheduled": "The AI agent scheduled {n} message(s) that wait for your approval: "
    "click this notification or the accessible-LINE tray icon.",
    "toast_watch_replied": "New message in {chat}.",
    "toast_watch_replied_many": "New messages in {n} chats.",
    "sched_open": "Scheduled messages…",
    "sched_open_pending": "Scheduled messages ({n} to approve)…",
    "tooltip_waiting": "{n} waiting for you",
    "sched_title": "Scheduled messages",
    "sched_hint": "Messages the AI agent scheduled, shown as they will be typed (with your "
    "message prefix).\nThis tray app sends them: keep it running. Finished ones stay for a day.",
    "sched_empty": "No scheduled messages.",
    "sched_inactive": "Another accessible-LINE tray app sends these messages.",
    "sched_invalid": "scheduled.json cannot be read, or a newer version wrote it: nothing can "
    "be changed here.",
    "sched_changed": "This message changed meanwhile; the list was reloaded. Check it again.",
    "sched_busy": "The list is busy; try again in a moment.",
    "sched_row": "{time}  →  {chat}  ·  {state}",
    "sched_more": "{n} lines in total: scroll to read all of it before you approve.",
    "sched_tries": "Tried {n} time(s); last reason: {code}",
    "sched_approve": "Approve",
    "sched_cancel": "Cancel message",
    "sched_approved": "Approved: it will be sent at its time.",
    "sched_cancelled": "Cancelled.",
    "st_pending_approval": "waiting for your approval",
    "st_scheduled": "scheduled",
    "st_sending": "sending",
    "st_sent": "sent",
    "st_failed": "not sent (failed)",
    "st_unknown": "may have been sent: check LINE",
    "st_cancelled": "cancelled",
    "st_missed": "not sent in time (missed)",
    "reset": "Restore defaults",
    "reset_confirm": "Put every setting back to its default?\n\nYour chat list stays as it is, "
    "and so do “Allow sending messages” and auto pop out (a reset never turns them on). "
    "Dry run, hiding likely secrets (back on), the message prefix, the limits, the tray icon, "
    "the text size and the Advanced switches go back to their defaults: check them afterwards.",
    "reset_yes": "Restore defaults",
    "reset_done": "Settings restored to defaults. Your chat list was kept.",
    "reloaded": "config.json was changed elsewhere (maybe by an agent) and was reloaded.",
    "stale": "config.json was changed elsewhere (maybe by an agent) and was reloaded.\n"
    "Your last change was not saved: please make it again.",
    "invalid": "Some values are not valid: {keys}",
    "config_invalid": "config.json is not valid. Fix or delete it; this window reloads it.",
    "duplicate": "That chat is already in the list.",
    "name_too_long": "That chat name is too long (at most {n} characters).",
    "error": "Something went wrong. Details are in tray.log.",
    "new_mark": "NEW  ",
    "text_size": "Text size",
    "size_small": "Small",
    "size_medium": "Medium",
    "size_large": "Large",
    "size_xlarge": "Extra large",
    "chg_with_time": "{text}  ({time})",
    "chg_chat_read": "The AI agent allowed reading the chat \u201c{name}\u201d",
    "chg_chat_send": "The AI agent allowed sending messages to the chat \u201c{name}\u201d",
    "chg_chat_group": "The AI agent marked \u201c{name}\u201d as a group chat, so it can be used",
    "chg_send_enabled": "The AI agent turned on sending messages",
    "chg_read_opens_chat": "The AI agent allowed reading to open chats in LINE "
    "(LINE comes to the front)",
    "chg_switch_main_chat": "The AI agent allowed switching the chat in LINE's main window "
    "(LINE comes to the front)",
    "chg_auto_popout": "The AI agent turned on opening chats in their own window "
    "(LINE comes to the front once per chat, then the screen is handed back to you)",
    "chg_prefix": "The AI agent changed the text put in front of every message "
    "(now: \u201c{now}\u201d)",
    "chg_prefix_empty": "The AI agent changed the text put in front of every message (now: none)",
    "chg_dry_run_default": "The AI agent turned off \u201ccheck only, do not send\u201d, "
    "so messages are really sent",
    "chg_max_length": "The AI agent raised the longest message allowed",
    "chg_max_length_values": "The AI agent raised the longest message allowed "
    "(was {was}, now {now} characters)",
    "chg_per_hour": "The AI agent raised the hourly sending limit",
    "chg_per_hour_values": "The AI agent raised the hourly sending limit "
    "(was {was}, now {now} messages per hour)",
    "chg_min_interval": "The AI agent shortened the wait between two messages",
    "chg_min_interval_values": "The AI agent shortened the wait between two messages "
    "(was {was}, now {now} seconds)",
    "menu_update": "Update to {v}\u2026",
    "update_available": "Version {v} is available.",
    "update_button": "Update\u2026",
    "updating": "Updating\u2026",
    "update_check": "Check for updates once a day",
    "update_title": "Update accessible-LINE",
    "update_confirm": "Update accessible-LINE from {old} to {v}?\n\nuv ({uv}) downloads the new "
    "version from PyPI into a new folder; the one in use is not changed. The settings app then "
    "restarts as {v}.\n\nYour AI agents keep using {old} until you restart them.",
    "update_yes": "Update",
    "update_no": "Not now",
    "update_manual": "Version {v} is available.\n\nThis copy cannot update itself safely. Close "
    "your AI agents and this app (Quit), then run:\n\n{cmd}",
    "update_uvx_restart": "Version {v} is available.\n\nuv was not found, so this app cannot "
    "update itself. Restart your AI agents: uvx then starts the newest version.",
    "update_close": "Close",
    "toast_updated": "accessible-LINE was updated to {v}. Restart your AI agents to use it.",
    "toast_update_failed": "The update did not work. Nothing was changed; details are in tray.log.",
    "toast_update_stalled": "The new version has not started yet. This app quits once it "
    "runs; details are in tray.log.",
}

ZH: dict[str, str] = {
    "app_title": "accessible-LINE 設定",
    "menu_open": "開啟設定",
    "menu_review": "查看 agent 變更 ({n})",
    "menu_quit": "結束",
    "menu_version": "版本 {v}",
    "version": "版本 {v}",
    "toast_welcome": "accessible-LINE 已就緒。請在設定視窗加入 AI agent 可以讀取的 LINE 聊天；傳送仍需在該聊天勾選「傳送」。agent 第一次讀取某個聊天時會把它彈出成視窗，並讓其訊息變成已讀。之後可隨時從開始功能表或桌面再開啟。",
    "toast_title": "accessible-LINE",
    "toast_body": "AI agent 變更了 {n} 項權限設定。在你確認前會暫停傳送訊息，新開放的聊天也不能讀取，"
    "請點 accessible-LINE 的 tray 圖示查看。",
    "review_title": "請確認：AI agent 變更了權限",
    "review_hint": "AI agent 擴大了自己的權限，在你核准前，它無法傳送訊息，也不能讀取它自己加入的聊天。\n"
    "可以先在下方調整設定，再按核准。",
    "approve_all": "全部核准",
    "approve_confirm": "AI agent 做了以下 {n} 項變更：\n\n{items}\n\n核准後，agent 會保有這些權限，"
    "可以再傳送訊息，也能讀取它加入的聊天。\n如果有不對的地方，請按「先不要」，先在設定裡改掉。",
    "approve_yes": "核准",
    "approve_no": "先不要",
    "approved": "已核准，這些權限已生效，可以再傳送訊息。",
    "approve_stale": "你在確認時 config.json 又被修改了，所以這次沒有核准任何項目。\n請重新檢查清單。",
    "general_title": "一般",
    "send_enabled": "允許傳送訊息",
    "dry_run_default": "預設只檢查、不實際傳送 (dry run)",
    "auto_popout": "自動以個別視窗開啟聊天（每個聊天會讓 LINE 跳到前景一次）",
    "hand_back_focus": "開啟聊天視窗後，把畫面還給你原本在用的視窗",
    "start_tray": "MCP server 啟動時一併啟動此 tray 圖示",
    "redact_messages": "對 AI agent 隱藏訊息中疑似機密的內容（建議開啟）",
    "redact_off_confirm": "要關閉「隱藏疑似機密」嗎？\n\n關閉後，AI agent 會看到 LINE 顯示的原始訊息與預覽，"
    "包括別人在聊天中貼出的密碼、信用卡號和金鑰。",
    "redact_off_yes": "關閉",
    "message_prefix": "訊息前綴",
    "max_length": "訊息長度上限",
    "min_interval": "兩次傳送最少間隔（秒）",
    "per_hour": "每小時最多傳送數",
    "advanced_title": "進階（會讓 LINE 跳到前景）",
    "advanced_hint": "彈出視窗會等你閒置時才進行，並讓該聊天的訊息變成已讀。\n"
    "後兩項會切換主視窗的聊天。",
    "read_opens_chat": "讀取時可開啟聊天",
    "switch_main_chat": "允許切換主視窗的聊天",
    "subtitle": "設定 AI agent 可以在 LINE 讀取與傳送什麼",
    "chats_title": "agent 可以使用的聊天",
    "chats_hint": "點「讀取 / 傳送 / 群組 / 看圖片」格子即可切換。\n點聊天名稱或 ○（或按空白鍵）可選取要移除的聊天。",
    "pick_from_line": "從 LINE 挑選…",
    "picker_title": "從 LINE 挑選聊天",
    "picker_hint": "以下是 LINE 目前顯示的聊天（聊天清單與個別視窗）。\n"
    "點選後按「加入」。只讀取名稱，不會讀取訊息內容。",
    "picker_loading": "正在讀取 LINE…",
    "picker_add": "加入",
    "picker_add_n": "加入（{n}）",
    "picker_select_all": "全選",
    "picker_clear": "清除",
    "picker_confirm": "加入 {n} 個聊天，AI agent 可以讀取。\n"
    "也要允許傳送嗎？傳送仍須開啟「允許傳送訊息」，並受原本的限制。",
    "picker_read_only": "只讀取",
    "picker_read_send": "讀取並傳送",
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
    "col_attachments": "看圖片",
    "attachments_confirm": "要讓 AI agent 看「{name}」裡的照片、影片封面和貼圖嗎？\n\n圖片會原樣送到 AI "
    "服務商：圖中的密碼、證件和人臉無法隱藏。圖片也會帶到傳送者的名稱和大頭貼，有時還有訊息文字。\n\n"
    "agent 的程式可能會在這台電腦留一份副本（Claude Code：在 .claude 資料夾）。",
    "attachments_yes": "允許看圖片",
    "attachments_need_read": "請先開啟這個聊天室的「讀取」。",
    "col_watch": "監看中",
    "watch_until": "到 {time}",
    "watch_until_day": "到 {date} {time}",
    "watch_replied": "已回覆 {time}",
    "watch_replied_day": "已回覆 {date} {time}",
    "watch_paused_chat_open": "聊天使用中",
    "watch_paused_line_minimized": "LINE 已最小化",
    "watch_paused": "暫停",
    "add": "手動輸入…",
    "remove": "移除",
    "remove_n": "移除（{n}）",
    "remove_none": "請先點選要移除的聊天名稱。",
    "remove_confirm": "移除這 {n} 個聊天？它們將無法再被讀取或傳送。",
    "add_prompt": "輸入 LINE 顯示的完整聊天名稱：",
    "saved": "已自動儲存。",
    "approve_scheduled": "AI agent 排程的訊息需要我核准",
    "menu_scheduled": "排程訊息",
    "menu_scheduled_pending": "排程訊息（{n} 則待核准）",
    "toast_scheduled": "AI agent 排程了 {n} 則訊息，等你核准：請點這則通知或 accessible-LINE 的 tray 圖示。",
    "toast_watch_replied": "{chat} 有新訊息。",
    "toast_watch_replied_many": "{n} 個聊天有新訊息。",
    "sched_open": "排程訊息…",
    "sched_open_pending": "排程訊息（{n} 則待核准）…",
    "tooltip_waiting": "{n} 項待處理",
    "sched_title": "排程訊息",
    "sched_hint": "AI agent 排程的訊息，顯示為實際會打出的文字（含訊息前綴）。\n"
    "由這個 tray app 送出：請讓它保持執行。已結束的會保留一天。",
    "sched_empty": "沒有排程訊息。",
    "sched_inactive": "另一個 accessible-LINE tray app 負責送出這些訊息。",
    "sched_invalid": "無法讀取 scheduled.json，或它由較新版本寫入：這裡無法做任何變更。",
    "sched_changed": "這則訊息剛剛有變動，清單已重新載入。請再確認一次。",
    "sched_busy": "清單忙碌中，請稍後再試。",
    "sched_row": "{time}  →  {chat}  ·  {state}",
    "sched_more": "共 {n} 行：核准前請捲動看完全部內容。",
    "sched_tries": "已嘗試 {n} 次；最後原因：{code}",
    "sched_approve": "核准",
    "sched_cancel": "取消這則訊息",
    "sched_approved": "已核准：會在預定時間送出。",
    "sched_cancelled": "已取消。",
    "st_pending_approval": "等你核准",
    "st_scheduled": "已排程",
    "st_sending": "傳送中",
    "st_sent": "已送出",
    "st_failed": "未送出（失敗）",
    "st_unknown": "可能已送出：請到 LINE 確認",
    "st_cancelled": "已取消",
    "st_missed": "未在時限內送出（missed）",
    "reset": "恢復預設值",
    "reset_confirm": "要把所有設定恢復成預設值嗎？\n\n聊天清單會保留不變。"
    "「允許傳送訊息」和自動以個別視窗開啟聊天維持目前的狀態（恢復預設值不會把它們打開）。"
    "「預設只檢查、不實際傳送」、隱藏疑似機密（會重新打開）、訊息前綴、各項上限、tray 圖示、文字大小和進階選項會恢復預設值：之後請檢查一下。",
    "reset_yes": "恢復預設值",
    "reset_done": "設定已恢復成預設值，聊天清單已保留。",
    "reloaded": "config.json 在別處被修改（可能是 agent），已重新載入。",
    "stale": "config.json 在別處被修改（可能是 agent），已重新載入。\n剛才的修改沒有存到，請再改一次。",
    "invalid": "有些值不正確：{keys}",
    "config_invalid": "config.json 格式錯誤，請修正或刪除；此視窗會自動重新載入。",
    "duplicate": "這個聊天已在清單中。",
    "name_too_long": "聊天名稱太長（最多 {n} 個字元）。",
    "error": "發生錯誤，詳細資訊在 tray.log。",
    "new_mark": "新  ",
    "text_size": "文字大小",
    "size_small": "小",
    "size_medium": "中",
    "size_large": "大",
    "size_xlarge": "特大",
    "chg_with_time": "{text}  ({time})",
    "chg_chat_read": "AI agent 允許讀取聊天「{name}」",
    "chg_chat_send": "AI agent 允許傳送訊息到聊天「{name}」",
    "chg_chat_group": "AI agent 把「{name}」設為群組聊天，讓它可以被使用",
    "chg_send_enabled": "AI agent 開啟了傳送訊息功能",
    "chg_read_opens_chat": "AI agent 允許讀取時開啟 LINE 的聊天（LINE 會跳到前景）",
    "chg_switch_main_chat": "AI agent 允許切換 LINE 主視窗的聊天（LINE 會跳到前景）",
    "chg_auto_popout": "AI agent 開啟了自動以個別視窗開啟聊天（每個聊天 LINE 會跳到前景一次，之後把畫面還給你）",
    "chg_prefix": "AI agent 修改了每則訊息前面加上的文字（現在是「{now}」）",
    "chg_prefix_empty": "AI agent 修改了每則訊息前面加上的文字（現在沒有）",
    "chg_dry_run_default": "AI agent 關閉了「預設只檢查、不實際傳送」，訊息會真的送出",
    "chg_max_length": "AI agent 調高了訊息長度上限",
    "chg_max_length_values": "AI agent 調高了訊息長度上限（{was} → {now} 字）",
    "chg_per_hour": "AI agent 調高了每小時可傳送的訊息上限",
    "chg_per_hour_values": "AI agent 調高了每小時可傳送的訊息上限（{was} → {now} 則）",
    "chg_min_interval": "AI agent 縮短了兩則訊息之間的等待時間",
    "chg_min_interval_values": "AI agent 縮短了兩則訊息之間的等待時間（{was} → {now} 秒）",
    "menu_update": "更新到 {v}\u2026",
    "update_available": "有新版本 {v}。",
    "update_button": "更新\u2026",
    "updating": "更新中\u2026",
    "update_check": "每天檢查一次更新",
    "update_title": "更新 accessible-LINE",
    "update_confirm": "要把 accessible-LINE 從 {old} 更新到 {v} 嗎？\n\nuv（{uv}）會從 PyPI "
    "下載新版到新的資料夾，正在使用的版本不會被改動。接著設定 app 會以 {v} 重新啟動。\n\n"
    "你的 AI agent 在重新啟動前會繼續使用 {old}。",
    "update_yes": "更新",
    "update_no": "先不要",
    "update_manual": "有新版本 {v}。\n\n這個安裝方式無法安全地自動更新。請先關閉你的 AI agent "
    "和這個 app（結束），再執行：\n\n{cmd}",
    "update_uvx_restart": "有新版本 {v}。\n\n找不到 uv，所以這個 app 無法自動更新。請重新啟動"
    "你的 AI agent：uvx 會啟動最新版本。",
    "update_close": "關閉",
    "toast_updated": "accessible-LINE 已更新到 {v}。請重新啟動你的 AI agent 以使用新版。",
    "toast_update_failed": "更新沒有成功，沒有任何東西被改動；詳細資訊在 tray.log。",
    "toast_update_stalled": "新版本還沒有啟動。它一啟動，這個 app 就會結束；詳細資訊在 tray.log。",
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
