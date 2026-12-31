# Sending stickers: research spike

Live probe, 2026-12-18, LINE Desktop English UI, Keep Memo popped-out window. Nothing was
sent. Script: `.tmp/sticker_spike.py` + `.tmp/sticker_click2.py` (scratch, not committed).
Names below are structural; real sticker-pack and creator names are kept out of the repo.

## Opening the panel
- The Stickers button is the last `Button LcButton` in `MessageInputPanel` (after Send file,
  Capture screen, Screen capture options), at the right end of the input row. Its Name is
  localized: locate it by position, not by text.
- **One batched posted click (MOUSEMOVE + LBUTTONDOWN + LBUTTONUP back to back, what
  `LivePoster.click` does) did nothing**: tree, foreground, cursor and clipboard unchanged.
- **Hover first, then a spaced click worked**: three `WM_MOUSEMOVE` 50 ms apart, 300 ms
  pause, `WM_LBUTTONDOWN`, 150 ms, `WM_LBUTTONUP`. Qt's `LcButton` seems to need the hover
  (enter) state before a press counts (inferred).
- Cursor and clipboard stayed untouched.

## What opens
- A **new top-level window**: Win32 class `Qt663QWindowIcon`, UIA `Window` class
  `StickerWindow`, Name `LINE`, about 360x590 px next to the chat window, with the usual
  eight `shadow_*` panes.
- **It takes the foreground.** The foreground window changed to the `StickerWindow` on the
  posted click. This breaks the hard rule (never take the foreground) unless it is put behind
  an opt-in like `auto_popout` plus `hand_back_focus`.
- It stays open: the user closed it by hand (no Escape was posted). Closing it in the
  background (posted Escape, or Invoke on its "Close" button) is untested.

## Its tree (shape)
```
Window StickerWindow
  LcTitleBar > LcWidget > Button "Close"
  Button LcButton x3              (unnamed: likely search / settings / shop)
  LcWidget > Button "Stickers", Button "Emoji"     <- the two tabs, named (localized)
  LcSplitter
    LcScrollArea > ... > Text "<creator>'s latest stickers", Button "See more",
                         Button "<pack name>" x4    <- shop promotion, not the user's stickers
    List LcListView > Custom x15  (UNNAMED)         <- the owned-pack tab strip
    LcSplitterHandle
```
- The pack tab strip items have **no Name**: packs cannot be told apart without pixels.
- The default page is a promotion of a creator's latest packs (named shop buttons), not a
  grid of the user's stickers. Individual sticker cells were not seen yet.

## Verdict so far
The ROADMAP gate ("worth building only if stickers can be told apart without pixels") is
**not met** by what was seen: owned packs are unnamed, and opening the panel steals the
foreground.

**Dropped (2027-01-01, user's decision)** without the last probe: named cells would not remove the
foreground problem. If it is ever reopened, the open questions are:
1. Select one pack tab (posted hover + click on a `Custom` item) and dump: do the sticker
   cells carry a Name (LINE's sticker keyword) or an index we could rely on?
2. If cells are unnamed too, the only option is "send sticker N of pack M" by position,
   which is fragile (pack order changes with use) and unverifiable before sending: do not
   build it.

## Side finding for `postinput.py`
The batched click works for the message box (an `Edit`) but not for an `LcButton`. Any
future feature that posts a click on a LINE button needs the hover + spaced variant.
