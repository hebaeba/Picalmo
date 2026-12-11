"""GUI regression tests for selection, deletion and overwrite decisions (requires display)."""
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from test_batch_workspace import widgets, wait, tk, ttk, app_module, ui, ops


def test():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        files = [base/f'photo{i}.png' for i in range(4)]
        for p in files:
            Image.new('RGB',(80,40),'red').save(p)
        originals = [p.read_bytes() for p in files]
        dest = base/'out'; dest.mkdir()
        root = tk.Tk()
        try:
            app = app_module.App(root); app.tabs.select(app.image_page); root.update()
            editor = app.image_editor
            def load():
                with patch.object(ui.fd,'askopenfilenames',return_value=tuple(map(str,files))):
                    editor.batch_dialog()
                root.update()
                panel = editor.batch_panel
                tree = next(w for w in widgets(panel) if isinstance(w,ttk.Treeview))
                def button(label):
                    return next(w for w in widgets(panel) if isinstance(w,ttk.Button) and str(w.cget('text')).partition('\n')[0]==label)
                return tree,button
            def save():
                with patch.object(ui.fd,'askdirectory',return_value=str(dest)):
                    button('保存先を選択して開始').invoke()
                    wait(root,lambda:not editor.busy)
            tree,button = load()
            assert str(tree.cget('selectmode'))=='extended'
            # Remove rows before all of their thumbnails have necessarily loaded.
            tree.selection_set('1','3');root.update();button('削除').invoke();root.update()
            assert tree.get_children()==('0','2')
            wait(root,lambda:all(tree.item(i,'image') for i in ('0','2')))
            button('全選択').invoke();root.update()
            assert set(tree.selection())=={'0','2'}
            button('右90°').invoke();root.update()
            assert all(tree.item(i,'values')[0]=='90°' for i in ('0','2'))
            button('元に戻す').invoke();root.update()
            assert all(tree.item(i,'values')[0]=='0°' for i in ('0','2'))
            button('右90°').invoke();root.update()
            # Save every remaining row, regardless of current selection.
            tree.selection_set('0');root.update();save()
            assert {p.name for p in dest.iterdir()}=={files[i].name for i in (0,2)}
            assert all(ops.read_image(dest/files[i].name).size==(40,80) for i in (0,2))
            button('全選択').invoke();button('削除').invoke();root.update()
            assert not tree.get_children()
            with patch.object(ui.mb,'showinfo') as info,patch.object(ui.fd,'askdirectory') as chooser:
                button('保存先を選択して開始').invoke();assert info.called and not chooser.called
            assert [p.read_bytes() for p in files]==originals
            # Existing destinations: use actual dialog buttons, not mocked decisions.
            tree,button=load()
            def reset_outputs():
                for p in dest.iterdir():p.unlink()
                for p in files:Image.new('RGB',(5,5),'blue').save(dest/p.name)
            def decisions(labels):
                pending=list(labels); seen=[]
                def poll():
                    if not editor.busy:return
                    win=root.grab_current()
                    if isinstance(win,tk.Toplevel) and win.title()=='上書きの確認':
                        seen.append(win)
                        label=pending.pop(0) if pending else '全て中止'
                        root.after(1,poll)
                        next(w for w in widgets(win) if isinstance(w,ttk.Button) and str(w.cget('text')).partition('\n')[0]==label).invoke()
                    else:root.after(1,poll)
                root.after(1,poll)
                save()
                assert not pending and len(seen)==len(labels),(pending,len(seen))
            reset_outputs();decisions(['OK','以降全て'])
            assert all(ops.read_image(dest/p.name).size==(80,40) for p in files)
            # The all-overwrite policy must not carry over into the next save.
            reset_outputs();decisions(['OK','全て中止'])
            assert ops.read_image(dest/files[0].name).size==(80,40)
            assert all(ops.read_image(dest/p.name).size==(5,5) for p in files[1:])
            assert any('（中止）' in str(w.cget('text')) for w in widgets(editor.batch_panel) if isinstance(w,ttk.Label))
            reset_outputs();decisions(['別名で保存','全て中止'])
            assert ops.read_image(dest/'photo0(1).png').size==(80,40)
            assert all(ops.read_image(dest/p.name).size==(5,5) for p in files)
            assert [p.read_bytes() for p in files]==originals
        finally:
            root.destroy()

if __name__=='__main__':
    test();print('PASS: multiple selection, deletion, batch rotation, empty list, save all remaining, overwrite once/all/cancel/rename and per-run reset')
