"""Suno click remover: finds and repairs the sub-millisecond clicks / ticks that Suno v5.5 (and earlier) inject,
usually on vocal consonants ("tr", "st", "k").

Detection and repair below are vendored unchanged from suno-declicker by PotentiallyHuman
(https://github.com/PotentiallyHuman/suno-declicker, commit 5d92f6d, suno_declicker.py; MIT licence as stated in
its README). Detection needs three things to agree: a sample far louder than its 10-400 ms context, a spectral
shape matching confirmed Suno v5.5 clicks (cosine similarity), and broadband flatness. Repair is the per-bin
spectral magnitude gate: in each click frame, bins are pulled down to what the neighbouring clean frames predict,
phase untouched, never amplified; three passes catch what the first one exposes.

`declick()` at the bottom is Hyphenated-Audio's wrapper: (channels, samples) float32 in and out, any sample rate
(the fingerprint is for 44.1 kHz, so other rates are converted for detection and repair).
"""

import numpy as np
from scipy.fft import rfft
from scipy.ndimage import uniform_filter1d
from scipy.signal import istft, stft

# ---------------------------------------------------------------- vendored from suno-declicker (unchanged)

# Spectral fingerprint of Suno v5.5 artifact clicks (256-pt Hanning, 44.1kHz).
# Cosine similarity > 0.70 = artifact. Musical transients score < 0.50.
SUNO_CLICK_FINGERPRINT = np.array([
    0.3996, 0.4099, 0.2450, 0.1539, 0.0822, 0.0330, 0.0224, 0.0083, 0.0136,
    0.0195, 0.0214, 0.0249, 0.0323, 0.0394, 0.0428, 0.0715, 0.1124, 0.1588,
    0.1912, 0.2434, 0.2781, 0.2557, 0.2982, 0.4096, 0.3555, 0.3195, 0.3033,
    0.3169, 0.3161, 0.3779, 0.3473, 0.2496, 0.4481, 0.5223, 0.4139, 0.4384,
    0.3810, 0.3376, 0.2440, 0.1937, 0.2388, 0.2165, 0.2075, 0.1574, 0.1649,
    0.1734, 0.1993, 0.1181, 0.0931, 0.0708, 0.0706, 0.0861, 0.1135, 0.0839,
    0.1748, 0.2061, 0.2625, 0.1493, 0.1380, 0.1090, 0.0810, 0.0669, 0.1030,
    0.1116, 0.1582, 0.1175, 0.0822, 0.0947, 0.1036, 0.0947, 0.0708, 0.0799,
    0.0983, 0.0988, 0.0642, 0.0377, 0.0786, 0.0986, 0.0801, 0.0643, 0.0378,
    0.0280, 0.0447, 0.0679, 0.0711, 0.0332, 0.0335, 0.0323, 0.0266, 0.0308,
    0.0251, 0.0138, 0.0195, 0.0257, 0.0185, 0.0092, 0.0097, 0.0159, 0.0230,
    0.0316, 0.0391, 0.0304, 0.0257, 0.0148, 0.0049, 0.0051, 0.0012, 0.0002,
    0.0001, 0.00003, 0.00002, 0.00002, 0.00001, 0.00001, 0.000007, 0.000009,
    0.000006, 0.000004, 0.0000015, 0.0000083, 0.0000063, 0.0000056, 0.0000077,
    0.0000065, 0.0000045, 0.0000035, 0.0000076, 0.0000070, 0.0000021,
], dtype=np.float32)

FINGERPRINT_WIN = 256


def _spectral_mag(data, centre, win=FINGERPRINT_WIN):
    n = len(data)
    s = max(0, centre - win // 2)
    e = min(n, s + win)
    seg = data[s:e].mean(axis=1) if data.ndim > 1 else data[s:e]
    if len(seg) < win: return None
    mag = np.abs(rfft(seg * np.hanning(win))).astype(np.float32)
    norm = mag.max()
    return mag / (norm + 1e-10) if norm > 0 else None

def _cosine_sim(a, b):
    b = b[:len(a)]
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10))

def _fingerprint_sim(data, centre):
    mag = _spectral_mag(data, centre)
    if mag is None: return 0.0
    return _cosine_sim(mag, SUNO_CLICK_FINGERPRINT)

def _local_novelty(data, sr, centre):
    mag = _spectral_mag(data, centre)
    if mag is None: return 0.0
    offsets   = [int(o * sr) for o in [0.15, 0.30, -0.15, -0.30]]
    neighbors = [m for o in offsets if (m := _spectral_mag(data, centre + o)) is not None]
    if not neighbors: return 0.0
    return 1.0 - _cosine_sim(mag, np.mean(neighbors, axis=0))

