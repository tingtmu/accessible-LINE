"""Regenerate src/accessible_line/gui/app.ico after changing gui/icon.py."""

from accessible_line.gui import shortcut

if __name__ == "__main__":
    shortcut.write_ico(shortcut.ICON_PATH)
    print(f"wrote {shortcut.ICON_PATH}")
