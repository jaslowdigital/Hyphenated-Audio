"""The detector's engines. Each one gives its own p(AI), with a plain-English breakdown.

| Engine | What it looks at | Needs |
|---|---|---|
| ArtifactNet (Intrect) | A trained network on the codec residue, in 4 s pieces | onnxruntime + model download (CC BY-NC) |
| Fakeprint (lofcz, Deezer ISMIR 2025 method) | Regular spectral peaks left by neural vocoders' upsampling | onnxruntime + 15 KB model (CC BY-NC) |
| SpecTTTra (SONICS, via AIGM Detector) | A spectro-temporal transformer trained on Suno / Udio songs | the aigm-detector package (PyTorch) |
| Music Forensics (Vegoni) | Rule-based signs: frequency cutoff, beat regularity, dynamics, metadata | the music-forensics package |
| Codec fingerprint (built in) | Hyphenated-Audio's RVQ engine: codec frame-rate buzz and frozen noise | nothing |
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import minimum_filter1d
from scipy.signal import find_peaks, resample_poly, stft, welch

from .base import EngineResult, ModelUnavailable, Timer, model_file, onnx_session

SR = 44100


class Engine:
    key = ""
    name = ""
    kind = "model"
    weight = 1.0
    source = ""
    licence = ""
    about = ""

    def result(self, **kw) -> EngineResult:
        kw.setdefault("weight", self.weight)
        return EngineResult(key=self.key, name=self.name, kind=self.kind, source=self.source, licence=self.licence,
                            **kw)

    def ready(self) -> tuple[bool, str]:
        return True, ""

    def run(self, mono: np.ndarray, sr: int, path: Path | None, allow_download: bool, log) -> EngineResult:
        raise NotImplementedError


# ---------------------------------------------------------------- ArtifactNet

class ArtifactNet(Engine):
    key = "artifactnet"
    name = "ArtifactNet (Intrect)"
    source = "https://huggingface.co/intrect/artifactnet"
    licence = "Model CC BY-NC 4.0 (non-commercial), patent pending; runner logic from ArtifactBench (MIT)"
    about = "A trained network that isolates codec residue and scores it, on 7 four-second pieces of the track."
    REPO, FILE, REV = "intrect/artifactnet", "artifactnet_v94_full.onnx", "e915f0dc5962a57536bbe1f78b66adcb48dfae4c"
    CHUNK, N_CHUNKS = 4 * SR, 7
    _sess = None

    def ready(self):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False, "needs onnxruntime"
        return True, ""

    def session(self, allow_download):
        if ArtifactNet._sess is None:
            p = model_file("STEMFORGE_ARTIFACTNET_ONNX", self.REPO, self.FILE, self.REV, allow_download,
                           extra=(self.FILE + ".data",))
            ArtifactNet._sess = onnx_session(p)
        return ArtifactNet._sess

    def run(self, mono, sr, path, allow_download, log):
        sess = self.session(allow_download)
        x = mono if len(mono) >= self.CHUNK else np.pad(mono, (0, self.CHUNK - len(mono)))
        starts = np.linspace(0, len(x) - self.CHUNK, self.N_CHUNKS, dtype=np.int64)
        name_in, name_out = sess.get_inputs()[0].name, sess.get_outputs()[0].name
        probs = []
        for s in starts:
            out = sess.run([name_out], {name_in: x[s:s + self.CHUNK].astype(np.float32).reshape(1, -1)})[0]
            probs.append(float(np.asarray(out).reshape(-1)[0]))
        probs = np.clip(np.nan_to_num(np.asarray(probs), nan=0.5), 0, 1)
        p = float(np.median(probs))
        when = ", ".join(f"{s / SR:.0f}s {q:.0%}" for s, q in zip(starts, probs))
        return self.result(status="ok", p_ai=p, details=[
            f"Median of {len(probs)} four-second pieces: {p:.0%}.",
            f"Per piece: {when}.",
            f"Spread {probs.min():.0%}–{probs.max():.0%}: "
            + ("consistent across the track." if probs.max() - probs.min() < 0.3 else
               "it varies along the track, so parts may differ (an edit, a sample, a re-recorded section)."),
        ])


# ---------------------------------------------------------------- Fakeprint

class Fakeprint(Engine):
    key = "fakeprint"
    name = "Fakeprint (lofcz / Deezer method)"
    source = "https://github.com/lofcz/ai-music-detector"
    licence = "Code MIT; model downloaded from lofcz/ai-music-detector (method CC BY-NC 4.0, non-commercial)"
    about = ("Neural vocoders upsample with transposed convolutions, which leave evenly spaced peaks in the "
             "average spectrum. This measures those peaks between 1 and 8 kHz and scores them. Trained on "
             "Suno ≤ 5 and Udio ≤ 1.5; newer generators may need a new model.")
    REPO, FILE, REV = "lofcz/ai-music-detector", "ai_music_detector.onnx", "d2180598fed79e3f917e8050a00439982466e5c6"
    SR_MODEL, N_FFT, FMIN, FMAX, HULL, MAX_DB, MIN_DB, MAX_S = 16000, 8192, 1000, 8000, 10, 5, -45, 300
    _sess = None

    def ready(self):
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False, "needs onnxruntime"
        return True, ""

    @classmethod
    def fakeprint(cls, mono: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
        """The 1-8 kHz peak profile (reference: lofcz src/python/inference.py), and its frequencies."""
        g = np.gcd(sr, cls.SR_MODEL)
        x = resample_poly(mono, cls.SR_MODEL // g, sr // g)[: cls.MAX_S * cls.SR_MODEL].astype(np.float64)
        pad = cls.N_FFT // 2                                    # torch's center=True, reflect padding
        x = np.pad(x, pad, mode="reflect") if len(x) > pad else np.pad(x, (pad, pad))
        _, _, Z = stft(x, nperseg=cls.N_FFT, noverlap=cls.N_FFT // 2, window="hann", boundary=None, padded=False,
                       scaling="spectrum")
        power = np.abs(Z * (np.hanning(cls.N_FFT + 1)[:-1].sum())) ** 2   # undo scipy's window scaling
        db = 10 * np.log10(np.clip(power, 1e-10, 1e6))
        mean = db.mean(axis=1)
        f = np.linspace(0, cls.SR_MODEL / 2, cls.N_FFT // 2 + 1)
        band = (f >= cls.FMIN) & (f <= cls.FMAX)
        spec = mean[band]
        hull = np.clip(minimum_filter1d(spec, size=cls.HULL, mode="nearest"), cls.MIN_DB, None)
        residue = np.clip(spec - hull, 0, cls.MAX_DB)
        return (residue / (residue.max() + 1e-6)).astype(np.float32), f[band]

    def session(self, allow_download):
        if Fakeprint._sess is None:
            Fakeprint._sess = onnx_session(model_file("STEMFORGE_FAKEPRINT_ONNX", self.REPO, self.FILE, self.REV,
                                                      allow_download))
        return Fakeprint._sess

    def run(self, mono, sr, path, allow_download, log):
        sess = self.session(allow_download)
        fp, freqs = self.fakeprint(mono, sr)
        out = sess.run([sess.get_outputs()[0].name], {sess.get_inputs()[0].name: fp.reshape(1, -1)})[0]
        p = float(np.clip(np.asarray(out).reshape(-1)[0], 0, 1))
        peaks, _ = find_peaks(fp, height=0.5, distance=20)
        top = sorted(peaks, key=lambda i: -fp[i])[:6]
        details = [f"Fingerprint score: {p:.0%}."]
        if len(top):
            details.append("Strongest spectral peaks: " + ", ".join(f"{freqs[i]:.0f} Hz" for i in sorted(top)) + ".")
            if len(top) >= 3:
                gaps = np.diff(sorted(freqs[i] for i in top))
                if np.std(gaps) < 0.1 * np.mean(gaps):
                    details.append(f"They're evenly spaced (about every {np.mean(gaps):.0f} Hz), the pattern "
                                   "an upsampling vocoder leaves.")
        else:
            details.append("No pronounced peaks in the 1–8 kHz fingerprint.")
        return self.result(status="ok", p_ai=p, details=details)


# ---------------------------------------------------------------- SpecTTTra via AIGM Detector

class SpecTTTra(Engine):
    key = "spectttra"
    name = "SpecTTTra (SONICS, via AIGM Detector)"
    source = "https://github.com/shoegazerstella/ai-music-detector"
    licence = "AIGM Detector MIT; SONICS SpecTTTra weights MIT"
    about = ("A spectro-temporal transformer from the SONICS benchmark (ICLR 2025), trained on 97,000 songs "
             "including 49,000 from Suno and Udio. Scores the central two minutes.")
    MODEL = "spectttra-alpha-120s"
    _det = None

    def ready(self):
        import importlib.util
        if importlib.util.find_spec("aigm_detector") is None:
            return False, "install AIGM Detector: pip install git+https://github.com/shoegazerstella/ai-music-detector"
        return True, ""

    def run(self, mono, sr, path, allow_download, log):
        ok, why = self.ready()
        if not ok:
            raise ModelUnavailable(why)
        from aigm_detector.models import get_model
        from aigm_detector.preprocess import AudioInput
        if SpecTTTra._det is None:
            SpecTTTra._det = get_model(self.MODEL)()
        with tempfile.TemporaryDirectory() as tmp:
            if path is None or Path(path).suffix.lower() not in {".wav", ".flac", ".ogg", ".mp3"}:
                import soundfile as sf
                path = Path(tmp) / "audio.wav"
                sf.write(path, mono, sr)
            res = SpecTTTra._det.predict(AudioInput.from_file(str(path)))
        if res is None:
            raise ModelUnavailable("SpecTTTra couldn't load (see AIGM Detector's `aigm-detector doctor`).")
        p = float(res.score)
        return self.result(status="ok", p_ai=p, details=[f"{self.MODEL}: {p:.0%} (confidence {res.confidence:.0%})."])


# ---------------------------------------------------------------- Music Forensics

class MusicForensics(Engine):
    key = "forensics"
    name = "Music Forensics (Vegoni)"
    kind = "evidence"
    weight = 0.5
    source = "https://github.com/Vegoni/music-forensics"
    licence = "No licence published: installed separately by you, not included in Hyphenated-Audio"
    about = ("Rule-based checks: a hard frequency cutoff, an unusually tonal spectrum, a missing room-noise floor, "
             "metronomic beat timing, squashed dynamics, abrupt start / end, and generator names in the tags.")

    def ready(self):
        import importlib.util
        if importlib.util.find_spec("music_forensics") is None:
            return False, "install it: pip install git+https://github.com/Vegoni/music-forensics"
        return True, ""

    def run(self, mono, sr, path, allow_download, log):
        ok, why = self.ready()
        if not ok:
            raise ModelUnavailable(why)
        from music_forensics.analyzers import metadata, spectral, waveform
        with tempfile.TemporaryDirectory() as tmp:
            src = path
            if src is None:
                import soundfile as sf
                src = Path(tmp) / "audio.wav"
                sf.write(src, mono, sr)
            findings = []
            for mod in (metadata, spectral, waveform):
                try:
                    findings += mod.analyze(str(src))
                except Exception as e:
                    log(f"Music Forensics {mod.__name__.rsplit('.', 1)[-1]} check failed: {e}")
        counted = [f for f in findings if getattr(f, "counts_toward_verdict", True)]
        if not counted:
            raise ModelUnavailable("its checks produced no measurements")
        p = float(np.mean([f.score for f in counted]))
        details = [f"{f.label}: {f.score:.0%}" + (f" ({f.evidence[0]})" if f.evidence else "") for f in counted]
        return self.result(status="ok", p_ai=p, details=details)


# ---------------------------------------------------------------- built-in codec fingerprint

class CodecFingerprint(Engine):
    key = "codec"
    name = "Codec fingerprint (Hyphenated-Audio)"
    kind = "evidence"
    weight = 0.3
    source = "built in (RVQ engine from leckminartor/rvq-artifact-remover, MIT)"
    licence = "MIT"
    about = ("Measures the neural-codec traces Hyphenated-Audio's cleanup removes: amplitude buzz at a codec frame "
             "rate (EnCodec 75 Hz, DAC 86 Hz…) and a frozen metallic noise floor. It's a measurement, not a trained "
             "classifier, so its score is uncalibrated and counts for less.")

    def run(self, mono, sr, path, allow_download, log):
        from ..rvq import engine
        y = mono[None, :].astype(np.float64)
        f, pxx = welch(mono[: sr * 60], fs=sr, nperseg=4096)
        hf_share = float(pxx[f >= 4000].sum() / (pxx.sum() + 1e-20))
        if hf_share < 1e-5:
            raise ModelUnavailable("there's almost nothing above 4 kHz to measure (too quiet up there, or band-limited)")
        ratio, rate = self.buzz_line(mono, sr)
        metrics, _ = engine.analyze(y, sr, comb_freq=rate)
        frozen = float(metrics["frozen_band_pct"])
        s_line = 1 / (1 + np.exp(-(ratio - 3.5) / 0.6))
        s_frozen = 1 / (1 + np.exp(-(frozen - 0.4) / 0.1))
        p = float(0.1 + 0.8 * (1 - (1 - 0.85 * s_line) * (1 - 0.6 * s_frozen)))
        return self.result(status="ok", p_ai=p, details=[
            f"Codec frame-rate buzz: strongest at {rate:g} Hz, {ratio:.1f}× its neighbours "
            + ("(a clear narrow line: typical of neural-codec audio)." if ratio > 4 else
               "(borderline)." if ratio > 3 else "(no distinct line: rhythm and hits, not a codec)."),
            f"Frozen noise share of the high band: {frozen:.0%} "
            + ("(high: a static metallic floor)." if frozen > 0.5 else "(normal)." if frozen < 0.3 else "(moderate)."),
            "Uncalibrated: heavy MP3 compression and some synth sounds can look similar.",
        ])

    @staticmethod
    def buzz_line(mono: np.ndarray, sr: int) -> tuple[float, float]:
        """How far the high band's amplitude modulation at a known codec frame rate stands above the strongest
        nearby modulation. A codec leaves one narrow line; rhythm and transients spread across many rates."""
        from scipy.signal import butter, sosfilt
        from ..rvq import engine
        best = (0.0, 75.0)
        for lo, hi in engine._log_band_edges(4000.0, sr):
            band = sosfilt(butter(4, [lo, hi], btype="bandpass", fs=sr, output="sos"), mono[: sr * 120])
            env, fs = engine._band_env(band, sr)
            if env.size < 64:
                continue
            env = env - env.mean()
            X = np.abs(np.fft.rfft(env * np.hanning(len(env))))
            fr = np.fft.rfftfreq(len(env), 1 / fs)
            for rate in engine.KNOWN_CODEC_RATES:
                i = int(np.argmin(np.abs(fr - rate)))
                line = X[max(i - 1, 0):i + 2].max()
                near = (np.abs(fr - rate) > 1.5) & (np.abs(fr - rate) < 10)
                if not near.any():
                    continue
                r = float(line / (np.percentile(X[near], 95) + 1e-12))
                if r > best[0]:
                    best = (r, float(rate))
        return best


class SunoClicks(Engine):
    key = "clicks"
    name = "Suno click fingerprint (suno-declicker)"
    kind = "evidence"
    weight = 0.4
    source = "https://github.com/PotentiallyHuman/suno-declicker"
    licence = "MIT"
    about = ("Looks for the sub-millisecond clicks Suno v5.5 injects, matched by spectral shape against confirmed "
             "Suno clicks. Finding several is a strong sign of Suno; finding none says nothing (most generators, "
             "and older Suno versions, don't make them), so then it doesn't count in the combined score.")

    def run(self, mono, sr, path, allow_download, log):
        from scipy.signal import resample_poly
        from ..declick import detect_clicks
        x = mono if sr == 44100 else resample_poly(mono, 44100 // np.gcd(sr, 44100), sr // np.gcd(sr, 44100))
        clicks = detect_clicks(np.asarray(x, dtype=np.float32)[:, None], 44100)
        minutes = max(len(x) / 44100 / 60, 1 / 60)
        n = len(clicks)
        if n == 0:
            return self.result(status="ok", p_ai=None, weight=0.0, details=[
                "No Suno v5.5-style clicks found. That doesn't point either way."])
        rate = n / minutes
        p = float(min(0.95, 0.6 + 0.08 * min(n, 5)))
        sims = sorted((round(c[3], 2) for c in clicks), reverse=True)[:5]
        when = ", ".join(f"{c[0] / 44100:.1f}s" for c in sorted(clicks)[:8])
        return self.result(status="ok", p_ai=p, details=[
            f"{n} click{'s' if n != 1 else ''} matching the Suno v5.5 fingerprint ({rate:.1f} per minute), at {when}"
            + ("…" if n > 8 else "") + ".",
            f"Closest fingerprint matches: {', '.join(map(str, sims))} (0.70 or more counts).",
            "The Fix tracks tab removes them (Remove Suno clicks).",
        ])


ENGINES: list[Engine] = [ArtifactNet(), Fakeprint(), SpecTTTra(), MusicForensics(), CodecFingerprint(), SunoClicks()]
BY_KEY = {e.key: e for e in ENGINES}
