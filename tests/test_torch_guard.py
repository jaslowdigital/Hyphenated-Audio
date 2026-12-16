"""A broken PyTorch install must not take a job down: it's quarantined so later imports fail cleanly."""

import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(tmp_path, code: str) -> subprocess.CompletedProcess:
    fake = tmp_path / "fake" / "torch"
    fake.mkdir(parents=True)
    # mimics a torch whose __init__ dies halfway, leaving submodules behind
    (fake / "_C.py").write_text("")
    (fake / "__init__.py").write_text("import torch._C\nraise ImportError('DLL load failed while importing _C')\n")
    env_path = f"{fake.parent}{__import__('os').pathsep}{ROOT}"
    return subprocess.run([sys.executable, "-c", textwrap.dedent(code)], capture_output=True, text=True,
                          env={**__import__('os').environ, "PYTHONPATH": env_path}, timeout=120)


def test_broken_torch_is_quarantined(tmp_path):
    r = _run(tmp_path, """
        import importlib.util, sys
        from stemforge import torch_guard, voicecheck
        err = torch_guard.preload()
        assert err and "DLL load failed" in err, err
        assert not any(n.startswith("torch.") for n in sys.modules)
        try:
            import torch
        except ImportError:
            pass
        else:
            raise AssertionError("torch imported")
        assert importlib.util.find_spec("torch") is None
        assert not voicecheck.available() and voicecheck.status() == ""
        assert "not loading" in torch_guard.status()
        print("OK")
    """)
    assert r.returncode == 0 and "OK" in r.stdout, r.stdout + r.stderr


def test_no_torch_is_quiet():
    from stemforge import torch_guard
    torch_guard.preload()
    assert torch_guard.error() is None or "torch" not in sys.modules or sys.modules["torch"] is None
