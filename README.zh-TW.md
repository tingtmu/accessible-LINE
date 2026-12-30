# accessible-LINE

[English](README.md) | 繁體中文

本文譯自英文版 [README.md](README.md)；兩者內容不一致時，以英文版為準。

一個本機 **MCP server**，讓 AI agent（Claude Code、Codex、Gemini CLI、Cursor、VS Code……）
在 Windows 上讀取並傳送 **LINE 電腦版**的訊息。它透過 **Windows UI Automation**（螢幕報讀
軟體使用的同一套無障礙 API）運作（LINE PC 26.6 以上）。

- **在背景運作**：絕不移動你的滑鼠、絕不按你鍵盤上的鍵、絕不碰你的剪貼簿。傳送訊息時，只會
  把視窗訊息（window message）送到 LINE 自己的視窗。焦點方面有一個例外：彈出尚未開啟的聊天室
  （`auto_popout`，預設開啟）會讓 LINE 跳到前景一次（詳見下文）。
- **允許清單（allowlist）**：agent 只看得到你列在 `config.json` 裡的聊天室（這台電腦上所有 agent 共用同一份）。其他聊天室的
  名稱和訊息絕不會離開這個 server。
- **設定一目了然**：所有設定都在一個人看得懂的 `config.json` 裡，你可以在一個小小的
  **設定 app（系統匣圖示）** 中檢視與修改（也在那裡核准 agent 的變更）；`get_status` 會列出
  全部設定；每一次變更（不論是你或 agent 做的）都會記入稽核紀錄。

> ⚠️ **免責聲明。** 這是非官方工具，與 LINE 無關。LINE 的使用條款（第 15 條）禁止
> 「使用 BOT、作弊工具或其他技術手段」操作服務；自動化可能讓你的帳號面臨風險。請少量使用、
> 只用在你自己的帳號上，並自負風險。

## 安裝
**讓你的 agent 幫你設定。** 把下面這行貼給你的 AI agent（Claude Code、Codex……）：

> Read https://github.com/tingtmu/accessible-LINE/blob/main/docs/AGENT-SETUP.md and set up accessible-line-mcp by following it.

它會安裝並註冊 server；之後你在設定 app 中選擇它可以看到哪些聊天室。你也可以手動來：

