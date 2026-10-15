"""Small host adapters shared by the phone preview and Android runtime."""
import errno
import os
import select
import subprocess
import time

WINDOWS = os.name == 'nt'


def lock_file(stream, blocking=True):
    """Lock the first byte on Windows, or the whole file on Unix."""
    descriptor = stream if isinstance(stream, int) else stream.fileno()
    if not WINDOWS:
        import fcntl
        fcntl.flock(descriptor, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        return
    import msvcrt
    while True:
        os.lseek(descriptor, 0, os.SEEK_SET)
        try:
            msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            if not blocking:
                raise BlockingIOError(errno.EAGAIN, 'File is locked') from exc
            time.sleep(.05)


def unlock_file(stream):
    descriptor = stream if isinstance(stream, int) else stream.fileno()
    if WINDOWS:
        import msvcrt
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(descriptor, fcntl.LOCK_UN)


def private_file(descriptor, path):
    # Windows permissions inherit the user's state directory ACL; chmod there
    # controls the read-only bit and does not implement Unix mode bits.
    if WINDOWS:
        os.chmod(path, 0o600)
    else:
        os.fchmod(descriptor, 0o600)


def subprocess_options(detached=False):
    """Keep helper processes hidden while preserving redirected MCP streams."""
    if WINDOWS:
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        flags = subprocess.CREATE_NO_WINDOW
        if detached:
            flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        return {'startupinfo': startup, 'creationflags': flags}
    return {'start_new_session': True} if detached else {}


def pipe_ready(stream, timeout=.1):
    """Windows select accepts sockets only; inspect anonymous pipes instead."""
    if not WINDOWS:
        return bool(select.select([stream], [], [], timeout)[0])
    import ctypes
    import msvcrt
    from ctypes import wintypes
    peek = ctypes.WinDLL('kernel32', use_last_error=True).PeekNamedPipe
    peek.argtypes = [wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                     wintypes.LPVOID, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    peek.restype = wintypes.BOOL
    handle = msvcrt.get_osfhandle(stream.fileno())
    until = time.monotonic() + timeout
    while True:
        available = wintypes.DWORD()
        if not peek(handle, None, 0, None, ctypes.byref(available), None):
            error = ctypes.get_last_error()
            if error in (109, 232):  # Broken/closing pipe: let the reader see EOF.
                return True
            raise ctypes.WinError(error)
        if available.value:
            return True
        remaining = until - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(.01, remaining))
