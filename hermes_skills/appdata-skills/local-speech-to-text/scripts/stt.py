#!/usr/bin/env python
"""Local speech-to-text for .ogg/.opus/.mp3/.wav files.

Decodes audio with PyAV directly (resample to 16 kHz mono float32) and
transcribes with faster-whisper, bypassing faster_whisper.decode_audio,
which is incompatible with PyAV >= 19 (metadata_errors kwarg removed).

Usage:
    python stt.py <audio-file> [--model base] [--lang en]
"""
import argparse
import sys

import av
import numpy as np
from faster_whisper import WhisperModel


def decode_16k_mono(path: str) -> np.ndarray:
    container = av.open(path)
    stream = container.streams.audio[0]
    resampler = av.AudioResampler(format="flt", layout="mono", rate=16000)
    chunks = []
    for frame in container.decode(stream):
        for out in resampler.resample(frame):
            chunks.append(out.to_ndarray().reshape(-1))
    for out in resampler.resample(None):  # flush
        chunks.append(out.to_ndarray().reshape(-1))
    container.close()
    if not chunks:
        raise SystemExit(f"no audio decoded from {path}")
    return np.concatenate(chunks).astype(np.float32)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--model", default="base")
    ap.add_argument("--lang", default=None)
    args = ap.parse_args()
    audio = decode_16k_mono(args.audio)
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segs, info = model.transcribe(audio, language=args.lang)
    text = " ".join(s.text.strip() for s in segs).strip()
    print(f"[{args.audio}] lang={info.language} dur={len(audio)/16000:.1f}s")
    print(text)
    return 0 if text else 1


if __name__ == "__main__":
    sys.exit(main())
