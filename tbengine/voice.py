"""Recognises a few spoken Twi commands. Trained and tested in speech/README.md.

It only reports what it thinks it heard. The customer confirms, and the confirmed word then goes
through the same assistant as typed text. Recordings are read in memory and never stored.
"""
from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

CLASSES = ("yes", "no", "five", "ten", "balance", "help", "other")
SURE = 0.65                   # chosen on validation speakers, not on the test
FRAMES = 300                  # 3 seconds of 10 ms frames
MAX_BYTES, MAX_SECONDS = 1_600_000, 8


class BadAudio(ValueError):
    pass


def read_wav(blob: bytes) -> np.ndarray:
    """16-bit WAV at any usual rate, returned as 8 kHz mono, which is all a phone line carries."""
    try:
        with wave.open(io.BytesIO(blob)) as w:
            rate, ch, width, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
            if width != 2 or ch not in (1, 2) or not 8000 <= rate <= 48000 or n > rate * MAX_SECONDS:
                raise BadAudio("Send up to 8 seconds of 16-bit WAV audio.")
            a = np.frombuffer(w.readframes(n), "<i2").reshape(-1, ch).mean(1) / 32768
    except (wave.Error, EOFError, ValueError) as err:
        raise err if isinstance(err, BadAudio) else BadAudio("That is not a WAV recording.") from err
    if len(a) < rate * 0.2:
        raise BadAudio("The recording is too short.")
    g = np.gcd(rate, 8000)
    return resample_poly(a, 8000 // g, rate // g)


def speech(a: np.ndarray, h=80) -> np.ndarray | None:
    """The loudest group of frames above the clip's own noise floor, or None if nobody spoke."""
    n = len(a) // h
    e = 10 * np.log10(np.mean(a[:n * h].reshape(n, h) ** 2, 1) + 1e-9)
    e = np.convolve(e, np.ones(7) / 7, "same")
    lo, hi = np.percentile(e, 15), np.percentile(e, 97)
    on = np.where(e > lo + max(4, 0.4 * (hi - lo)))[0]
    if not len(on) or np.abs(a).max() < 0.003:
        return None
    b = max(np.split(on, np.where(np.diff(on) > 40)[0] + 1), key=lambda q: np.sum(10 ** (e[q] / 10)))
    s, t = max(0, b[0] - 12), min(n, b[-1] + 13)
    return a[s * h:min(t, s + FRAMES) * h]


class TwiCommands:
    """The trained network, run with NumPy so the server needs no deep-learning library."""

    def __init__(self, path=Path(__file__).parent / "twi_commands.npz"):
        with np.load(path) as z:
            self.w = {k: z[k].astype("float32") for k in z.files if z[k].ndim}

    def features(self, a: np.ndarray) -> np.ndarray:
        a = a / (np.abs(a).max() + 1e-9)
        f = np.lib.stride_tricks.sliding_window_view(np.pad(a, 128), 256)[::80] * np.hanning(256)
        x = np.log(np.abs(np.fft.rfft(f)) ** 2 @ self.w["mel"].T + 1e-6).astype("float32")
        x = (x - x.mean()) / (x.std() + 1e-5)
        out = np.full((FRAMES, 40), x.min(), "float32")
        out[:min(FRAMES, len(x))] = x[:FRAMES]
        return out.T

    def _norm(self, x, k):
        w = self.w
        x = (x - w[k + ".running_mean"][:, None]) / np.sqrt(w[k + ".running_var"][:, None] + 1e-5)
        return np.maximum(x * w[k + ".weight"][:, None] + w[k + ".bias"][:, None], 0)

    def probabilities(self, a: np.ndarray) -> np.ndarray:
        w, x = self.w, np.pad(self.features(a), ((0, 0), (2, 2)))
        x = np.lib.stride_tricks.sliding_window_view(x, 5, axis=1)[:, ::2]
        x = np.einsum("cik,oik->oc", x.transpose(1, 0, 2), w["i.0.weight"], optimize=True) + w["i.0.bias"][:, None]
        x = self._norm(x, "i.1")
        for n, (d, step) in enumerate([(1, 1), (1, 1), (1, 2), (1, 1), (2, 1), (4, 1), (1, 1), (2, 1)]):
            k, size = f"b.{n}.c", x.shape[1]
            p = np.pad(x, ((0, 0), (2 * d, 2 * d)))
            y = sum(p[:, j * d:j * d + size:step] * w[k + ".0.weight"][:, 0, j:j + 1] for j in range(5))
            y = self._norm(w[k + ".1.weight"][:, :, 0] @ y, k + ".2")
            x = y + x if y.shape == x.shape else y
        a = w["a.weight"][0, :, 0] @ x + w["a.bias"]
        a = np.exp(a - a.max())
        h = np.concatenate([x @ (a / a.sum()), x.mean(1), x.max(1)])
        o = w["o.1.weight"] @ h + w["o.1.bias"]
        o = np.exp(o - o.max())
        return o / o.sum()

    def hear(self, wav: bytes, sure: float = SURE) -> tuple[str, float]:
        """('yes', 0.98), or ('unsure', confidence) when it should ask again."""
        a = speech(read_wav(wav))
        if a is None:
            return "silence", 0.0
        p = self.probabilities(a)
        k, conf = CLASSES[int(p.argmax())], float(p.max())
        return (k if conf >= sure and k != "other" else "unsure"), conf
