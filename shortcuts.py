"""Visible button labels and keyboard equivalents for the main workspaces."""
from language import translate as _tr
import tkinter as tk
from tkinter import ttk

IMAGE = {
    _tr('キャンバスサイズ変更','Canvas size'):'Ctrl+Alt+C', _tr('赤目補正','Red-eye correction'):'Shift+E',
    _tr('不要物の消去','Remove object'):'Shift+J', _tr('複製ブラシ','Clone brush'):'S',
    _tr('アルバムに追加','Add to album'):'Ctrl+Alt+A', _tr('スライドショウに追加','Add to slideshow'):'Ctrl+Alt+S', _tr('モザイク','Mosaic'):'M',
    _tr('新規作成', 'New image'):'Ctrl+N', _tr('画像タブを閉じる', 'Close image tab'):'Ctrl+F4',
    _tr('同一画像の抽出', 'Find matching images'):'Ctrl+Alt+D', _tr('印刷', 'Print'):'Ctrl+P', _tr('修復', 'Retouch'):'J', _tr('やり直す', 'Redo'):'Ctrl+Y',
    _tr('画像を開く', 'Open image'):'Ctrl+O', _tr('名前を付けて保存', 'Save as'):'Ctrl+Shift+S', _tr('サイズ変更', 'Resize'):'Shift+S',
    _tr('一括サイズ変更', 'Batch resize'):'Ctrl+Shift+B', _tr('説明書', 'Manual'):'F1', _tr('取り消す', 'Undo'):'Ctrl+Z', _tr('元に戻る', 'Revert to original'):'Ctrl+Shift+R', _tr('ショートカットキー', 'Keyboard shortcuts'):'F2', _tr('作業終了', 'Finish'):'Ctrl+W',
    _tr('コピー', 'Copy'):'Ctrl+C', _tr('領域コピー', 'Copy selection'):'Ctrl+Shift+C', _tr('貼り付け', 'Paste'):'Ctrl+V', _tr('明度・画質', 'Brightness and quality'):'Shift+B',
    _tr('塗りつぶし・消しゴム', 'Fill and erase'):'F', _tr('文字', 'Text'):'T', _tr('図形', 'Shapes'):'P', _tr('回転・反転', 'Rotate and flip'):'Ctrl+R',
    _tr('ページカール', 'Page curl'):'Shift+P', _tr('画像合成', 'Join images'):'Shift+M', _tr('画像分割', 'Split image'):'Shift+D', _tr('被写体切り抜き', 'Cut out subject'):'W', _tr('切り抜き', 'Crop'):'C', _tr('台形補正', 'Perspective correction'):'Alt+P', _tr('線を引いて傾き補正', 'Straighten with a line'):'Alt+R',
    _tr('配置を確定', 'Apply placement'):'Enter', _tr('選択範囲で切り抜く', 'Crop to selection'):'Enter', _tr('サイズを確定', 'Apply size'):'Enter',
    _tr('元のサイズに戻す', 'Restore size'):'Ctrl+0', _tr('ツールを閉じる', 'Close tool'):'Esc', _tr('切り抜き片を保存', 'Save cropped area'):'Alt+S',
}
IMAGE_ALIASES = {'R':'C','Shift+C':'C','H':'J','Shift+R':'Ctrl+R','Ctrl+Shift+Z':'Ctrl+Y'}
GROUPS = {
    'F': (_tr('ファイル', 'File'), (_tr('新規作成', 'New image'), _tr('画像タブを閉じる', 'Close image tab'), _tr('画像を開く', 'Open image'),_tr('名前を付けて保存', 'Save as'),_tr('印刷', 'Print'),_tr('同一画像の抽出', 'Find matching images'),_tr('アルバムに追加','Add to album'),_tr('スライドショウに追加','Add to slideshow'))),
    'E': (_tr('編集', 'Edit'), (_tr('コピー', 'Copy'),_tr('領域コピー', 'Copy selection'),_tr('貼り付け', 'Paste'),_tr('切り抜き', 'Crop'),_tr('被写体切り抜き', 'Cut out subject'))),
    'M': (_tr('変形', 'Transform'), (_tr('サイズ変更', 'Resize'),_tr('キャンバスサイズ変更','Canvas size'),_tr('一括サイズ変更', 'Batch resize'),_tr('回転・反転', 'Rotate and flip'),_tr('台形補正', 'Perspective correction'),_tr('線を引いて傾き補正', 'Straighten with a line'),_tr('ページカール', 'Page curl'),_tr('画像合成', 'Join images'),_tr('画像分割', 'Split image'))),
    'I': (_tr('画像', 'Image'), (_tr('明度・画質', 'Brightness and quality'),_tr('修復', 'Retouch'),_tr('赤目補正','Red-eye correction'),_tr('不要物の消去','Remove object'),_tr('複製ブラシ','Clone brush'),_tr('モザイク','Mosaic'),_tr('塗りつぶし・消しゴム', 'Fill and erase'))),
    'D': (_tr('描画', 'Draw'), (_tr('文字', 'Text'),_tr('図形', 'Shapes'))),
    'H': (_tr('ヘルプ', 'Help'), (_tr('説明書', 'Manual'),_tr('ショートカットキー', 'Keyboard shortcuts'))),
}

