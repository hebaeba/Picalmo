"""Keep each document's canvas, pending tools and history together."""
import ctypes
import os
import tkinter as tk
from tkinter import ttk, messagebox
from language import translate as tr
import shortcuts
from document_strip import DocumentStrip


def remaining_memory():
    if os.name == 'nt':
        from ctypes import wintypes
        class Status(ctypes.Structure):
            _fields_ = [('length', wintypes.DWORD), ('load', wintypes.DWORD)] + [
                (key, ctypes.c_ulonglong) for key in
                ('total','free','commit_total','commit_free','virtual_total','virtual_free','extended')]
        status = Status()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return min(status.free, status.commit_free, status.virtual_free), status.total
    else:
        try:
            return tuple(os.sysconf(key)*os.sysconf('SC_PAGE_SIZE')
                         for key in ('SC_AVPHYS_PAGES','SC_PHYS_PAGES'))
        except (ValueError, OSError):
            pass
    return None


class Documents:
    def __init__(self, app, parent, editor_type):
        self.app = app
        self.editor_type = editor_type
        self.toolbar_host = ttk.Frame(parent)
        self.toolbar_host.pack(fill='x')
        self.shared_copy = None
        self.book = ttk.Notebook(parent, style='Document.TNotebook')
        self.book.pack(fill='both', expand=True, padx=12)
        self.editors = {}
        self.sequence = 0
        self.saved_session = None
        self.gesture = None
        ttk.Style(self.book).layout('Document.TNotebook.Tab', [])
        self.strip = DocumentStrip(self)
        self.add(blank=True)
        self.book.bind('<<NotebookTabChanged>>', self.activate)
        self.low_memory = False
        self.book.after(5000, self.check_memory)

    def check_memory(self):
        available = remaining_memory()
        if available:
            free, total = available
            low = free < min(total // 10, 512 * 1024**2)
            if low and not self.low_memory and any(e.image is not None for e in self.editors.values()):
                self.low_memory = True
                messagebox.showwarning(tr('メモリ残量', 'Available memory'),
                    tr('空きメモリが少なくなっています。不要な画像を保存してタブを閉じてください。',
                       'Memory is running low. Save and close unused image tabs.'), parent=self.app.root)
            if not low:
                self.low_memory = False
        self.book.after(5000, self.check_memory)

    def add(self,blank=False):
        page = ttk.Frame(self.book)
        editor = self.editor_type(self.app, page, self.toolbar_host)
        editor.canvas.bind('<Configure>',lambda e:self.strip.queue(),add='+')
        self.sequence += 1
        editor.document_name = tr('無題', 'Untitled') + ' ' + str(self.sequence)
        self.editors[str(page)] = editor
        if blank:
            page.pack(fill='both',expand=True)
        else:
            self.book.add(page,text=editor.document_name)
            self.book.select(page)
        self.activate()
        return editor

    def activate(self, event=None):
        if not self.editors:
            return
        editor = self.editors.get(self.book.select()) or next(iter(self.editors.values()))
        self.strip.queue()
        self.app.image_editor = editor
        self.app.root._image_dialog_anchor = editor.canvas
        if hasattr(self.app, 'key_buttons'):
            keys = shortcuts.label_buttons(editor.single_panel, shortcuts.IMAGE)
            keys.update(shortcuts.label_buttons(editor.toolbar, shortcuts.IMAGE))
            keys.update(editor.palette_keys)
            self.app.key_buttons[str(self.app.image_page)] = keys

    def refresh_title(self, editor):
        if str(editor.page) in self.book.tabs():
            name = editor.path.name if editor.path else editor.document_name
            label = name + (' *' if editor.dirty else '')
            if self.book.tab(editor.page,'text') != label:
                self.book.tab(editor.page,text=label)
                self.strip.queue(str(editor.page)==self.book.select())

    def capacity(self, size):
        available = remaining_memory()
        if available:
            free, total = available
            # Leave room for decoding, an RGBA edit and its undo buffer.
            expected = size[0] * size[1] * 12
            if free - expected < min(total // 10, 512 * 1024**2):
                return messagebox.askyesno(tr('メモリ残量', 'Available memory'),
                    tr('空きメモリが少なくなる見込みです。続けますか？',
                       'This operation may leave little memory available. Continue?'),
                    parent=self.app.root)
        return True

    def show_image(self, image, path=None):
        current = self.app.image_editor
        if current.finished is not None:
            current.discard_finished()
        if not self.book.tabs():
            current.page.pack_forget()
            self.book.add(current.page,text=current.document_name)
            self.book.select(current.page)
        if current.image is not None or current.batch_panel is not None:
            current = self.add()
        current.original = current.image = image
        current.path = path
        current.dirty = path is None
        current.hint.set('')
        current.display()

    def close(self, editor):
        if str(editor.page) not in self.book.tabs() or editor.busy:
            return
        if not editor.confirm():
            return
        self.book.forget(editor.page)
        del self.editors[str(editor.page)]
        self.destroy(editor)
        if self.editors:
            self.activate()
        else:
            self.add(blank=True)

    def destroy(self, editor):
        if editor.notice_job:
            editor.page.after_cancel(editor.notice_job)
        editor.page.destroy()
        editor.toolbar.destroy()

    def finish(self, active):
        if any(editor.busy for editor in self.editors.values()):
            return False
        order = self.book.tabs()
        if self.saved_session or (not order and active.batch_panel is None):
            return True
        selected = self.book.select()
        if not self.confirm_all():
            if selected:
                self.book.select(selected)
                self.activate()
            return
        self.saved_session = (order,dict(self.editors),self.shared_copy)
        for page in order:
            self.book.forget(page)
        self.editors = {str(active.page):active}
        self.shared_copy = None
        active.page.pack(fill='both',expand=True)
        self.activate()
        active.finish_current()
        return True

    def restore(self, active):
        if self.saved_session is None:
            return
        order,self.editors,self.shared_copy = self.saved_session
        self.saved_session = None
        if order:
            active.page.pack_forget()
            for page in order:
                self.book.add(page)
                self.refresh_title(self.editors[page])
            self.book.select(active.page)
        self.activate()

    def discard_session(self, active):
        if self.saved_session:
            _,editors,_ = self.saved_session
            self.saved_session = None
            for editor in editors.values():
                if editor is not active:
                    self.destroy(editor)

    def confirm_all(self):
        for editor in self.editors.values():
            if editor.dirty or editor.placement or editor.wheel_percent != 100:
                if str(editor.page) in self.book.tabs():
                    self.book.select(editor.page)
                    self.activate()
                if not editor.confirm():
                    return False
        return True
