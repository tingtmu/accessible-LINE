# plan/015 — Maintenance: audit-log rotation, bad audit entries, pyright + coverage, nits

## Context
Adversarial review (Opus) of the first draft: three major findings (a failed rename
shifted history away; older versions undercount sends after a rotation; `_read` missed
`ValueError`/`RecursionError`) and five minor ones, all folded in below. Diff review (Opus):
the first fix (rotate only after an hour without sends, 4x hard cap, a walk over rotated
files) let an agent pump entries until its sends left the window; replaced by the carry-over
below, which is also simpler. Its minor findings (locked refusal → `internal_error`, a
far-future `ts` overflow, unread rotated file failing open, test gaps, a flaky timeout) are
fixed or gone with the walk. Re-review (Opus) of the carry-over: a failure after the
rename lost the carry, an oversized carried `config_change` made every write rotate, and the
best-effort record caught only `TimeoutError`: fixed (atomic swap, trimmed carry, any
exception).

ROADMAP "Next (2.x)" → **Maintenance**, plus the HANDOVER bug and Opus nits. Parallel
sessions own `README*`, `line_ui.py`, `config.py` and the GUI (`gui/`): this plan touches
them only for the `_k32` dedupe in `gui/single_instance.py`.

## 1. Audit-log rotation (`audit.py`)
`audit.jsonl` grows forever (one line per read, send, settings change). Size-based
rotation, under the existing named mutex (`winmutex.name_for("audit", path)`):
- `MAX_BYTES = 5 * 1024 * 1024`, `KEEP = 3`: `audit.jsonl` → `.1` → `.2` → `.3` (the old
  `.3` is dropped). `AuditLog(path, max_bytes=MAX_BYTES)` (tests pass a small size).
- **Carry-over**: the new `audit.jsonl` starts with trimmed copies (`ts`, `event`,
  `actor`, `tool`, `"carried": true`; ASCII JSON, so a lone surrogate cannot break it; an
  agent cannot inflate it with a long chat name in a settings diff) of the sends of the last
  hour (`CARRY_WINDOW`; later timestamps too, as the rate limit counts
  them) and of the last valid `config_change`. So every reader finds all it needs in
  `audit.jsonl` alone: released ≤ 2.4.0 servers and trays (they read only that file and may
  run beside new ones after an update) keep their rate limit, and no number of rotations
  within the hour (an agent pumping cheap tool calls) can push a send out of the window.
  Rotated files are never read; `sends_within`, `send_times`, `last_config_change` and
  `entries()` read the current file only.
- Rotation never leaves a moment without a complete `audit.jsonl` (older versions read it
  without our lock): the carry is written to `audit.jsonl.tmp`, older files shift, the
  current file is hard-linked to `.1` (NTFS; a rename where links are unsupported), then
  `os.replace(tmp, audit.jsonl)`. If that swap fails, the link is removed (or the rename
  undone), so recent sends are never lost. Best effort: Windows refuses while another
  program holds the file open. Older files move only when `.1` is taken, so a failure never
  pushes history out. After a failure
  the next try waits `ROTATE_RETRY` (a minute), so a full file is not re-parsed per write.
  Logged by exception type only.
- Reads take the same locks as writes (in-process `threading.Lock`, then the named mutex,
  both with `WRITE_TIMEOUT`), so our readers never hold the file open while another process
  rotates. If the locks are busy: `get_status` reads anyway (best effort, logged); the send
  path (`sending._send_times`, both rate checks) fails closed with `send_busy` (also on an
  `OSError` opening the file; that refusal is not recorded: the log is what is locked).
  Refusal and result records are best effort (`_record_outcome`, any exception): the agent
  always gets the real outcome (`sent`, `send_unknown`...), never `internal_error`, which
  might invite a second send; the rate limit counts the `send` attempt written before typing.
- `policy.RATE_WINDOW_SEC` names the rate window; a test pins `CARRY_WINDOW` to cover it.
- A missing file is "no entries".

## 2. Bad audit entries must not break sends or status
`sends_within` / `send_times` call `datetime.fromisoformat(e["ts"])` unguarded, and
`entries()` returns any JSON value (`e.get` on a list or number raises). A missing,
malformed or naive `ts` (comparing naive with aware raises `TypeError`), a non-object line,
invalid UTF-8, an over-long integer (`ValueError`) or deep nesting (`RecursionError`) makes
`get_status` and every send fail with `internal_error`. `audit.jsonl` is user-editable, so:
- `_read(path)` opens with `errors="replace"`, catches `ValueError` and `RecursionError`,
  and keeps only JSON objects.
- `entry_time(entry) -> datetime | None`: a `str` `ts` that `fromisoformat` parses and that
  has a timezone; anything else is skipped by the time-window reads and by
  `last_config_change`.
- Not counting a corrupted send loosens the rate limit for that entry only; only the user
  can edit the file, and they can change the limits in `config.json` anyway.
