"""Open a local HTML file with the browser registered for web links."""
import ctypes
import subprocess
import sys
import webbrowser
from pathlib import Path
from language import translate as tr


def open_html(path):
    path = Path(path).resolve(strict=True)
    uri = path.as_uri()
    if sys.platform == 'win32':
        from ctypes import wintypes
        query = ctypes.windll.shlwapi.AssocQueryStringW
        query.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
                          wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        exe = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(exe))
        if query(0x1000, 2, 'https', 'open', exe, ctypes.byref(length)) == 0 and exe.value:
            subprocess.Popen([exe.value, uri])
            return
    elif webbrowser.open_new_tab(uri):
        return
    raise OSError(tr('既定のブラウザを起動できませんでした。', 'Could not open the default browser.'))
