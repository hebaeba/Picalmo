"""Windows image clipboard, with PNG (alpha) and standard CF_DIB fallback."""
from language import translate as _tr
import io
import sys
from PIL import Image, ImageGrab


def clipboard_payloads(image):
    rgba = image.convert('RGBA')
    png = io.BytesIO()
    rgba.save(png, format='PNG')
    # Standard 24-bit DIB is widely understood, but cannot carry alpha.
    rgb = Image.new('RGB', rgba.size, 'white')
    rgb.paste(rgba, mask=rgba.getchannel('A'))
    bmp = io.BytesIO()
    rgb.save(bmp, format='BMP')
    return png.getvalue(), bmp.getvalue()[14:]


def copy_image(image, hwnd):
    if sys.platform != 'win32':
        raise RuntimeError(_tr('クリップボードへの画像コピーはWindows版で利用できます。', 'Clipboard image copying requires Windows.'))
    import ctypes as c
    from ctypes import wintypes as w
    user = c.WinDLL('user32', use_last_error=True)
    kernel = c.WinDLL('kernel32', use_last_error=True)
    for library, name, args, result in (
        (user, 'OpenClipboard', [w.HWND], w.BOOL),
        (user, 'CloseClipboard', [], w.BOOL),
        (user, 'EmptyClipboard', [], w.BOOL),
        (user, 'RegisterClipboardFormatW', [w.LPCWSTR], w.UINT),
        (user, 'SetClipboardData', [w.UINT, w.HANDLE], w.HANDLE),
        (kernel, 'GlobalAlloc', [w.UINT, c.c_size_t], w.HGLOBAL),
        (kernel, 'GlobalLock', [w.HGLOBAL], c.c_void_p),
        (kernel, 'GlobalUnlock', [w.HGLOBAL], w.BOOL),
        (kernel, 'GlobalFree', [w.HGLOBAL], w.HGLOBAL),
    ):
        fn = getattr(library, name)
        fn.argtypes, fn.restype = args, result
    png_format = user.RegisterClipboardFormatW('PNG')
    if not png_format:
        raise OSError(_tr('PNGのクリップボード形式を登録できませんでした。', 'Could not register the PNG clipboard format.'))
    handles = []
    opened = False
    try:
        for fmt, data in zip((png_format, 8), clipboard_payloads(image)):
            handle = kernel.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
            if not handle:
                raise MemoryError(_tr('クリップボード用のメモリを確保できませんでした。', 'Could not allocate clipboard memory.'))
            handles.append([fmt, handle])
            ptr = kernel.GlobalLock(handle)
            if not ptr:
                raise OSError(_tr('クリップボード用メモリをロックできませんでした。', 'Could not lock clipboard memory.'))
            try:
                c.memmove(ptr, data, len(data))
            finally:
                kernel.GlobalUnlock(handle)
        opened = bool(user.OpenClipboard(hwnd))
        if not opened:
            raise OSError(_tr('クリップボードを開けませんでした。他のアプリの処理が終わってから再試行してください。', 'Clipboard busy. Try again after the other application finishes.'))
        if not user.EmptyClipboard():
            raise OSError(_tr('クリップボードを更新できませんでした。', 'Could not update the clipboard.'))
        for entry in handles:
            fmt, handle = entry
            if not user.SetClipboardData(fmt, handle):
                raise OSError(_tr('クリップボードへの画像コピーを完了できませんでした。', 'Could not finish copying the image.'))
            entry[1] = None  # Ownership transferred to Windows.
    finally:
        if opened:
            user.CloseClipboard()
        for _, handle in handles:
            if handle:
                kernel.GlobalFree(handle)


def read_image():
    data = ImageGrab.grabclipboard()
    if not isinstance(data, Image.Image):
        raise ValueError(_tr('クリップボードに貼り付け可能な画像がありません。画像そのものをコピーしてください。', 'No image on the clipboard. Copy an image first.'))
    try:
        return data.convert('RGBA')
    finally:
        data.close()
