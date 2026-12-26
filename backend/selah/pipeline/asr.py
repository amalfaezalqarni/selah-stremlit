"""Speech-to-text. Produces time-stamped sentence segments with a speaker label.

elevenlabs         Scribe (hosted). Separates speakers by channel or by diarization.
openai_compatible  Any /audio/transcriptions server, for example Jais-ASR behind vLLM
                   on a GPU machine. Speech is cut into regions locally.
"""
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from ..errors import PipelineError
from . import audio
from .http import post

SENTENCE_END = re.compile(r"[.!?؟…۔]+[\"'»)\]]*$")


def _words_from_elevenlabs(payload: dict) -> list[dict]:
    """Flatten single-channel, per-channel and combined response shapes."""
    groups = payload.get("transcripts") or [payload]
    words = []
    for index, group in enumerate(groups):
        for w in group.get("words") or []:
            kind = w.get("type", "word")
            if kind == "spacing" or w.get("start") is None:
                continue
            channel = w.get("channel_index", group.get("channel_index", index if payload.get("transcripts") else None))
            speaker = f"speaker_{channel}" if channel is not None else (w.get("speaker_id") or "speaker_0")
            words.append({"text": str(w.get("text", "")).strip(), "start": float(w["start"]),
                          "end": float(w.get("end") or w["start"]), "speaker": speaker,
                          "channel": channel, "event": kind == "audio_event"})
    return words


def build_segments(words: list[dict]) -> list[dict]:
    """Group words into sentences, one speaker at a time, ordered by start time.

    Words are grouped per speaker first so that overlapping talk does not
    interleave the two sides into fragments.
    """
    segments = []
    for speaker in sorted({w["speaker"] for w in words}):
        own = sorted((w for w in words if w["speaker"] == speaker), key=lambda w: w["start"])
        others = sorted((w for w in words if w["speaker"] != speaker), key=lambda w: w["start"])
        current = None
        for word in own:
            if current is not None:
                gap = word["start"] - current["end"]
                # A turn taken by someone else in a pause also closes the sentence.
                interrupted = gap > 0.3 and any(current["end"] <= o["start"] < word["start"] for o in others)
                if gap > 1.2 or interrupted or word["end"] - current["start"] > 25:
                    segments.append(current)
                    current = None
            if current is None:
                current = {"speaker": speaker, "channel": word["channel"], "start": word["start"],
                           "end": word["end"], "tokens": [], "events": []}
            current["end"] = max(current["end"], word["end"])
            if word["event"]:
                current["events"].append(word["text"])
            elif word["text"]:
                current["tokens"].append(word["text"])
                if SENTENCE_END.search(word["text"]):
                    segments.append(current)
                    current = None
        if current is not None:
            segments.append(current)

    segments.sort(key=lambda s: (s["start"], s["end"]))
    out, pending = [], {}
    for seg in segments:
        seg["text"] = " ".join(seg.pop("tokens")).strip()
        if not seg["text"]:  # sound event only: attach it to the speaker's next sentence
            pending.setdefault(seg["speaker"], []).extend(seg["events"])
            continue
        seg["events"] = pending.pop(seg["speaker"], []) + seg["events"]
        out.append(seg)
    for speaker, events in pending.items():
        for seg in reversed(out):
            if seg["speaker"] == speaker:
                seg["events"] += events
                break
    for i, seg in enumerate(out):
        seg["id"] = i
        seg["start"], seg["end"] = round(seg["start"], 2), round(seg["end"], 2)
    return out


def _elevenlabs(data: np.ndarray, separated: bool, settings) -> dict:
    fields = {"model_id": settings.elevenlabs_model, "timestamps_granularity": "word", "tag_audio_events": "true"}
    if settings.asr_language:
        fields["language_code"] = settings.asr_language
    if separated:
        fields.update(use_multi_channel="true", diarize="false")
        upload = data
    else:
        fields.update(diarize="true", num_speakers="2")
        upload = data.mean(axis=0)
    response = post("asr", f"{settings.elevenlabs_url}/speech-to-text", timeout=300,
                    headers={"xi-api-key": settings.elevenlabs_key}, data=fields,
                    files={"file": ("call.wav", audio.wav_bytes(upload), "audio/wav")})
    try:
        payload = response.json()
        words = _words_from_elevenlabs(payload)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise PipelineError("asr_bad_response", str(exc)) from exc
    return {"segments": build_segments(words), "model": settings.elevenlabs_model,
            "speaker_method": "channel" if separated else "diarization"}


def _openai_compatible(data: np.ndarray, separated: bool, settings) -> dict:
    signals = list(data) if separated else [data.mean(axis=0)]
    jobs = [(channel, start, end) for channel, signal in enumerate(signals)
            for start, end in audio.speech_regions(signal)]
    headers = {"Authorization": f"Bearer {settings.asr_key}"} if settings.asr_key else {}

    def transcribe(job):
        channel, start, end = job
        fields = {"model": settings.asr_model, "response_format": "json"}
        if settings.asr_language:
            fields["language"] = settings.asr_language[:2]
        response = post("asr", f"{settings.asr_url}/audio/transcriptions", timeout=180, headers=headers, data=fields,
                        files={"file": ("part.wav", audio.wav_bytes(audio.clip(signals[channel], start, end)), "audio/wav")})
        try:
            return str(response.json()["text"]).strip()
        except (ValueError, KeyError, TypeError) as exc:
            raise PipelineError("asr_bad_response", str(exc)) from exc

    with ThreadPoolExecutor(max_workers=4) as pool:
        texts = list(pool.map(transcribe, jobs))
    segments = sorted(
        ({"speaker": f"speaker_{c}" if separated else "unknown", "channel": c if separated else None,
          "start": round(s, 2), "end": round(e, 2), "text": t, "events": []}
         for (c, s, e), t in zip(jobs, texts) if t),
        key=lambda s: s["start"])
    for i, seg in enumerate(segments):
        seg["id"] = i
    return {"segments": segments, "model": settings.asr_model, "speaker_method": "channel" if separated else "llm"}


def transcribe(data: np.ndarray, separated: bool, settings) -> dict:
    provider = _elevenlabs if settings.asr_provider == "elevenlabs" else _openai_compatible
    result = provider(data, separated, settings)
    if not result["segments"]:
        raise PipelineError("no_speech", "No speech was recognised in the recording")
    result["provider"] = settings.asr_provider
    return result
