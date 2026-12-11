"""Regression coverage for the Windows Num Lock modifier and all labelled keys."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shortcuts import ALBUM, BATCH, IMAGE, SLIDE, shortcut_name


def test_windows_lock_states():
    keys = set().union(*(group.values() for group in (IMAGE, BATCH, ALBUM, SLIDE)))
    for key in keys:
        *modifiers, symbol = key.split('+')
        state = sum({'Alt': 0x20000, 'Ctrl': 4, 'Shift': 1}[m] for m in modifiers)
        for locks in (0, 8, 2, 16, 26):
            assert shortcut_name(symbol, state | locks, 'win32') == key
    assert shortcut_name('r', 8, 'win32') == 'R'
    assert shortcut_name('Up', 8, 'x11') == 'Alt+Up'


if __name__ == '__main__':
    test_windows_lock_states()
