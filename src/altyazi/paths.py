"""Paths for native libraries that cannot open non-ASCII Windows paths.

Some C++ libraries (sentencepiece, CTranslate2) open files with narrow-char
APIs, so a folder like "C:/Users/Emirhan Çalık/..." fails to load. Windows
keeps an ASCII 8.3 short name for most folders ("C:/Users/EMIRHA~1/..."),
which those libraries can open.
"""

from __future__ import annotations

import sys
from pathlib import Path


def short_path(path: str | Path) -> str | None:
    """Windows 8.3 short form of an existing path, or None if unavailable."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    get_short = ctypes.windll.kernel32.GetShortPathNameW
    get_short.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
    get_short.restype = wintypes.DWORD
    buffer = ctypes.create_unicode_buffer(1024)
    length = get_short(str(Path(path).resolve()), buffer, len(buffer))
    if length == 0 or length > len(buffer):
        return None
    return buffer.value


def native_path(path: str | Path) -> str:
    """Return a path string that narrow-char native code can open.

    ASCII paths are returned unchanged. Non-ASCII paths are replaced by their
    8.3 short name on Windows when one exists; otherwise returned unchanged.
    """
    text = str(Path(path).resolve()) if not str(path).isascii() else str(path)
    if text.isascii():
        return text
    short = short_path(text)
    return short if short and short.isascii() else text
