"""Decoding, channel detection, speech regions and acoustic measurements (numpy only)."""
import io
import re
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg
import numpy as np

from ..errors import PipelineError

RATE = 16000


def decode(path: Path, max_minutes: int = 60) -> np.ndarray:
    """Return float32 audio shaped (channels, samples) at 16 kHz, at most two channels."""
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    probe = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True, errors="replace")
    match = re.search(r"Audio: [^\n]*?Hz, ([^,\n]+)", probe.stderr)
    if not match:
        raise PipelineError("invalid_audio", "No audio stream found")
    channels = 1 if match.group(1).strip().startswith("mono") else 2
    proc = subprocess.run(
        [ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-t", str(max_minutes * 60 + 1),
         "-ac", str(channels), "-ar", str(RATE), "-f", "s16le", "-"],
        capture_output=True, timeout=300,
    )
    if proc.returncode != 0 or len(proc.stdout) < RATE:  # under half a second
        raise PipelineError("invalid_audio", proc.stderr.decode(errors="replace")[-300:] or "Recording too short")
    data = np.frombuffer(proc.stdout, dtype="<i2").astype(np.float32) / 32768.0
    data = data[: len(data) // channels * channels].reshape(-1, channels).T.copy()
    if data.shape[1] > max_minutes * 60 * RATE:
        raise PipelineError("audio_too_long", f"Limit is {max_minutes} minutes")
    return data


def wav_bytes(data: np.ndarray) -> bytes:
    data = np.atleast_2d(data)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(data.shape[0])
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.clip(data.T, -1, 1) * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def _frames(signal: np.ndarray, size: int, hop: int) -> np.ndarray:
    if len(signal) < size:
        signal = np.pad(signal, (0, size - len(signal)))
    return np.lib.stride_tricks.sliding_window_view(signal, size)[::hop]


def _activity(signal: np.ndarray, hop: int = RATE // 50) -> np.ndarray:
    """Boolean voice-activity mask over 20 ms frames, relative to the noise floor."""
    rms = np.sqrt(np.mean(_frames(signal, hop, hop) ** 2, axis=1) + 1e-12)
    floor, loud = np.percentile(rms, 10), np.percentile(rms, 95)
    threshold = max(0.004, min(floor * 3, loud * 0.3), loud * 0.08)
    return rms > threshold


def is_separated_stereo(data: np.ndarray) -> bool:
    """True when each channel carries its own speaker (not dual mono or a room recording)."""
    if data.shape[0] != 2:
        return False
    left, right = _activity(data[0]), _activity(data[1])
    either = np.sum(left | right)
    if either == 0 or min(left.mean(), right.mean()) < 0.03:
        return False
    return float(np.sum(left & right) / either) < 0.35


def speech_regions(signal: np.ndarray, max_seconds: float = 25.0, min_gap: float = 0.7) -> list[tuple[float, float]]:
    mask = _activity(signal)
    hop = 0.02
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(np.int8), [0]))))
    regions: list[list[float]] = []
    for start, end in zip(edges[::2] * hop, edges[1::2] * hop):
        if regions and start - regions[-1][1] < min_gap and end - regions[-1][0] <= max_seconds:
            regions[-1][1] = end
        else:
            regions.append([start, end])
    out = []
    total = len(signal) / RATE
    for start, end in regions:
        if end - start < 0.25:
            continue
        while end - start > max_seconds:
            out.append((float(start), float(start + max_seconds)))
            start += max_seconds
        out.append((float(max(0, start - 0.15)), float(min(total, end + 0.15))))
    return out


def clip(signal: np.ndarray, start: float, end: float) -> np.ndarray:
    return signal[int(max(0, start) * RATE): int(max(0, end) * RATE)]


def waveform_peaks(data: np.ndarray, bars: int = 82) -> list[float]:
    mono = np.abs(data.mean(axis=0))
    peaks = np.array([chunk.max() if len(chunk) else 0.0 for chunk in np.array_split(mono, bars)])
    return [round(float(p), 3) for p in peaks / max(peaks.max(), 1e-6)]


