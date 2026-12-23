---
name: local-speech-to-text
description: Use when transcribing voice notes or audio files locally.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [audio, transcription, whisper, speech-to-text, voice-notes]
    category: research
---

# Local speech-to-text

## When to Use

A voice note or audio file must become text on this machine: WhatsApp PTT notes, saved
`.ogg`/`.opus`/`.mp3`/`.wav`, or wiring transcription into an app's gateway. Use when no cloud STT
is configured or the audio should stay local.

## Procedure

1. **Locate the audio file first.** If the platform only delivered a placeholder (e.g. `[ptt received]`),
the content exists only as audio and no file may have been saved at all: search the app's data
folders (Everything `es.exe` on Windows, or a scoped recursive listing) before claiming anything.
Never say you heard or read the audio - you can only read a file.
2. **Install faster-whisper** into the interpreter that will run it:
`python -m pip install --user faster-whisper` (or into the target venv). Model weights download on
first use; `base` is fast, `small` is the accuracy step up.
3. **Decode, then transcribe.** Use `scripts/stt.py <audio-file>` - it decodes with PyAV
(16 kHz mono float32) and passes the samples to the model.
4. **Verify with a round trip before trusting it on real audio:** synthesize a known sentence to
`.ogg` (TTS), transcribe it, compare. Exact match = the pipeline works end to end.
5. **For automatic in-chat transcription**, install into the gateway's own venv (under
`installs/<hash>/environments/<hash>/venv`) and restart the gateway; the STT config lives in
`config.yaml` under `stt`.

## Pitfalls

- **PyAV 19 removed the `metadata_errors` kwarg that faster-whisper 1.2.x passes to `av.open()`**, so
`from faster_whisper import decode_audio` dies with `TypeError: unexpected keyword argument
'metadata_errors'` even on the newest av. Two fixes: pin `av<19`, or decode yourself with
`av.AudioResampler(format='flt', layout='mono', rate=16000)` and pass the resulting float32 array to
`model.transcribe(array)` - `scripts/stt.py` does the latter, which survives future av releases.
- **A venv that "succeeds" can be empty.** If `Scripts/python.exe` is missing afterwards, venv
creation failed silently - install with `--user` into the base interpreter instead of debugging it.
- **Do not transcribe by streaming the file through a chat model** - use the dedicated STT path; a
chat model given raw bytes produces plausible text that is not what was said.
- **`to_ndarray()` is already mono float32 in [-1,1] after the resampler** - do not divide by 32768.
