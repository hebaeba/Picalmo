"""Choose a UI language once per session; keep user content language-neutral."""
import locale
import os
import sys
import tempfile
from pathlib import Path

PREFERENCE = Path(os.environ.get('APPDATA') or Path.home()/'.config')/'PhotoScanMovie'/'language.txt'


def preferred_language():
    try:
        choice = PREFERENCE.read_text(encoding='ascii').strip()
        if choice in ('ja', 'en'):
            return choice
    except (OSError, UnicodeError):
        pass
    if sys.platform == 'win32':
        import ctypes
        return 'ja' if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff == 0x11 else 'en'
    return 'ja' if (locale.getlocale()[0] or '').lower().startswith('ja') else 'en'


CURRENT = preferred_language()


def translate(japanese, english):
    return japanese if CURRENT == 'ja' else english


def remember_language(code):
    if code not in ('ja','en'):
        raise ValueError(code)
    PREFERENCE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='ascii', dir=PREFERENCE.parent, delete=False) as stream:
        temp = Path(stream.name)
        stream.write(code)
    try:
        temp.replace(PREFERENCE)
    finally:
        temp.unlink(missing_ok=True)


def language_menu(parent):
    import tkinter as tk
    from tkinter import messagebox, ttk
    button = ttk.Menubutton(parent, text='Language / 言語')
    menu = tk.Menu(button, tearoff=False)
    def choose(code):
        try:
            remember_language(code)
        except OSError as error:
            messagebox.showerror('Language / 言語', str(error), parent=button)
            return
        msg = ('次回の起動から日本語で表示します。' if code == 'ja' else
               'English will be used the next time you open Picalmo.')
        messagebox.showinfo('Language / 言語', msg, parent=button)
    for code,label in [('ja','日本語'),('en','English')]:
        menu.add_command(label=label, command=lambda c=code:choose(c))
    button.configure(menu=menu)
    button.place(relx=1.0, x=-8, y=5, anchor='ne')