def _flatness_candidates(mono, sr, flatness_threshold=0.60, hop=64, nperseg=256):
    """
    Vectorised spectral-flatness scan.

    Spectral flatness = geometric_mean(|X[f]|) / arithmetic_mean(|X[f]|).
    White noise → 1.0.  Broadband click → 0.7–0.9.  Music/speech → 0.05–0.3.

    Returns a set of sample indices (frame centres) where flatness exceeds
    the threshold AND there is a local amplitude spike (> 2× the 10 ms RMS
    context) — this dual condition keeps false positives low on fricatives
    and breath noise which are spectrally flat but not impulsive.
    """
    from scipy.signal import stft as _stft
    _, _, S = _stft(mono, fs=sr, nperseg=nperseg,
                    noverlap=nperseg - hop, boundary='even')
    mag      = np.abs(S[1:])                        # drop DC
    log_geom = np.mean(np.log(mag + 1e-12), axis=0)
    arith    = np.mean(mag, axis=0)
    flatness = np.exp(log_geom) / (arith + 1e-12)

    flat_frames  = np.where(flatness > flatness_threshold)[0]
    flat_samples = (flat_frames * hop + nperseg // 2).astype(np.intp)
    flat_samples = flat_samples[flat_samples < len(mono)]

    # Amplitude gate: must be a genuine impulse (4× the 10 ms context),
    # not just a noisy-but-quiet frame.  This rules out breath noise,
    # fricatives, and the STFT halo around already-detected clicks.
    ctx_10ms  = uniform_filter1d(mono, size=max(1, int(0.010 * sr)))
    ratio_10  = mono / (ctx_10ms + 1e-6)
    spike_set = set(np.where(ratio_10 > 4.0)[0].tolist())

    return {int(s) for s in flat_samples} & spike_set


def detect_clicks(data, sr, ratio_threshold=5.0, similarity_threshold=0.70,
                  dry_vocal=None):
    mono = np.abs(data.mean(axis=1))
    ctx  = uniform_filter1d(mono, size=int(0.4 * sr))
    ctx  = np.maximum(ctx, 1e-6)
    ratio = mono / ctx

    # Short-context secondary detector: 30ms window, 4.5× threshold.
    # Catches clicks buried in audio where the 400ms context is inflated
    # but a tighter 30ms local baseline reveals the transient more clearly.
    ctx_short  = uniform_filter1d(mono, size=max(1, int(0.030 * sr)))
    ctx_short  = np.maximum(ctx_short, 1e-6)
    ratio_short = mono / ctx_short

    raw_long  = set(np.where(ratio       > ratio_threshold)[0].tolist())
    raw_short = set(np.where(ratio_short > 4.5)[0].tolist())
    # Flatness scan: catches clicks buried under loud sections where the
    # amplitude ratio is diluted but the broadband spectral shape is distinct.
    raw_flat  = _flatness_candidates(mono, sr, flatness_threshold=0.75)
    raw_all   = np.array(sorted(raw_long | raw_short | raw_flat), dtype=np.intp)

    if len(raw_all) == 0: return []

    groups, group = [], [raw_all[0]]
    for p in raw_all[1:]:
        if p - group[-1] <= 50: group.append(p)
        else: groups.append(group); group = [p]
    groups.append(group)

    dry_mono = (np.abs(dry_vocal.mean(axis=1))
                if dry_vocal is not None else None)

    body_end   = max(0, len(mono) - int(2 * sr))
    candidates = []
    for g in groups:
        centre = g[np.argmax(mono[g])]
        if centre > body_end: continue

        fsim = _fingerprint_sim(data, centre)

        thr   = ctx[centre] * 2
        start = centre
        while start > 0 and mono[start] > thr: start -= 1
        end = centre
        while end < len(mono) - 1 and mono[end] > thr: end += 1
        dur = end - start

        if dur > 150:
            continue

        # Check dry vocal presence at this exact window
        dry_confirmed = False
        if dry_mono is not None:
            s0 = max(0, start - 5)
            s1 = min(len(dry_mono) - 1, end + 5)
            mix_peak = mono[s0:s1].max()
            dry_peak = dry_mono[s0:s1].max()
            dry_confirmed = (dry_peak / (mix_peak + 1e-10)) < 0.10

        if dry_confirmed and fsim >= 0.40:
            pass  # stem confirms this is absent from dry vocal — accept any duration
        elif dur > 15:
            continue  # long spike, no stem confirmation — skip
        elif fsim < similarity_threshold:
            continue  # short spike, weak fingerprint match — skip

        novelty = _local_novelty(data, sr, centre)
        candidates.append((centre, start, end, fsim, novelty))

    return candidates


def repair_clicks_spectral_gate(data, clicks, sr, n_fft=256, hop=64):
    """
    Per-bin magnitude gate in the STFT domain.

    A click inflates the STFT magnitude at EVERY frequency bin in the
    affected frame.  For each click frame, this function computes the
    expected per-bin magnitude by interpolating the two nearest clean
    frames, then applies a per-bin gain  g[f] = min(1, expected[f] / actual[f])
    that clips the inflated bins back down to the surrounding level.

    The ORIGINAL PHASE is preserved — there is no phase interpolation,
    so there is no 'gulp' from phase cancellation.  The gain only
    suppresses — it never amplifies — so legitimate transients that are
    genuinely louder than their neighbours are left untouched.

    Multiple passes converge quickly: if a click is 10× the underlying
    signal, pass 1 brings it to 1×, pass 2 to ~0.1×, etc.
    """
    if not clicks:
        return data.copy()

    out  = data.copy()
    n    = len(data)
    half = n_fft // 2

    for centre, start, end, fsim, novelty in sorted(clicks, key=lambda x: x[0]):
        ctx   = n_fft * 8
        win_s = max(0, start - ctx)
        win_e = min(n,  end   + ctx)

        for ch in range(data.shape[1]):
            seg = out[win_s:win_e, ch].astype(np.float64)
            if len(seg) < n_fft * 2:
                continue

            _, _, S = stft(seg, fs=sr, nperseg=n_fft,
                           noverlap=n_fft - hop, window='hann', boundary='even')

            rel_s    = start - win_s
            rel_e    = end   - win_s
            n_frames = S.shape[1]
            click_frames = [t for t in range(n_frames)
                            if t * hop + half >= rel_s and t * hop - half <= rel_e]
            if not click_frames:
                continue

            cf_set = set(click_frames)
            clean  = [t for t in range(n_frames) if t not in cf_set]
            if not clean:
                continue

            S_rep = S.copy()
            for t in click_frames:
                pre  = [i for i in clean if i < t]
                post = [i for i in clean if i > t]

                if pre and post:
                    p, q = pre[-1], post[0]
                    a = (t - p) / (q - p)
                    exp_mag = (1 - a) * np.abs(S[:, p]) + a * np.abs(S[:, q])
                elif pre:
                    exp_mag = np.abs(S[:, pre[-1]])
                else:
                    exp_mag = np.abs(S[:, post[0]])

                cur_mag = np.abs(S[:, t])
                # Gain: suppress where click inflated the bin; never amplify
                gain      = np.minimum(1.0, (exp_mag + 1e-10) / (cur_mag + 1e-10))
                S_rep[:, t] = S[:, t] * gain   # phase untouched

            _, rep = istft(S_rep, fs=sr, nperseg=n_fft,
                           noverlap=n_fft - hop, window='hann', boundary='even')
            rep = rep.astype(np.float32)

            fade  = hop
            a_s   = max(win_s, start - fade)
            a_e   = min(n,     end   + fade)
            rel_as = a_s - win_s
            rel_ae = a_e - win_s
            length = rel_ae - rel_as
            if length < 1 or rel_ae > len(rep):
                continue

            env = np.ones(length, dtype=np.float32)
            fl  = min(fade, length // 4)
            if fl > 0:
                env[:fl]  = np.linspace(0, 1, fl)
                env[-fl:] = np.linspace(1, 0, fl)

            out[a_s:a_e, ch] = (out[a_s:a_e, ch] * (1 - env) +
                                 rep[rel_as:rel_ae] * env)
    return out



# ---------------------------------------------------------------- Hyphenated-Audio wrapper

def declick(audio: np.ndarray, sr: int, passes: int = 3, threshold: float = 5.0, similarity: float = 0.70,
            log=print, info: dict | None = None) -> np.ndarray:
    """Find and repair Suno clicks. audio: (channels, samples). Returns the repaired audio; `info` gets the
    number of clicks found per pass and their times."""
    from scipy.signal import resample_poly
    x = np.asarray(audio, dtype=np.float32)
    mono_in = x.ndim == 1
    if mono_in:
        x = x[None]
    data = x.T.copy()                                   # suno-declicker works on (samples, channels)
    if sr != 44100:
        g = np.gcd(int(sr), 44100)
        data = resample_poly(data, 44100 // g, int(sr) // g, axis=0).astype(np.float32)
    counts, times = [], []
    for p in range(max(1, int(passes))):
        clicks = detect_clicks(data, 44100, ratio_threshold=threshold, similarity_threshold=similarity)
        counts.append(len(clicks))
        if p == 0:
            times = [round(c[0] / 44100, 3) for c in clicks]
        if not clicks:
            break
        data = repair_clicks_spectral_gate(data, clicks, 44100)
    if info is not None:
        info.update(clicks_per_pass=counts, click_times_s=times)
    if counts and counts[0]:
        log(f"Suno clicks: found {counts[0]}" + (f", then {', '.join(map(str, counts[1:]))} on later passes"
                                                 if len(counts) > 1 else "") + "; repaired.")
    else:
        return audio                                    # nothing found: hand back the input untouched
    if sr != 44100:
        g = np.gcd(int(sr), 44100)
        data = resample_poly(data, int(sr) // g, 44100 // g, axis=0)
    out = data.T[:, : x.shape[1]].astype(np.float32)
    if out.shape[1] < x.shape[1]:
        out = np.pad(out, ((0, 0), (0, x.shape[1] - out.shape[1])))
    return out[0] if mono_in else out
