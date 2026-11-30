"""Windows file identity, pinned handles, and a recycle-only Shell operation."""
from contextlib import contextmanager, ExitStack
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
import hashlib
import msvcrt
import os
from pathlib import Path
import re
import uuid

kernel = ct.WinDLL("kernel32", use_last_error=True)
shell = ct.WinDLL("shell32", use_last_error=True)
ole = ct.WinDLL("ole32", use_last_error=True)
HANDLE = wt.HANDLE
SHARES = 1 | 2 | 4
DIRECTORY = 0x10
REPARSE = 0x400
READONLY = 1
DELETE = 0x10000
ATTRIBUTES = 0x80
GENERIC_READ = 0x80000000

class Info(ct.Structure):
    _fields_ = [
        ("attributes", wt.DWORD), ("created", wt.FILETIME), ("accessed", wt.FILETIME),
        ("modified", wt.FILETIME), ("volume", wt.DWORD), ("size_high", wt.DWORD),
        ("size_low", wt.DWORD), ("links", wt.DWORD), ("id_high", wt.DWORD), ("id_low", wt.DWORD)
    ]

class Rename(ct.Structure):
    _fields_ = [("flags", wt.DWORD), ("root", HANDLE), ("length", wt.DWORD), ("filename", wt.WCHAR * 1)]

def signature(fn, args, result):
    fn.argtypes = args
    fn.restype = result
    return fn

create = signature(kernel.CreateFileW, [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.c_void_p, wt.DWORD, wt.DWORD, HANDLE], HANDLE)
close = signature(kernel.CloseHandle, [HANDLE], wt.BOOL)
query = signature(kernel.GetFileInformationByHandle, [HANDLE, ct.POINTER(Info)], wt.BOOL)
canonical = signature(kernel.GetFinalPathNameByHandleW, [HANDLE, wt.LPWSTR, wt.DWORD, wt.DWORD], wt.DWORD)
set_info = signature(kernel.SetFileInformationByHandle, [HANDLE, ct.c_int, ct.c_void_p, wt.DWORD], wt.BOOL)
drive_type = signature(kernel.GetDriveTypeW, [wt.LPCWSTR], wt.UINT)

class SafetyError(ValueError):
    pass

@dataclass(frozen=True)
class Stamp:
    identity: str
    bytes: int
    modified: str

def key(path):
    return os.path.normcase(str(path)).casefold()

def path_from(path):
    path = Path(path)
    if not path.is_absolute() or not re.fullmatch(r"[A-Za-z]:", path.drive):
        raise SafetyError("Use a local Windows drive path.")
    if any(part in ("..", ".") or ":" in part or part.endswith((" ", ".")) for part in path.parts[1:]):
        raise SafetyError("Unsafe or ambiguous file path.")
    return path

def opened(path, access=ATTRIBUTES, share=SHARES):
    handle = create(str(path), access, share, None, 3, 0x02000000 | 0x00200000, None)
    if handle in (None, ct.c_void_p(-1).value):
        err = ct.get_last_error()
        if err in (2, 3):
            raise FileNotFoundError(str(path))
        raise OSError(err, ct.FormatError(err).strip())
    return handle

def info(handle):
    value = Info()
    if not query(handle, ct.byref(value)):
        raise ct.WinError(ct.get_last_error())
    return value

def stamp_info(value):
    identity = f"{value.volume:08x}:{value.id_high:08x}{value.id_low:08x}"
    if not (value.id_high or value.id_low):
        raise SafetyError("The volume does not provide a stable file identity.")
    return Stamp(identity, (value.size_high << 32) | value.size_low,
                 str((value.modified.dwHighDateTime << 32) | value.modified.dwLowDateTime))

def ensure_path(handle, path, directory=False):
    stat = info(handle)
    if stat.attributes & REPARSE or bool(stat.attributes & DIRECTORY) != directory:
        raise SafetyError("The path contains a link, junction, or unexpected file type.")
    buffer = ct.create_unicode_buffer(32768)
    count = canonical(handle, buffer, len(buffer), 0)
    if not 0 < count < len(buffer):
        raise SafetyError("Windows could not verify the canonical path.")
    actual = buffer.value.removeprefix("\\\\?\\")
    if key(actual.rstrip("\\")) != key(str(path).rstrip("\\")):
        raise SafetyError("The path changed or is an alias.")
    return stat

@contextmanager
def parents(path):
    """Keep ancestors from being renamed while a checked name is in use."""
    with ExitStack() as stack:
        for parent in reversed(path.parents):
            handle = opened(parent, share=1 | 2)
            stack.callback(close, handle)
            ensure_path(handle, parent, directory=True)
        yield

def inspect(path, directory=False):
    path = path_from(path)
    with parents(path):
        handle = opened(path)
        try:
            return stamp_info(ensure_path(handle, path, directory))
        finally:
            close(handle)

