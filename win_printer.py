"""Windows print setup and GDI output. All native handles belong to Printer."""
from language import translate as _tr
import ctypes as C
from ctypes import wintypes as W
import sys


class PrintDialog(C.Structure):
    _fields_ = [
        ('lStructSize', W.DWORD), ('hwndOwner', W.HWND), ('hDevMode', W.HGLOBAL),
        ('hDevNames', W.HGLOBAL), ('hDC', W.HDC), ('Flags', W.DWORD),
        *((n,W.WORD) for n in ('nFromPage','nToPage','nMinPage','nMaxPage','nCopies')),
        *((n,C.c_void_p) for n in ('hInstance','lCustData','lpfnPrintHook','lpfnSetupHook',
                                    'lpPrintTemplateName','lpSetupTemplateName','hPrintTemplate','hSetupTemplate'))]


class DocInfo(C.Structure):
    _fields_ = [('cbSize',C.c_int),('name',W.LPCWSTR),('output',W.LPCWSTR),
                ('datatype',W.LPCWSTR),('flags',W.DWORD)]


class Printer:
    def __init__(self,owner):
        if sys.platform!='win32':
            raise OSError(_tr('印刷にはWindowsのプリンタードライバーが必要です。', 'Printing requires a Windows printer driver.'))
        self.owner = owner
        self.dialog = PrintDialog()
        self.gdi = C.WinDLL('gdi32',use_last_error=True)
        self.kernel = C.WinDLL('kernel32',use_last_error=True)
        self.common = C.WinDLL('comdlg32')
        self.common.PrintDlgW.argtypes = [C.POINTER(PrintDialog)]
        self.kernel.GlobalLock.argtypes = [W.HGLOBAL]
        self.kernel.GlobalLock.restype = C.c_void_p
        self.kernel.GlobalUnlock.argtypes = self.kernel.GlobalFree.argtypes = [W.HGLOBAL]
        self.kernel.GlobalFree.restype = W.HGLOBAL
        self.gdi.GetDeviceCaps.argtypes = [W.HDC,C.c_int]
        self.gdi.StartDocW.argtypes = [W.HDC,C.POINTER(DocInfo)]
        for name in ('DeleteDC','StartPage','EndPage','EndDoc','AbortDoc'):
            getattr(self.gdi,name).argtypes = [W.HDC]

    def setup(self,default=False):
        # Keep the driver's DEVMODE/DEVNAMES between visits to print setup.
        old_dc = self.dialog.hDC
        self.dialog.hDC = None
        self.dialog.lStructSize = C.sizeof(PrintDialog)
        self.dialog.hwndOwner = self.owner
        self.dialog.Flags = 0x100 | (0x400 if default else 0x40)  # RETURNDC, RETURNDEFAULT / PRINTSETUP
        if not self.common.PrintDlgW(C.byref(self.dialog)):
            self.dialog.hDC = old_dc
            error = self.common.CommDlgExtendedError()
            if error and not default:
                raise OSError(f"{_tr('プリンター設定を取得できませんでした（', 'Could not read printer settings (')}{error:#x}）。")
            return False
        if old_dc:
            self.gdi.DeleteDC(old_dc)
        dc = self.dialog.hDC
        def cap(code):
            return self.gdi.GetDeviceCaps(dc,code)
        dx,dy = cap(88),cap(90)
        self.pixels = cap(8),cap(10)
        if min(dx,dy,*self.pixels) <= 0:
            raise OSError(_tr('プリンターから印刷可能範囲を取得できません。', 'Could not read the printable area.'))
        self.area = self.pixels[0]*25.4/dx,self.pixels[1]*25.4/dy
        self.paper = cap(110)*25.4/dx,cap(111)*25.4/dy
        self.offset = cap(112)*25.4/dx,cap(113)*25.4/dy
        self.name = _tr('プリンター', 'Printer')
        ptr = self.kernel.GlobalLock(self.dialog.hDevNames)
        if ptr:
            try:
                index = (W.WORD*4).from_address(ptr)[1]
                self.name = C.wstring_at(ptr+index*C.sizeof(C.c_wchar))
            finally:
                self.kernel.GlobalUnlock(self.dialog.hDevNames)
        return True

    def print_pages(self,title,pages):
        from PIL import ImageWin
        dc = self.dialog.hDC
        info = DocInfo(C.sizeof(DocInfo),title,None,None,0)
        if self.gdi.StartDocW(dc,C.byref(info))<=0:
            raise OSError(_tr('印刷を開始できませんでした。プリンターの状態を確認してください。', 'Could not start printing. Check the printer.'))
        try:
            for image in pages:
                if self.gdi.StartPage(dc)<=0:
                    raise OSError(_tr('印刷ページを開始できません。', 'Could not start the page.'))
                ImageWin.Dib(image).draw(ImageWin.HDC(dc),(0,0,*self.pixels))
                if self.gdi.EndPage(dc)<=0:
                    raise OSError(_tr('ページをプリンターに送れませんでした。', 'Could not send the page to the printer.'))
            if self.gdi.EndDoc(dc)<=0:
                raise OSError(_tr('印刷を完了できませんでした。', 'Could not finish printing.'))
        except BaseException:
            self.gdi.AbortDoc(dc)
            raise

    def close(self):
        if self.dialog.hDC:
            self.gdi.DeleteDC(self.dialog.hDC)
        for handle in (self.dialog.hDevMode,self.dialog.hDevNames):
            if handle:
                self.kernel.GlobalFree(handle)
        self.dialog = PrintDialog()
