"""Keep API keys encrypted at rest.

On Windows keys are encrypted with DPAPI (CryptProtectData): only the same
Windows user on the same machine can decrypt them, so copying the settings
file elsewhere does not leak the keys. Other systems store them base64
encoded (not encrypted) and say so with a "plain:" prefix.
"""

from __future__ import annotations

import base64
import sys

_DPAPI = "dpapi:"
_PLAIN = "plain:"
_ENTROPY = b"ps5-altyazi-api-key"


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class DataBlob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(raw: bytes) -> DataBlob:
        buffer = ctypes.create_string_buffer(raw, len(raw))
        return DataBlob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    source, entropy, out = blob(data), blob(_ENTROPY), DataBlob()
    func = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    # description, reserved, prompt struct are NULL; flag 1 = CRYPTPROTECT_UI_FORBIDDEN
    ok = func(ctypes.byref(source), None, ctypes.byref(entropy), None, None, 1, ctypes.byref(out))
    if not ok:
        raise ValueError("Windows could not decrypt the stored key (different user or PC?)")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def protect(secret: str) -> str:
    raw = secret.encode("utf-8")
    if sys.platform == "win32":
        return _DPAPI + base64.b64encode(_dpapi(raw, encrypt=True)).decode("ascii")
    return _PLAIN + base64.b64encode(raw).decode("ascii")


def unprotect(stored: str) -> str:
    if stored.startswith(_DPAPI):
        if sys.platform != "win32":
            raise ValueError("This key was encrypted on Windows and cannot be read here")
        return _dpapi(base64.b64decode(stored[len(_DPAPI) :]), encrypt=False).decode("utf-8")
    if stored.startswith(_PLAIN):
        return base64.b64decode(stored[len(_PLAIN) :]).decode("utf-8")
    raise ValueError("Unknown key format")


def mask(secret: str) -> str:
    """Show only the start and the end: 'gsk_…Mf0K'."""
    if len(secret) <= 10:
        return "…" + secret[-2:]
    return f"{secret[:4]}…{secret[-4:]}"
