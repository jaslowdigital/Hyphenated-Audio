"""DeepFilterNet (https://github.com/Rikorose/DeepFilterNet): fast noise suppression, trained on speech."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as c  # noqa: E402

# --limit caps the suppression in dB: it's trained on speech, so a cap keeps sung notes it's unsure of
a = c.args({"--limit": dict(type=float, default=18.0)})
import torch  # noqa: E402
from df.enhance import enhance, init_df  # noqa: E402

model, state, _ = init_df(log_file=None, log_level="WARNING")
x, sr = c.load(a.src)
dsr = state.sr()
y = enhance(model, state, torch.from_numpy(c.resample(x, sr, dsr)).contiguous(), atten_lim_db=a.limit or None)
c.save(a.dst, y.cpu().numpy(), dsr)
