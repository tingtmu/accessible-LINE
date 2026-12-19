# plan/016 — Redact sensitive info in LINE messages

## Context
ROADMAP "Redact sensitive info in LINE messages": message text and chat-list previews go to
the agent (and from there to a model provider). People paste passwords, one-time codes, card
numbers, national IDs and API keys into chats. Mask the obvious ones before they leave
`line_ui.py`. User decisions (2026-12-19):
- Redaction is **on by default**; only the **User** may turn it off (an **Agent** turning it
  off would be a **Widening change**). Human-only setting, not in `UPDATABLE_KEYS`.
- No GUI toggle in this release (the follow-up release adds it, see "Mixed versions").

Best effort, not a DLP product: basic, data-driven patterns in the spirit of gitleaks rules,
tuned against false positives on ordinary chat text (times, dates, phone numbers, amounts).

## Design
### `src/accessible_line/redact.py` (new, pure, stdlib `re` only)
`redact(text: str) -> str`. Rules are a tuple of `Rule(kind, pattern, check=None)`; each
compiled once at import; applied in order; each match replaced by `[REDACTED:<kind>]`.
`check(match) -> bool` validates a candidate (Luhn, ID checksum); a failed check leaves the
text as is. Token boundaries use lookarounds on `[A-Za-z0-9_-]` (not `\b`, which breaks on
keys ending in `-`).

| kind | pattern (sketch) | check |
|---|---|---|
| `private_key` | `-----BEGIN [A-Z0-9 ]*PRIVATE KEY( BLOCK)?-----` through the matching `-----END …-----`, or to the end of the text if cut off (DOTALL, non-greedy) | – |
| `aws_key` | `(AKIA\|ASIA\|ABIA\|ACCA)[0-9A-Z]{16}` | – |
| `github_token` | `gh[pousr]_[A-Za-z0-9]{36,255}`, `github_pat_[A-Za-z0-9_]{22,255}` | – |
| `slack_token` | `xox[abposr]-[A-Za-z0-9-]{10,}`; `https://hooks.slack.com/services/[A-Za-z0-9/_-]+` | – |
| `google_api_key` | `AIza[0-9A-Za-z_-]{35}` | – |
| `api_key` | `sk-[A-Za-z0-9_-]{20,}` (OpenAI `sk-`/`sk-proj-`, Anthropic `sk-ant-…`) | – |
| `jwt` | `eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+` | – |
| `card_number` | issuer prefixes (`4`, `51-55`, `22-27`, `34/37`, `35`, `60/62/65`) and lengths (Visa 13/16/19, Amex 15, others 16/19), contiguous or `4-4-4-4` / Amex `4-6-5` groups with one consistent separator (space or `-`); no digit directly before or after | Luhn |
| `tw_national_id` | `[A-Za-z][1289]\d{8}` with no letter/digit around (national ID and the 2021+ resident certificate share the checksum) | checksum |
| `password` | keyword `password\|passwd\|pwd\|密碼\|密码` (English keywords with word boundaries, case-insensitive), optional `碼` or a short `(…)` infix, optional quote, then `:` `=` `：`; the value (non-space run up to a quote or CJK punctuation, with a letter or digit) is replaced, the keyword kept | – |
| `code` | keywords `pin\|otp\|cvv\|cvc\|passcode\|verification/security/login/one-time code`, `驗證碼\|認證碼\|安全碼` (+ simplified) likewise; also a bare 4–8 digit value (`驗證碼482913`, `verification code is 482913`) | – |

Also for CJK keywords only: `是` / `為` / `为` as separator when the value is an ASCII run
(`驗證碼為 482913` is redacted; `密碼是什麼` is not). Keyword values that already start with
`[REDACTED:` are left alone (a key after `password:` keeps its more specific kind).

False-positive guards (tested): times `10:30`, dates `2026-12-19` / `12/19`, Taiwan phone
numbers `0912-345-678` / `0912345678` / `+886 912 345 678`, amounts `NT$1,234,567`, 13-digit
millisecond timestamps (first digit 1), a 16-digit number failing Luhn, `A123456788` (bad
checksum), words like `pinned:`, `spinach`, `task-…`, `pwd` inside a word.

### Wiring: one chokepoint in `line_ui.py`
- `LineUi.read(..., redact_text: bool = True)` redacts the messages it returns, after the
  stable read and any scrolling (fail safe default). It is the only output path for message
  text; `_is_new_last` (send check) and the read-stability loop keep working on raw text,
  which never leaves `line_ui.py`.
- `LineUi.list_chats(..., redact_text: bool = True)` redacts `info.preview`.
- `server.read_messages` and `list_allowed_chats` pass `s.redact_messages` per call (like
  `allow_popout`), so the flag flows through the test fakes too.
  `get_status` shows the setting in `settings` (no code change).