def measure(signal: np.ndarray) -> dict:
    """Loudness (dBFS of voiced frames) and pitch of one segment."""
    empty = {"loudness_db": None, "pitch_hz": None, "pitch_variation_st": None}
    if len(signal) < int(0.2 * RATE):
        return empty
    size, hop = 640, 320  # 40 ms windows, 20 ms hop
    frames = _frames(signal, size, hop)
    rms = np.sqrt(np.mean(frames**2, axis=1) + 1e-12)
    voiced = frames[rms > max(0.004, np.percentile(rms, 90) * 0.2)]
    if not len(voiced):
        return empty
    loudness = 20 * np.log10(np.sqrt(np.mean(voiced**2)) + 1e-9)
    centered = voiced - voiced.mean(axis=1, keepdims=True)
    spectrum = np.fft.rfft(centered, n=size * 2, axis=1)
    autocorr = np.fft.irfft(np.abs(spectrum) ** 2, axis=1)[:, :size]
    autocorr /= autocorr[:, :1] + 1e-12
    autocorr *= size / (size - np.arange(size))  # undo the taper from the shrinking overlap
    low, high = RATE // 400, RATE // 70
    window = autocorr[:, low:high]
    best = window.max(axis=1)
    # Take the first strong peak, not the global maximum, to avoid octave errors.
    peaks = (window >= np.roll(window, 1, axis=1)) & (window >= np.roll(window, -1, axis=1)) & (window >= 0.9 * best[:, None])
    lag = np.where(peaks.any(axis=1), peaks.argmax(axis=1), window.argmax(axis=1)) + low
    f0 = RATE / lag[best > 0.45]
    result = {"loudness_db": round(float(loudness), 1), "pitch_hz": None, "pitch_variation_st": None}
    if len(f0) >= 5:
        median = float(np.median(f0))
        semitones = 12 * np.log2(f0 / median)
        semitones = semitones[np.abs(semitones) < 9]
        result["pitch_hz"] = round(median, 1)
        result["pitch_variation_st"] = round(float(np.std(semitones)), 2)
    return result


def _median(values):
    values = [v for v in values if v is not None]
    return float(np.median(values)) if values else None


def acoustic_indicators(data: np.ndarray, segments: list[dict], separated: bool) -> None:
    """Attach measurements to each segment, compared with that speaker's own baseline.

    These describe how something sounded. None of them is mapped to an emotion.
    """
    mono = data.mean(axis=0)
    previous_end = None
    for seg in segments:
        channel = seg.get("channel")
        signal = data[channel] if separated and channel is not None else mono
        features = measure(clip(signal, seg["start"], seg["end"]))
        duration = max(seg["end"] - seg["start"], 0.01)
        words = len(seg["text"].split())
        features["rate_wps"] = round(words / duration, 2) if words >= 3 and duration >= 1 else None
        features["pause_before_s"] = round(max(0.0, seg["start"] - previous_end), 2) if previous_end is not None else 0.0
        previous_end = max(seg["end"], previous_end or 0)
        seg["audio"] = {"acoustic": features, "flags": [], "events": seg.pop("events", []), "ser": None}

    baselines = {}
    for speaker in {s["speaker"] for s in segments}:
        own = [s["audio"]["acoustic"] for s in segments if s["speaker"] == speaker]
        baselines[speaker] = {k: _median([f[k] for f in own]) for k in
                              ("loudness_db", "pitch_hz", "pitch_variation_st", "rate_wps")}

    for seg in segments:
        features, base, flags = seg["audio"]["acoustic"], baselines[seg["speaker"]], seg["audio"]["flags"]
        loud = pitch = variation = None
        if features["loudness_db"] is not None and base["loudness_db"] is not None:
            loud = features["loudness_db"] - base["loudness_db"]
        if features["pitch_hz"] and base["pitch_hz"]:
            pitch = 12 * float(np.log2(features["pitch_hz"] / base["pitch_hz"]))
        if features["pitch_variation_st"] and base["pitch_variation_st"]:
            variation = features["pitch_variation_st"] / max(base["pitch_variation_st"], 0.5)
        features["loudness_vs_baseline_db"] = round(loud, 1) if loud is not None else None
        features["pitch_vs_baseline_st"] = round(pitch, 1) if pitch is not None else None
        if loud is not None and loud >= 6:
            flags.append("raised_voice")
        if loud is not None and loud <= -8:
            flags.append("lowered_voice")
        if pitch is not None and pitch >= 3:
            flags.append("raised_pitch")
        if loud is not None and pitch is not None and loud >= 9 and pitch >= 3:
            flags.append("possible_shouting")
        if pitch is not None and variation is not None and pitch >= 2 and variation >= 1.4:
            flags.append("possible_vocal_strain")
        rate, base_rate = features["rate_wps"], base["rate_wps"]
        if rate and base_rate and rate >= base_rate * 1.35:
            flags.append("fast_speech")
        if rate and base_rate and rate <= base_rate * 0.65:
            flags.append("slow_speech")
        if features["pause_before_s"] >= 3:
            flags.append("long_pause_before")
        if any(re.search(r"cry|sob|بكا|يبكي", e, re.I) for e in seg["audio"]["events"]):
            flags.append("crying_sound")
        if any(re.search(r"shout|yell|scream|صراخ|يصرخ", e, re.I) for e in seg["audio"]["events"]):
            flags.append("shouting_sound")