@contextmanager
def locked(path, mutate=False, allow_readonly=False, allow_hardlinks=False):
    path = path_from(path)
    with parents(path):
        handle = opened(path, GENERIC_READ | (DELETE if mutate else 0), share=1)
        fd = None
        try:
            details = ensure_path(handle, path)
            if not allow_hardlinks and details.links != 1:
                raise SafetyError("The file has another hard link.")
            if mutate and not allow_readonly and details.attributes & READONLY:
                raise SafetyError("The file is read-only.")
            fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
            with os.fdopen(fd, "rb") as stream:
                yield handle, stream, stamp_info(details)
        finally:
            if fd is None:
                close(handle)

def digest(stream, stop):
    h = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        if stop.is_set():
            from transfer import Stopped
            raise Stopped()
        h.update(chunk)
    return h.hexdigest()

def rename_open(handle, target):
    target = path_from(target)
    name = str(target).encode("utf-16-le")
    size = max(ct.sizeof(Rename), Rename.filename.offset + len(name) + 2)
    raw = ct.create_string_buffer(size)
    request = Rename.from_buffer(raw)
    request.length = len(name)
    ct.memmove(ct.addressof(raw) + Rename.filename.offset, name, len(name))
    if not set_info(handle, 3, raw, size):
        raise ct.WinError(ct.get_last_error())

def delete_open(handle):
    requested = ct.c_ubyte(1)
    if not set_info(handle, 4, ct.byref(requested), ct.sizeof(requested)):
        raise ct.WinError(ct.get_last_error())

def movable_on_same_volume(a, b):
    return a.drive.casefold() == b.drive.casefold()

def guid(value):
    return (ct.c_ubyte * 16).from_buffer_copy(uuid.UUID(value).bytes_le)

def com_call(pointer, slot, result, args, *values):
    table = ct.cast(pointer, ct.POINTER(ct.POINTER(ct.c_void_p)))[0]
    return ct.WINFUNCTYPE(result, ct.c_void_p, *args)(table[slot])(pointer, *values)

class RecycleInfo(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("bytes", ct.c_int64), ("items", ct.c_int64)]

def recycle_preflight(path):
    qry = signature(shell.SHQueryRecycleBinW, [wt.LPCWSTR, ct.POINTER(RecycleInfo)], ct.c_long)
    state = RecycleInfo()
    state.size = ct.sizeof(state)
    if drive_type(path.anchor) != 3 or qry(path.anchor, ct.byref(state)) < 0:
        raise SafetyError("Windows Recycle Bin is unavailable for this drive.")

def recycle(path):
    """Request FOFX_RECYCLEONDELETE. An unsupported request is an error."""
    path = path_from(path)
    recycle_preflight(path)
    hr = signature(ole.CoInitializeEx, [ct.c_void_p, wt.DWORD], ct.c_long)(None, 2)
    if hr < 0:
        raise SafetyError("Windows could not initialize Recycle Bin access.")
    op, item = ct.c_void_p(), ct.c_void_p()
    try:
        create_com = signature(ole.CoCreateInstance, [ct.c_void_p, ct.c_void_p, wt.DWORD, ct.c_void_p, ct.c_void_p], ct.c_long)
        cls = guid("3ad05575-8857-4850-9277-11b85bdb8e09")
        iid = guid("947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8")
        if create_com(ct.byref(cls), None, 1, ct.byref(iid), ct.byref(op)) < 0:
            raise SafetyError("Windows could not open the recycle operation.")
        create_item = signature(shell.SHCreateItemFromParsingName, [wt.LPCWSTR, ct.c_void_p, ct.c_void_p, ct.c_void_p], ct.c_long)
        iid = guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")
        if create_item(str(path), None, ct.byref(iid), ct.byref(item)) < 0:
            raise SafetyError("Windows could not address the selected file.")
        def call(slot, args=(), *values):
            if com_call(op, slot, ct.c_long, args, *values) != 0:
                raise SafetyError("Windows refused to recycle the selected file.")
        # Recycle-only, fail early, and suppress fallback/error UI.
        call(5, (wt.DWORD,), 0x00080000 | 0x00100000 | 0x0400 | 0x0004)
        call(18, (ct.c_void_p, ct.c_void_p), item, None)
        call(21)
        aborted = wt.BOOL()
        call(22, (ct.POINTER(wt.BOOL),), ct.byref(aborted))
        if aborted.value or path.exists():
            raise SafetyError("The Recycle Bin operation was cancelled or unavailable.")
    finally:
        if item.value: com_call(item, 2, wt.ULONG, ())
        if op.value: com_call(op, 2, wt.ULONG, ())
        ole.CoUninitialize()
