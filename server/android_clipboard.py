"""Screenshot clipboard adapter; device capture stays in the Android client."""
import io
import os
import time
from phone_protocol import PhoneError


def _dib(data):
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        bitmap=io.BytesIO()
        image.convert('RGB').save(bitmap,format='BMP')
    # CF_DIB contains BITMAPINFO and pixels, without the BMP file header.
    return bitmap.getvalue()[14:]


def copy_png(directory,data):
    if os.name!='nt':
        from phone_protocol import copy_png as mac_copy
        return mac_copy(directory,data)
    import ctypes
    from ctypes import wintypes
    user=ctypes.WinDLL('user32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    user.CreateWindowExW.argtypes=[wintypes.DWORD,wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD,
                                  ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,
                                  wintypes.HWND,wintypes.HMENU,wintypes.HINSTANCE,wintypes.LPVOID]
    user.CreateWindowExW.restype=wintypes.HWND
    user.DestroyWindow.argtypes=[wintypes.HWND]
    user.OpenClipboard.argtypes=[wintypes.HWND]
    user.SetClipboardData.argtypes=[wintypes.UINT,wintypes.HANDLE]
    user.SetClipboardData.restype=wintypes.HANDLE
    kernel.GlobalAlloc.argtypes=[wintypes.UINT,ctypes.c_size_t]
    kernel.GlobalAlloc.restype=wintypes.HGLOBAL
    kernel.GlobalLock.argtypes=[wintypes.HGLOBAL]
    kernel.GlobalLock.restype=wintypes.LPVOID
    kernel.GlobalUnlock.argtypes=[wintypes.HGLOBAL]
    kernel.GlobalFree.argtypes=[wintypes.HGLOBAL]
    kernel.GlobalFree.restype=wintypes.HGLOBAL
    window=None;memory=None;opened=False
    try:
        pixels=_dib(data)
        # A message-only hidden owner is required by SetClipboardData; opening
        # with NULL makes EmptyClipboard leave the clipboard without an owner.
        window=user.CreateWindowExW(0,'STATIC','Android Use clipboard',0,0,0,0,0,-3,None,None,None)
        if not window:raise ctypes.WinError(ctypes.get_last_error())
        until=time.monotonic()+1
        while not user.OpenClipboard(window):
            if time.monotonic()>=until:raise ctypes.WinError(ctypes.get_last_error())
            time.sleep(.02)
        opened=True
        memory=kernel.GlobalAlloc(0x0002,len(pixels))
        if not memory:raise ctypes.WinError(ctypes.get_last_error())
        address=kernel.GlobalLock(memory)
        if not address:raise ctypes.WinError(ctypes.get_last_error())
        ctypes.memmove(address,pixels,len(pixels));kernel.GlobalUnlock(memory)
        if not user.EmptyClipboard() or not user.SetClipboardData(8,memory):
            raise ctypes.WinError(ctypes.get_last_error())
        memory=None  # Windows now owns the allocation.
    except (OSError,ValueError) as exc:
        raise PhoneError('clipboard_unavailable','The screenshot could not be copied to the Windows clipboard.') from exc
    finally:
        if opened:user.CloseClipboard()
        if memory:kernel.GlobalFree(memory)
        if window:user.DestroyWindow(window)
