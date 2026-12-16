"""Apollo (https://github.com/JusperLee/Apollo): restores music damaged by lossy compression. Runs Apollo's own
inference.py from the clone in ./engines/apollo/repo, in overlapping 10-second chunks."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as c  # noqa: E402

a = c.args({"--chunk": dict(type=float, default=10.0)})
repo = Path(a.engine_dir) / "repo"
if not (repo / "inference.py").is_file():
    c.fail(f"Apollo's code isn't in {repo}; run: python scripts/install_extras.py --only apollo")
sys.path.insert(0, str(repo))
import inference as apollo  # noqa: E402  (Apollo's inference.py)

x, sr = c.load(a.src)
src = a.src
if sr != apollo.SAMPLE_RATE:
    src = str(Path(a.dst).with_name("in44.wav"))
    c.save(src, c.resample(x, sr, apollo.SAMPLE_RATE), apollo.SAMPLE_RATE)
apollo.run_inference(src, a.dst, apollo.OFFICIAL_CHECKPOINT, "auto", chunk_seconds=a.chunk, overlap_seconds=1.0,
                     chunk_batch_size=1, chunk_pad_seconds=1.0)