- Tests: corrupt lines of every kind with valid sends mixed in, through `get_status` and
  `send_message` (`require_rate`); rotation (order, three files, carry-over through many
  rotations, a failed rename keeping history, the retry delay, a send rotated by a second
  `AuditLog` instance still rate-limiting), strict reads failing closed with the named mutex
  held elsewhere (`send_busy`, no UI call).

## 3. pyright (basic) + coverage in CI
- Dev group: `pyright[nodejs]`, `pytest-cov` (done with `uv add --dev`; `uv.lock` updated).
- `pyproject.toml` `[tool.pyright]`: `typeCheckingMode = "basic"`, `pythonVersion = "3.12"`,
  `include = ["src", "scripts"]`. Tests are excluded for now: basic mode reports 81 errors
  there, almost all loose fakes and `Optional` access on results (noise, not bugs); a
  follow-up can tighten them file by file.
- Files owned by the parallel sessions that have errors today (`line_ui.py`, `config.py`
  and eight `gui/` files: `dialogs`, `icon`, `model`, `rounded`, `theme`, `tray`, `updater`,
  `window`) go into `ignore` (types still flow from them; their own diagnostics are not
  reported), with a comment saying to drop each entry once fixed. Every other file, the
  remaining `gui/` modules included, is now gated: the other sessions are told (shared
  notes, HANDOVER) to run `uv run pyright` before merging.
- `pyright[nodejs]`: Node comes from the locked `nodejs-wheel-binaries`, not PATH or a
  runtime download. CI runs it on the 3.12 leg only (`pythonVersion` is pinned).
- Fix the rest minimally:
  - `sys.stdout.reconfigure` on `TextIO` (`inspect_cli.py`, `scripts/privacy_check.py`,
    `scripts/smoke.py`): guard with `isinstance(sys.stdout, io.TextIOWrapper)`.
  - `scripts/smoke.py:156`: payload typed as a union; narrow with a `dict` check / cast.
  - `server.py` 451-452 and 525: annotation fixes (`_entry_fields` returns `dict[str, Any]`,
    `warnings` typed as `list[ScheduleWarning]`, `changes` typed as the diff type) without
    behaviour change.
  - `worker.py`: `Logger.Write` monkeypatch → `setattr` (same behaviour); `call()` on a
    closed worker (queue `None`) raises `RuntimeError("worker closed")` (today an
    `AttributeError`; no caller does this).
- `.github/workflows/ci.yml`: add `uv run pyright` after ruff; run
  `uv run pytest --cov=accessible_line --cov-report=term` (report only, no threshold).
  Local `uv run pytest` stays as is (no coverage overhead by default).

## 4. Nits
- `_k32` dedupe: one `winmutex.kernel32()` (cached with `functools.cache`; prototypes for
  mutex and event functions), used by `winmutex` and `gui/single_instance.py`;
  `single_instance` also reuses `winmutex.path_key` and `SYNCHRONIZE`. Mutex/event names
  stay byte-identical (a running older tray must still be found): a test pins
  `single_instance.mutex_name` against the formula.
- Test: the worker thread releases the LINE mutex after a timeout. An `App` with a unique
  `line_mutex` and an injected `UiaWorker(init=lambda: None)`; a `line_lock=True` call that
  blocks past its timeout → `LineError("timeout")`; while it is still running another thread
  cannot take the mutex; after it finishes the mutex is free again, and the next call runs
  on the replacement thread.
- `accessible-line-inspect --help` crashes with `UnicodeEncodeError` on a cp1252 pipe (the
  module docstring, used as argparse description, has CJK). At the top of `main()`,
  reconfigure stdout and stderr with `errors="replace"` (guarded as above). Test: `main(["--help"])`
  with `sys.stdout` a cp1252 `TextIOWrapper` exits 0.

## 5. Docs
- ROADMAP: check off **Maintenance**. CHANGELOG `[Unreleased]`: Added (rotation, CI
  pyright/coverage), Fixed (bad audit entries, inspect `--help`).
- README is owned by another session: the rotation note (`audit.jsonl.1..3`) is left to it
  (reported in the hand-over).

## Verification
`uv run ruff check . && uv run ruff format --check .`, `uv run pyright`, `uv run pytest`,
`uv run python scripts/privacy_check.py`. No live E2E needed: nothing here touches LINE
(the worker/mutex change is covered by unit tests; `single_instance` names are pinned).

## Parked (pyright basic, files owned by other sessions)
- `line_ui.py`: `Node | None` passed where `Node` is required (273, 354, 367, 374, 677, 680,
  752): narrowing after `None` checks the type checker cannot follow.
- `config.py`: `Field(default_factory=RateLimit)` (47) and `Settings(...)` missing
  `max_length` (116): pydantic-plugin-less false positives; `gui/model.py:68` the same.
- `gui/`: Pillow `Image.LANCZOS` (→ `Image.Resampling.LANCZOS`), tkinter stub mismatches
  (`rounded.py` `state=`, `dialogs.py` `wm_transient`, `window.py` `iconphoto`), pystray
  callables for `default/enabled/visible`, `updater.py:112` `str | None`.
- `config.py`: no length cap on chat names (`ChatRule.name`); a cap (e.g. 256) would bound
  audit entries (the carry is trimmed regardless).