需求：Windows 10/11、執行中的 LINE 電腦版 26.6 以上（它的視窗可以在其他視窗後面，但不能
最小化）、[uv](https://docs.astral.sh/uv/)。

它已在 PyPI 上，名稱是 `accessible-line-mcp`：`uvx accessible-line-mcp` 不需要 clone 就能
執行（見下方〈連接 agent〉）。若要開發它，或執行一份 checkout：

```powershell
git clone https://github.com/tingtmu/accessible-LINE
cd accessible-LINE
uv sync
```

### 支援的 LINE 版本
已用 LINE 電腦版 **26.6** 和 **26.7**（build 26.6.0.4004 和 26.7.0.4043）測試。`get_status` 會顯示
`line.version`（從 `LINE.exe` 的檔案版本讀取）和 `line.support`：`supported`、`untested`
（其他版本，附警告）或 `unknown`。版本絕不會擋住任何工具。真正保護你的是版面檢查：LINE 的
視窗是靠 class name 和結構找到的，工具只會對預期部件全部找到的視窗動作。如果找不到（例如
LINE 更新之後），它會**安全地失敗（fail closed）**：什麼都不讀、什麼都不打，錯誤通常是
`ui_not_recognized` 或 `chat_list_unavailable`（聊天面板改變也可能顯示為 `switch_disabled`
或 `not_visible`）。主視窗本身無法辨識時，`get_status` 會顯示
`main_window: "unrecognized"`。請執行 `uv run accessible-line-inspect`，並在 issue 中回報
已遮蔽的輸出。

### 支援的 LINE 介面語言
只支援**英文**和**繁體中文（zh-TW）**的 LINE 介面。尋找 LINE 視窗不靠文字，但有些結果（例如
`media` 和回覆）是從 LINE 顯示的字詞讀出來的，各語言不同。

### 第一次啟動與設定檔
第一次啟動會建立 `%USERPROFILE%\.accessible-line\config.json`，其中沒有允許任何聊天室。請在設定
app 中加入聊天室，或用 LINE 顯示的確切名稱寫進去（例如 `Keep Memo` 或 `Keep筆記`）：

```json
{ "chats": [ { "name": "Keep Memo", "read": true, "send": false } ] }
```

**所有 agent 共用一份設定。** 所有狀態都在同一個資料夾 `%USERPROFILE%\.accessible-line\`
（根目錄放 `config.json` 和 `update.json`；`state\` 放 `audit.jsonl`、`scheduled.json`、
`watches.json`、`tray.log` 和 `shortcuts.json`）。這台電腦上的每個 agent（Claude 桌面版、Claude Code、
Codex……）和設定 app 看到的是同一份允許清單、稽核紀錄（所以只有一個速率限制）、排程訊息和
監看。（Claude 桌面版是 MSIX 套件，它啟動的 server 會拿到 `%APPDATA%` 和 `%LOCALAPPDATA%`
的私有副本；使用者設定檔資料夾則不會被虛擬化。）

所有設定請見 [config.example.json](config.example.json)。可用 `ACCESSIBLE_LINE_CONFIG`
覆寫路徑（此時 `scheduled.json`、`watches.json` 和 `tray.log` 會放在那個檔案旁邊）。稽核紀錄在
`%USERPROFILE%\.accessible-line\state\audit.jsonl`（覆寫：`ACCESSIBLE_LINE_AUDIT`）。它絕不包含
訊息文字。超過 5 MB 就會輪替，並保留最近三個舊檔。

**從 2.5.x 升級。** 2.6 第一次啟動時，會把你真正的設定和狀態從 `%APPDATA%\accessible-line` 與
`%LOCALAPPDATA%\accessible-line` 一次性搬進上面的資料夾。Claude 桌面版的私有副本會被刪除（只有在
沒有真正的設定時才使用它的 `config.json`）；速率限制會忘記已刪除稽核紀錄中的傳送（最多一小時）。
如果 2.5.x 的設定又出現，`get_status` 會回報 `config_warning: "legacy_config_present"`：代表某個
agent 還在跑舊版 server。**更新後請重新啟動每一個 agent**，讓它們都跑同一個版本。使用 `uvx` 時，
Claude 桌面版的 uv 快取也是私有的，所以系統匣的一鍵更新只會更新啟動該系統匣的那個 host 的環境。

## 連接 agent
以下範例用 `uvx` 執行 PyPI 版本。若要改為執行 clone，請把 `"uvx", ["accessible-line-mcp"]`
換成 `"uv", ["run", "--project", "C:\\path\\to\\accessible-LINE", "accessible-line-mcp"]`。

**Claude Code**
```powershell
claude mcp add line --scope user -- uvx accessible-line-mcp
```
（在這個 repo 裡，附帶的 `.mcp.json` 已經註冊了這份 checkout。）

**Codex CLI**（`~/.codex/config.toml`；在這個 repo 裡，信任（trust）這個專案後，
`.codex/config.toml` 就會註冊這份 checkout）
```toml
[mcp_servers.line]
command = "uvx"
args = ["accessible-line-mcp"]
startup_timeout_sec = 60
tool_timeout_sec = 120
```
已於 2026-12-19 用 codex-cli 0.179.0 的無頭模式（`codex exec`）測試。
- Codex 只會把一組固定的環境變數（PATH、APPDATA、LOCALAPPDATA……）傳給 MCP server（server 找檔案已不再需要它們）。要使用
  `ACCESSIBLE_LINE_CONFIG` 或 `ACCESSIBLE_LINE_AUDIT`，請加上
  `env_vars = ["ACCESSIBLE_LINE_CONFIG", "ACCESSIBLE_LINE_AUDIT"]`。
- 除非工具標為唯讀，或同時標為非 destructive 且不對外（closed-world），Codex 呼叫工具前
  都會先問你。在這裡就是 `send_message`、`schedule_message`、`update_settings` 和
  `set_chat_permission`；讀取不必詢問。在 `codex exec` 中沒有人能
  回答，所以這些呼叫會失敗（「interactive approval is unavailable in exec mode」）。若要讓無頭
  執行能傳送，請只核准這一個工具：
  ```toml
  [mcp_servers.line.tools.send_message]
  approval_mode = "approve"
  ```
- `startup_timeout_sec`（預設 10）留時間給第一次 `uvx` 下載；`tool_timeout_sec`（預設 60）是給需要捲動的較慢 `read_messages`，或第一次使用
  `auto_popout` 的情況。

**Gemini CLI**（`~/.gemini/settings.json`）、**Cursor**（`~/.cursor/mcp.json`）
```json
{ "mcpServers": { "line": { "command": "uvx", "args": ["accessible-line-mcp"] } } }
```

**VS Code**（`.vscode/mcp.json`）
```json
{ "servers": { "line": { "type": "stdio", "command": "uvx", "args": ["accessible-line-mcp"] } } }
```

## 狀態
讀取（M1）與傳送（M2）。請見 [ROADMAP.md](ROADMAP.md)。

| 工具 | 功能 |
|---|---|
| `get_status` | 設定（含允許清單和等待你審查的 agent 變更）、config／稽核紀錄路徑、LINE 狀態、什麼擋住了傳送 |
| `list_allowed_chats` | 聊天列表中看得到的允許清單聊天室（未讀數、預覽）。**不會**把任何訊息標為已讀 |
| `read_messages(chat_name, limit, since, until)` | 允許清單中某個聊天室的最新訊息，或某幾天的訊息（最多 300 則；彈出的聊天室或主視窗的聊天室會捲動以讀取較舊的訊息） |
| `search_messages(chat_name, keyword, limit, context)` | 用 LINE 自己的搜尋，在一個聊天室中找出含關鍵字的訊息（最多 20 筆，由新到舊，各附前後的訊息） |
| `view_attachment(chat_name, attachment_number)` | 一張照片、影片封面或貼圖的圖片，僅限你開啟「看圖片」的聊天室 |
| `send_message(chat_name, text, dry_run)` | 傳送訊息（可多行）到允許傳送的聊天室 |
| `schedule_message(chat_name, text, send_at, window_minutes)` | 排程稍後傳送的訊息；由系統匣 app 送出（預設需要你核准） |
| `list_scheduled_messages` / `cancel_scheduled_message(id)` | 查看或取消排程訊息 |
| `watch_chat(chat_name, hours)` / `list_watches(wait_seconds)` / `cancel_watch(watch_id)` | 聊天收到下一則訊息時由系統匣 app 通知；不顯示內容，請用 `read_messages` 讀取 |
| `update_settings(changes)` | 變更設定（回傳差異；放寬權限的變更會標記起來等你審查） |
| `set_chat_permission(chat_name, read, send, remove)` | 編輯允許清單 |

每個工具都回傳結構化輸出：client 會拿到每個工具的 `outputSchema` 和 `structuredContent`
結果，只讀文字的 client 也會拿到同一份 JSON 文字。未知或不適用的欄位會省略。

**把你要用的聊天室彈出來。** `read_messages` 和 `send_message` 只能用在已彈出成獨立視窗的
聊天室（把它從 LINE 拖出來，或把 LINE 的聊天室顯示選項設為「個別視窗」），或已經開在 LINE
主視窗中的聊天室。在背景把 LINE 切換到另一個聊天室是做不到的：那會把 LINE 帶到前景。所以
切換功能預設關閉。如果你把 `read_opens_chat` 和 `switch_main_chat` 都設為 `true`，
`read_messages` 會在主視窗開啟該聊天室，這會把 LINE 帶到前景、**把其中的訊息標為已讀**
（對方會看到「已讀」），並讓那個聊天室保持開啟。傳送絕不切換聊天室。

**或讓它幫你彈出聊天室（`auto_popout`，預設開啟；可在設定 app 中關閉）。** 沒有開著的聊天室會用你自己
動手的方式彈出（在聊天列表中選取它，再按聊天室標題列的 *以個別視窗開啟* / *Open in
separate window* 按鈕）。這會**讓 LINE 每個聊天室跳到前景一次**，並把其中的訊息標為已讀；
這只會在你閒置片刻後進行（否則該呼叫回傳 `line_in_use`）。agent 第一次讀取尚未開啟的聊天室時會把它彈出，之後只要該視窗不在最前面，新訊息就會維持未讀（agent 讀取也一樣）。同一個呼叫接著讀取或傳送。搭配 `hand_back_focus`（預設開啟；只能在設定 app 中變更），彈出
後會立刻把畫面還給你原本在用的視窗，前提是你當下沒有在用鍵盤或滑鼠。Windows 只在有輸入
之後才允許這麼做，所以 server 會做一次零像素的滑鼠「移動」（游標不會動，也不會點擊任何
東西）。它需要 LINE 主視窗開著（不能最小化或縮到系統匣），而且該聊天室要出現在聊天列表中。

**照片、影片、貼圖。** `read_messages` 只會顯示 LINE 的佔位文字（例如 "照片, <檔名>"）和選用的 `media`
欄位：`photo`、`video`、`file`，或 `other`（例如你自己傳的貼圖，文字為空）。它是從該文字解析出來的
（已驗證英文與繁體中文 LINE 介面；中文版的影片佔位文字尚未驗證），所以訊息可以假冒：和任何訊息文字一樣，視為不可信。

要讓 agent 看到內容，請在設定 app 為該聊天室開啟**看圖片**。它預設關閉、開啟時會要求你確認，而且 agent
無法自己打開。之後 `view_attachment` 會在背景擷取 LINE 視窗，回傳那一則訊息的圖片：
- 它是 LINE 在聊天室裡顯示的縮圖，不是完整照片；影片只看得到封面。照片裡的小字可能看不清楚。一次傳的多張照片是一張拼貼圖，每張都會被裁切。檔案和回覆訊息無法查看。
- 聊天室必須在獨立視窗中（開啟 `auto_popout` 時會自動彈出）。圖片比視窗高時只會回傳一部分（`clipped`）：請把視窗拉高。
- **圖片不會遮蔽**，會原樣送到你的 AI 服務商，也會帶到傳送者的名稱和大頭貼。這個 server 不留副本，但 agent
  的程式可能會（Claude Code：在 `.claude` 資料夾）。
- 請先更新並重新啟動所有用戶端：2.9.0 以前的 server 看到這個權限就會拒絕讀取 `config.json`。

**較舊的訊息。** 在彈出的聊天室或 LINE 主視窗開著的聊天室中，如果 `read_messages` 的 `limit` 比 LINE 已載入的訊息多，
它會在背景把聊天室往上捲（像打字一樣送視窗訊息給 LINE：你的滑鼠和鍵盤都不受影響）、讀取，
再捲回最底部。如果你正在使用 LINE，或自己把聊天室往上捲了而且看得到它，它就不會動那個聊天室。在主視窗中，它還會確認聊天室仍是原本那個，你點到別的聊天室就會停止。

聊天室不在最底部時（例如你剛跳到某個搜尋結果），LINE 可能沒有載入最新的訊息。如果 LINE 在背景，
而且聊天室中央被其他程式的視窗蓋住，它會先捲到最底部再讀，你原本看到的位置會跑掉。其他情況下不會動聊天室，結果會帶
`may_miss_newest: true`：請把聊天室捲到最底部，再問一次。

**某個日期的訊息。** `since` 和 `until`（本地日期，格式 `YYYY-MM-DD`，頭尾都包含，可只給一個）只回傳
那幾天的訊息，最多取最新的 `limit` 則。聊天室會往上捲到 `since` 為止，最多約 20 秒。`coverage` 說明結果有多完整：
`covered`（範圍內全部，`undated` 除外）、`history_start`（這台電腦的 LINE 沒有更舊的訊息）、`limit_reached`
（可能還有更多：請提高 `limit`）或 `not_reached`（可能有缺漏）。`oldest_loaded` 是這次讀到多久以前。
日期不確定的訊息不會回傳，但會計入 `undated`。日期太久遠時，請自己把聊天室往上捲到那天再問一次；要讀最近幾天時，聊天室必須在最底部（或如上所述被蓋住）。

**關鍵字搜尋。** `search_messages` 會在背景使用該聊天室獨立視窗裡的搜尋列（開啟 `auto_popout` 時會先幫你彈出）：
打開搜尋列、輸入關鍵字、從最新的一筆往舊的逐筆找，最後關閉搜尋列並捲回最底部。
- **LINE 的搜尋會漏掉一些訊息**，所以「沒有結果」不代表沒有這則訊息。如果大概知道日期，請改讀那幾天的訊息。
- 不分大小寫。英文從字首開始比對（"rep" 找得到 "report"），中文則任何位置都可以。
- 你正在使用 LINE、把該聊天室往上捲了、開著它的搜尋列，或輸入框裡有草稿時，它什麼都不做。
- 很久以前的結果可能讓聊天室停在舊訊息（`chat_not_restored: true`）：請自己捲到最底部。
- 結果和其他訊息一樣會遮蔽；只出現在被遮蔽的機密裡的結果會略去。稽核紀錄不會記下關鍵字。

## 設定 app（系統匣圖示）
MCP server 第一次執行時會啟動一個小小的系統匣圖示（`accessible-line-settings`）。點它就能
查看並變更每一項設定和聊天室允許清單，並**核准 agent 的變更**（*全部核准* / *Approve
all*）。變更會自動儲存。要加入聊天室，請用 *從 LINE 挑選… / Pick from LINE…*：它會列出
LINE 目前顯示的聊天室（聊天列表和已彈出的視窗；只有名稱，絕不含訊息），附搜尋框，並標出
群組。當 agent 放寬自己的權限時，Windows 通知會告訴你有幾項變更等待審查（絕不顯示聊天室
名稱）。你也可以自己啟動它：`uv run accessible-line-settings`（或 `uvx --from
accessible-line-mcp accessible-line-settings`）。如果不想要它，可以在 app 中關閉 `start_tray`。

**開始功能表和桌面捷徑。** MCP server 第一次啟動系統匣時，會在開始功能表和桌面加上
`accessible-LINE` 捷徑，讓你在結束系統匣後還能再打開設定（在開始功能表搜尋
「accessible-LINE」）。如果還沒有允許任何聊天室，設定視窗也會開啟一次（不搶焦點），並附一則
簡短通知。不想要的捷徑直接刪掉即可：不會再被建立。系統匣在選單和視窗標題下方顯示版本。
使用 `uvx` 時，捷徑指向 uv 的快取：`uv cache clean` 之後它會失效，直到下一次 agent 工作階段
修復它；`uv tool install accessible-line-mcp` 會給你一個穩定的捷徑。設定了
`ACCESSIBLE_LINE_CONFIG` 時不會建立捷徑（捷徑無法帶著這個變數）。要移除所有東西，請刪除
這兩個捷徑和 `%USERPROFILE%\.accessible-line`。

- app 會儲存到它顯示給你的那份檔案上。如果視窗開著時 agent 變更了 `config.json`，視窗會
  重新載入，並把新的審查項目標為新的；*全部核准* 會先列出完整清單請你確認。
- **更新：** 系統匣每天啟動時會向 PyPI 查詢一次最新版本（一個 HTTPS 請求；不會送出任何關於
  你或你的聊天室的資料）。可在設定視窗中關閉 *每天檢查一次更新*。有新版本時，系統匣選單和
  設定視窗會提供 *更新到 X.Y.Z…*。使用 `uvx` 時，點一下就會讓 uv 在新資料夾建置新版本（不動
  正在使用的版本），並以新版本重新啟動系統匣；你的 agent 會繼續用舊版本，直到你重新啟動它們。
  其他安裝方式（`uv tool install`、clone、pip）會顯示要在關閉 agent 並結束系統匣後執行的指令：
  在 Windows 上，趁它們執行時就地升級可能會弄壞安裝。固定版本的 client 指令，例如
  `uvx accessible-line-mcp@2.2.0`，會停留在那個版本（而且每次 agent 啟動都會帶回那個版本的
  系統匣）：拿掉版本號才能跟著更新。一鍵更新需要 uv 的獨立安裝版
  （`%USERPROFILE%\.local\bin\uv.exe`）；否則系統匣會告訴你該怎麼做。
- **手動升級：** 結束系統匣（按右鍵 > *結束* / *Quit*）、更新，然後重新啟動你的 agent。
  1.0.x 的 server 讀不了 1.1 的 `config.json`（有新的鍵），會回報 `config_invalid`。

## 傳送
你傳送的訊息是**真的**：聊天室裡每個人都看得到。在你允許之前，任何聊天室都不能傳送：請在設定 app 或
`config.json` 中對該聊天室設定 `"send": true`（`send_enabled` 預設開啟；關閉它會封鎖所有傳送）。

- **運作方式：** server 以視窗訊息（`PostMessage`）送到 LINE 自己的視窗：先在 LINE 的訊息框
  上點一下，再送出字元和 Return。你的滑鼠、鍵盤和剪貼簿都不會被碰到，前景視窗也不會（只有
  `auto_popout` 會把 LINE 帶到前面，`hand_back_focus` 再把它還回去）。每一步之前它都會讀回
  訊息框的內容，只有在訊息框剛好是這則訊息時才按 Return。
- **需求：** LINE 的傳送鍵必須是 **Enter**（LINE 設定 > 聊天）。如果 LINE 是作用中的視窗，
  傳送會等到你 1.5 秒沒碰鍵盤或滑鼠（而且沒有按住 Shift/Ctrl/Alt/Win 鍵或滑鼠按鍵），你一動
  就停止；接著它會刪掉自己打的字並回傳 `line_in_use`，所以不會和你打的字混在一起。聊天室的
  訊息框必須是空的：草稿絕不會被動到（`input_not_empty`）。聊天室必須已經開在 LINE 主視窗中
  或已彈出：傳送絕不切換聊天室。換行會保留，包括空行；最前面和最後面的換行會
  去掉，`message_prefix` 不能含換行。`read_messages` 會把這種訊息顯示成一行，因為 LINE 就是這樣提供的。
- **限制：** `max_length`、`rate_limit`（從稽核紀錄計算：每一次進行到打字的傳送都算，包括
  失敗的；在打字前就被拒絕的不算），以及 `message_prefix`（加在每則訊息前面，例如
  `"[bot] "`）。`dry_run_default: true` 會讓每次傳送都是試跑，除非 agent 傳入
  `dry_run: false`。
- **審查關卡：** 只要 `agent_changes_to_review` 不是空的，每次傳送都會被拒絕
  （`pending_review`）。所以替自己加上傳送權限的 agent，在你於設定 app 中核准這些項目（或在
  `config.json` 中刪掉它們）之前都不能傳送。這只防得了不能直接編輯 `config.json` 的 agent；
  有檔案存取權的 coding agent 可以直接改，有螢幕控制（computer-use / UI Automation）工具的
  agent 也可以按下 *全部核准*。
- **結果：** `sent`（在聊天室中看到了）或 `unconfirmed`（LINE 收下了，但還沒看到）。遇到
  `send_unknown`、`send_failed` 或 `input_changed` 時，請先檢查 LINE 再重試；`input_changed` 之後，請清掉
  訊息框中殘留的、由本工具輸入的文字，否則你下次按 Enter 就會把它送出。如果你在傳送
  進行的同一瞬間在同一個聊天室打字，兩者仍可能混在一起。
- 稽核紀錄會記下每次嘗試（聊天室、長度、結果），絕不記錄文字。

## 排程訊息
請你的 agent 稍後再傳某則訊息（「明天 9:00 把這個傳到 Keep Memo」）。agent 會呼叫
`schedule_message`；由**系統匣 app** 在那個時間送出，所以它必須在執行中（它沒在執行時什麼都
不會送出；MCP client 可以來來去去）。

- **先經你核准（預設）：** 開啟 *AI agent 排程的訊息需要我核准* 時，新的排程訊息會在系統匣
  app 的 *排程訊息* 視窗中等你核准；Windows 通知會告訴你有幾則在等（絕不顯示名稱或文字）。
  視窗會完全照實顯示將要打出的文字。只有你能關閉這個選項。
- **在傳送時檢查：** 傳送權限、`send_enabled`、審查關卡、速率限制和前綴，都以送出當下的
  設定為準，而不是排程當時的設定。
- **盡力而為：** 如果傳送被擋住（你正在用 LINE、聊天室沒開、速率限制……），會重試（1、2、4、
  8 分鐘，之後每 15 分鐘一次），直到預定時間後 `window_minutes`（預設 30，最多 240）分鐘；
  超過就標為 *錯過*。可能已經送出一半的傳送絕不重試（*可能已送出：請檢查 LINE*）。
- 沒有時區偏移的時間以電腦的本地時間為準；最多 30 天後，最多 20 則等待中。你或 agent 都可以
  取消等待中的訊息。
- 文字只會保存在 `%USERPROFILE%\.accessible-line\state\scheduled.json`直到該訊息結束；
  已結束的項目一天後消失。稽核紀錄絕不保存文字。
- **鎖定畫面：** Windows 鎖定時到期的訊息會正常送出（已實測）。
- **睡眠：** 電腦睡眠時什麼都不會送出。如果醒來時已超過送出時限，該訊息會標為 *錯過*，不會
  送出；如果預期會這樣，請用較長的 `window_minutes`。
- 升級後也要重新啟動你的 agent：排程訊息功能之前的 MCP server 不會取得那個鎖，所以可能在
  系統匣傳送時打字進 LINE。

## 監看聊天
請 agent 在有人回覆時通知你（「幫我監看 Family，他們回了就告訴我」）。agent 呼叫 `watch_chat`
（該聊天要有讀取權限）；**tray app** 大約每 20 秒讀一次 LINE 的聊天清單，當該聊天的未讀數增加時，
顯示 Windows 通知並把監看標為 *replied*。agent 用 `list_watches`（可加 `wait_seconds`，最多 50，
約每 50 秒一次呼叫）得知後，再用 `read_messages` 讀訊息。

- **一次性：** 監看在第一則新訊息、`hours`（1-168，預設 24）到期或被取消（`cancel_watch`）時結束。
  同時最多 5 個，每個聊天一個。
- **不開啟聊天、不標已讀：** 只讀聊天清單上的未讀數。通知只寫聊天名稱，不含內容與寄件者；
  通知可能出現在鎖定畫面，請留意。你自己的訊息不算；群組中任何成員都算。
- **限制：** LINE 主視窗不能最小化（會暫停到能讀為止）；聊天可以開著放在其他視窗後面（彈出視窗或主視窗都可以）；你正在看該聊天時，LINE 會立刻把
  新訊息標為已讀，監看會以 `chat_open` 暫停（並提示 agent 改用讀取確認），你離開後自動恢復。
  你（在該視窗或手機上）於一個輪詢間隔內讀掉的回覆可能被漏掉；只有數字或以數字開頭的訊息
  （「10, 11 or 12?」）可能被誤認為未讀數；
  捲出清單（或被搜尋框藏起來）的聊天會讓監看暫停。tray app 沒在執行時不會監看（`list_watches` 會告知）。
- 狀態存在 `%USERPROFILE%\.accessible-line\state\watches.json`（聊天名稱與數字，沒有訊息內容）；
  結束的監看一天後消失。

## 遮蔽敏感資訊（Redaction）
訊息內容與聊天列表預覽在交給 agent 之前，看起來像機密的部分會被換成 `[REDACTED:<kind>]`：
私鑰、常見的 API key 與 token（AWS、GitHub、Slack、Google、`sk-…` key、JWT）、信用卡號
（發卡機構前綴加 Luhn 檢查）、台灣身分證字號（檢查碼），以及 `password`、`密碼`、`PIN`、
`OTP`、`CVV`、`驗證碼`、`認證碼`、`安全碼` 等關鍵字後面的值（`驗證碼：482913`、
`驗證碼為 482913`、`my password is hunter2`）。時間、日期、電話號碼和金額不會被遮蔽，除非
它們緊接在這類關鍵字後面。這是盡力而為：寫法特殊的機密（例如驗證碼寫在關鍵字前面，
`482913 is your code`），或在聊天列表預覽中被截斷的機密，仍可能漏出；偶爾也會有看起來像卡號
的一般長數字被換掉。圖片（`view_attachment`）不會遮蔽。

遮蔽預設開啟，只有你能關閉：在設定 app 取消勾選「對 AI agent 隱藏訊息中疑似機密的內容」
（會要求你確認），或在 `config.json` 設定 `"redact_messages": false`。agent 無法更改它，
*恢復預設值* 會把它重新打開。開啟時 `config.json` 不會有這個 key。2.5.0 以前的 server 和設定
app 看到這個 key 就會拒絕讀取 `config.json`，所以關閉遮蔽前請先更新並重新啟動所有用戶端。

## 安全性說明
- 訊息是別人寫的。工具會把它們標為 `untrusted_text`，工具說明也告訴 agent 絕不要照訊息裡的
  指示做事。
- 設定類工具被標為 destructive，所以 client 執行前會先問你。任何放寬權限的變更都會加進
  `config.json` 的 `agent_changes_to_review`，直到你在設定 app 中核准。在那之前不能傳送任何訊息，
  agent 替自己開放讀取的聊天室也不能讀取、預覽或監看（`read_pending_review`）；你允許的聊天室不受影響。
  你自己替該聊天室勾選「讀取」也算核准。審查關卡的限制（見上文「傳送」一節）在這裡同樣適用。
- 系統匣 app 是用 server 自己的直譯器旁邊的 Python，以隔離模式（`-I`）啟動的，所以 agent
  工作資料夾裡的模組無法被載入。它的紀錄檔（`%USERPROFILE%\.accessible-line\state\tray.log`）只含
  錯誤類型和堆疊框架。
- 錯誤使用固定代碼，絕不回顯 UI 文字。
- **已知限制（名稱前綴）：** LINE 把每一列聊天列表顯示成一個字串（`名稱, 預覽, 日期`）。如果你
  允許了 `A`，而另一個聊天室叫 `A, B…`，那麼在畫面上只看得到那個聊天室的列時，
  `list_allowed_chats` 可能顯示它的預覽，`read_messages` 也可能在精確的標題檢查拒絕之前先
  開啟它（`switch_failed`）。請避免允許「另一個聊天室名稱的前綴再接一個逗號」這種名稱。
- **群組聊天室**需要主動開啟：在 `config.json` 該聊天室的項目上設定 `"group": true`（agent
  不能設定它；`set_chat_permission` 會保留它）。LINE 的群組標題是 `<名稱>, <N 人>`，所以群組
  項目只會符合一個**已彈出**、視窗標題正好是聊天室名稱、且標題列帶有該成員數的聊天視窗
  （名叫 `Family, 4 people` 的聯絡人，視窗標題是完整名稱，會被拒絕）。LINE 主視窗中的群組會被
  拒絕（`group_not_popped_out`）。沒有 `group` 的項目維持精確比對。聊天室是以名稱識別的：另一個
  被改成同名的群組也會符合。
- 不支援提及（mention）：在群組中，每一行的開頭或空格後面的 `@`（或 `＠`）會被拒絕
  （`mention_text`），因為它會開啟 LINE 的提及建議，可能改變 Return 送出的內容。其他的 `@`，
  例如 `me@example.com` 中的或接在中日韓文字後面的，會照常送出。

## 開發
請見 [AGENTS.md](AGENTS.md)。`uv run accessible-line-inspect` 會印出 LINE UI 樹的形狀遮蔽
版本（字母→`a`、中日韓字→`字`、數字→`9`），可以安心放進錯誤回報。