- Redaction never logs or audits anything about the text (no counts either).

### Setting
`Settings.redact_messages: bool = True`, comment "Human-only (not in UPDATABLE_KEYS)".
`policy.widening_changes`: `redact_messages` true → false adds "redact_messages disabled"
(defence in depth: no agent path can change it today).

### Mixed versions (AGENTS.md, plan/014)
2.4.0 servers run `Settings` with `extra="forbid"` against the same `config.json`, and their
fixture (`tests/fixtures/settings_keys_released.json`) has no `redact_messages`. So this
release only READS the key:
- `config.dump(settings) -> dict`: `model_dump()` minus the keys in `READ_ONLY_KEYS =
  ("redact_messages",)` while they equal their default. `ConfigStore._write` uses it; it is
  the only writer of `config.json` (the GUI and agent tools go through `ConfigStore`).
- A hand-edited `"redact_messages": false` is kept on save (the GUI's `build()` starts from
  the loaded settings) and honoured. Older servers cannot read that file: README says to
  restart agents after updating before turning it off. *Restore defaults* turns it back on.
- The fixture test checks `config.dump(...)` (what is written) instead of `model_dump()`.
- Follow-up release: GUI toggle, add the key to the fixture, drop it from `READ_ONLY_KEYS`.

### Docs
- `read_messages` and `list_allowed_chats` descriptions: "With redact_messages (on by
  default, only the user can turn it off) likely secrets … are replaced by
  [REDACTED:<kind>] (best effort)."
- README: one new section "Redaction" (kinds, best effort, how to turn off by hand, mixed
  versions note). GLOSSARY: **Redaction**. ROADMAP item checked off. CHANGELOG Unreleased.

## Tests (synthetic strings only)
- `tests/test_redact.py`: one positive case per kind (synthetic keys built in the test, e.g.
  `"ghp_" + "a1" * 18`, so no secret-looking literal sits in the repo for scanners), the
  false-positive list above, kind ordering (`password: sk-…` → `api_key`), private key cut
  off at the end, multiple matches in one text, idempotence (`redact(redact(x)) ==
  redact(x)`), text without matches returned unchanged.
- `test_line_ui.py`: a fake message and a fake preview carrying a synthetic card number come
  back redacted; with `redact=False` they come back raw.
- Config: saved default config has no `redact_messages` key; a file with `false` loads,
  survives a save (still `false`), and `read_messages` through `App` passes `redact=False`;
  `apply_updates({"redact_messages": False})` is refused (`invalid_setting`);
  `widening_changes` flags true → false.

## Plan review (Opus) — folded in
- One-time codes leaked in common SMS shapes (no separator, 認證碼, `(OTP)` infix, `PIN碼`,
  CVV/安全碼, simplified keywords, English "verification code is"): keywords and forms added.
- The card rule masked ~10% of long reference numbers (Luhn alone): issuer prefixes and
  lengths added; a date-prefixed Luhn-valid number is a test.
- A value of punctuation only (`密碼是?`) was masked: a value needs a letter or digit.
- `App.ui(redact=...)` bypassed the test fakes: the flag is now a per-call argument.
- README: previews cut off by LINE can leak a partial secret; never hand-write `true`.
- Not done: a live redaction check (would need sending a test number to a chat).

## Diff review (Opus) — fixed
- English `password is hunter2` leaked: ` is ` separator for English keywords (value must
  hold a digit, so `the password is wrong` stays).
- Quoted passphrases leaked after the first space: quoted values (`"…"`, `'…'`, up to 64
  chars) are a separate alternative.
- `pwd = 'x'` was not idempotent (an optional quote let the value start at `'`): quotes are
  no longer value characters; idempotence is tested on quoted values.
- Years and dates after a code keyword were masked (`驗證碼 2024年`, `OTP 2026`): the bare
  digit form skips 19xx/20xx and digits followed by 年/月/日/`/`/`:`/`-`.
- README: restart the settings app too; best-effort limits listed. Accepted: codes before
  their keyword, ~1 in 10 Luhn-valid issuer-prefixed reference numbers.

## Steps
1. `redact.py` + `tests/test_redact.py`.
2. Wiring (`line_ui`, `sending`, `server`), setting, `config.dump`, tests.
3. Docs.
4. Verifier (Sonnet): ruff, pytest, privacy check, live read
   `uv run python scripts/smoke.py --auto-popout --hand-back` (Keep Memo, LINE in the
   background, user idle).
5. Adversarial review of the diff (Opus); fix confirmed findings; commit, rebase onto
   `main`, fast-forward merge, push. No tag.