BATCH = {
    _tr('やり直す', 'Redo'):'Ctrl+Y',
    _tr('画像を選び直す', 'Choose images again'):'Ctrl+O',_tr('保存先を選択して開始', 'Choose folder and start'):'Ctrl+Shift+S',_tr('説明書', 'Manual'):'F1',
    _tr('元に戻す', 'Undo changes'):'Ctrl+Z',_tr('作業終了', 'Finish'):'Ctrl+W',_tr('通常の画像編集に戻る', 'Return to image editor'):'Esc',
    _tr('全選択', 'Select all'):'Ctrl+A',_tr('削除', 'Remove'):'Delete',
}
ALBUM = {
    _tr('ショートカットキー', 'Keyboard shortcuts'):'F2',
    _tr('印刷', 'Print'):'Ctrl+P',
    _tr('新規', 'New'):'Ctrl+N',_tr('編集ファイルを開く', 'Open project'):'Ctrl+O',_tr('編集内容を保存（.psa）', 'Save project (.psa)'):'Ctrl+S',
    _tr('説明書', 'Manual'):'F1',_tr('作業終了', 'Finish'):'Ctrl+W',_tr('写真・画像・動画を追加', 'Add photos or videos'):'Insert',
    _tr('リストから除外', 'Remove from list'):'Delete',_tr('先頭', 'First'):'Alt+Home','↑':'Alt+Up','↓':'Alt+Down',_tr('末尾', 'Last'):'Alt+End',
    _tr('アルバムを作成', 'Create album'):'Ctrl+E',
}
SLIDE = {
    _tr('ショートカットキー', 'Keyboard shortcuts'):'F2',
    _tr('新規（出力サイズ）', 'New (output size)'):'Ctrl+N',_tr('開く', 'Open'):'Ctrl+O',_tr('保存', 'Save'):'Ctrl+S',_tr('説明書', 'Manual'):'F1',
    _tr('作業終了', 'Finish'):'Ctrl+W',_tr('↶ 取り消す', '↶ Undo'):'Ctrl+Z',_tr('↷ やり直す', '↷ Redo'):'Ctrl+Y',
    _tr('写真追加', 'Add photos'):'Insert',_tr('MP4を作成', 'Create MP4'):'Ctrl+E',
}


def label_buttons(parent,bindings):
    """Index actual controls so shortcuts honor visibility, state and command."""
    by_key = {}
    def visit(container):
        for child in container.winfo_children():
            if isinstance(child,(ttk.Button,tk.Button)):
                name = str(child.cget('text'))
                if name in bindings:
                    key = bindings[name]
                    by_key.setdefault(key,[]).append(child)
            elif not isinstance(child,tk.Toplevel):
                visit(child)
    visit(parent)
    return by_key


def shortcut_name(symbol, state, window_system):
    """Use only shortcut modifiers. On Windows Mod1 means Num Lock."""
    alt_mask = 0x20000 if window_system == 'win32' else (8 | 0x20000)
    parts = [name for name, mask in (('Ctrl', 4), ('Shift', 1), ('Alt', alt_mask))
             if state & mask]
    if len(symbol) == 1:
        symbol = symbol.upper()
    symbol = {'Return': 'Enter', 'KP_Enter': 'Enter', 'Escape': 'Esc'}.get(symbol, symbol)
    return '+'.join([*parts, symbol])


def bind_keys(root, dispatch):
    window_system = root.tk.call('tk', 'windowingsystem')
    tag = 'PicalmoShortcuts'
    known = set().union(*(mapping.values() for mapping in (IMAGE, BATCH, ALBUM, SLIDE)),
                        set(IMAGE_ALIASES), {'Alt+'+k for k in GROUPS})

    def pressed(event):
        symbol = event.keysym
        if window_system == 'win32' and 65 <= event.keycode <= 90:
            symbol = chr(event.keycode)
        key = shortcut_name(symbol, event.state, window_system)
        if key in known:
            return dispatch(key, event)

    def install(widget):
        if widget.winfo_toplevel() == root and tag not in widget.bindtags():
            widget.bindtags((tag, *widget.bindtags()))

    def visit(widget):
        install(widget)
        for child in widget.winfo_children():
            if not isinstance(child, tk.Toplevel):
                visit(child)

    # The shared bindtag must outlive document palettes and batch dialogs.
    owner = root._root()
    if not owner.bind_class(tag, '<KeyPress>'):
        owner.bind_class(tag, '<KeyPress>', pressed)
    visit(root)
    root.bind('<Map>', lambda event: install(event.widget), add='+')
