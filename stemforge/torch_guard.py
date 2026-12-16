"""Load PyTorch once, up front, on the main thread, and quarantine it if it won't load.

Why: PyTorch is optional here, but other packages import it behind our back (Basic Pitch probes TensorFlow and
coremltools, and those import torch when it's installed). When a torch install is broken (a CUDA wheel without
its DLLs, a half-finished upgrade, a torch / torchaudio version mismatch), the first attempt fails and is often
swallowed as an ImportError, and the next attempt then dies with a confusing
"partially initialized module 'torch' has no attribute '_logging'", taking the whole job with it.

`preload()` imports torch once. If that fails it removes the half-loaded pieces and marks torch as missing
(sys.modules["torch"] = None), so every later `import torch` is a clean ImportError: Basic Pitch falls back to
ONNX, the voice check reports itself as unavailable, and the job still finishes. The real error is kept for the
status line.
"""

from __future__ import annotations

import importlib.util
import sys

_error: str | None = None
_done = False


def preload() -> str | None:
    """Import torch if it's installed. Returns None when it loaded (or isn't installed), else the error text."""
    global _error, _done
    if _done:
        return _error
    _done = True
    if "torch" in sys.modules:                     # already loaded (or already quarantined)
        return _error
    try:
        if importlib.util.find_spec("torch") is None:
            return None
    except (ImportError, ValueError):
        return None
    try:
        import torch  # noqa: F401
    except BaseException as e:                     # noqa: BLE001: a broken DLL can raise almost anything
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        _error = f"{type(e).__name__}: {e}"
        for name in [n for n in sys.modules if n == "torch" or n.startswith("torch.")]:
            del sys.modules[name]
        sys.modules["torch"] = None                # type: ignore[assignment]  # later imports: clean ImportError
        print(f"WARNING: PyTorch is installed but won't load, so the parts that need it are switched off.\n"
              f"  {_error}\n"
              f"  Fix: reinstall it with  python scripts/install_extras.py --only torch  (see README).")
    return _error


def error() -> str | None:
    """The load error from preload(), or None."""
    return _error


def status() -> str:
    return "PyTorch: **not loading** (see the console; reinstall with install_extras --only torch)" if _error else ""
