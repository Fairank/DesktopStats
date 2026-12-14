"""Voltage for a single Windows battery, using only read-only battery queries."""
import ctypes as c
import uuid

_GUID = uuid.UUID("72631e54-78a4-11d0-bcf7-00aa00b7b32a").bytes_le


def read_voltage():
    # Multiple batteries have no single pack voltage. Don't combine them.
    cfg = c.WinDLL("cfgmgr32.dll")
    dword, ptr = c.c_uint32, c.c_void_p
    paths = c.create_unicode_buffer(4096)
    interfaces = cfg.CM_Get_Device_Interface_ListW
    interfaces.argtypes = [ptr, c.c_wchar_p, ptr, dword, dword]
    if interfaces(_GUID, None, paths, len(paths), 0) != 0:
        return None
    names = paths[:].rstrip("\0").split("\0")
    if len(names) != 1 or not names[0]:
        return None
    kernel = c.WinDLL("kernel32.dll")
    kernel.CreateFileW.restype = ptr
    kernel.CreateFileW.argtypes = [c.c_wchar_p, dword, dword, ptr, dword, dword, ptr]
    kernel.DeviceIoControl.argtypes = [ptr, dword, ptr, dword, ptr, dword, ptr, ptr]
    kernel.CloseHandle.argtypes = [ptr]
    handle = kernel.CreateFileW(names[0], 0x80000000, 3, None, 3, 0, None)
    if handle in (None, ptr(-1).value):
        return None
    try:
        def query(code, request, response):
            size = dword()
            return (kernel.DeviceIoControl(handle, code, c.byref(request), c.sizeof(request),
                    c.byref(response), c.sizeof(response), c.byref(size), None)
                    and size.value == c.sizeof(response))

        tag = dword()
        if not query(0x294040, dword(0), tag) or not tag.value:  # IOCTL_BATTERY_QUERY_TAG
            return None
        wait = (dword * 5)(tag.value, 0, 0, 0, 0)
        status = (dword * 4)()
        if query(0x29404C, wait, status) and 0 < status[2] < 100000:  # QUERY_STATUS, mV
            return status[2] / 1000
    finally:
        kernel.CloseHandle(handle)
    return None
