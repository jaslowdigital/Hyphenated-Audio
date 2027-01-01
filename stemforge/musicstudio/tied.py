"""Ends a helper program when the studio that started it is gone, also when its window was closed with the X or it crashed.
Otherwise a download would go on unseen, and the next start would write to the same files."""

import os
import sys
import threading
import time


def tie() -> None:
    """The studio holds the other end of stdin and never writes to it, so that closing means it's gone."""
    def wait():
        if os.name == "nt":
            # A blocked read would freeze Windows when a library loads. So only look.
            import ctypes
            import msvcrt
            pipe = ctypes.c_void_p(msvcrt.get_osfhandle(0))
            while ctypes.windll.kernel32.PeekNamedPipe(pipe, None, 0, None, None, None):
                time.sleep(0.5)
        else:
            while os.read(0, 4096):
                pass
        os._exit(1)
    if os.environ.pop("HYPHENATED_TIED", "") and sys.stdin:
        threading.Thread(target=wait, daemon=True).start()
