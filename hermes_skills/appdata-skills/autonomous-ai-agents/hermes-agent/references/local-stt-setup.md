# Local STT for WhatsApp voice notes (`[ptt received]`)

When a WhatsApp push-to-talk note arrives as `[ptt received]`, the placeholder
means STT is disabled, unavailable, or has not transcribed the file yet. If the
transcriber is missing, install it rather than asking the user to retype.

## Where to install

Hermes's built-in STT runs inside the gateway's own Python, not the user's
system Python. Install there:

- Gateway venv: `%LOCALAPPDATA%/hermes/installs/<hash>/environments/<hash>/venv`
  (find it: `ls environments/*/venv/Scripts/python.exe`)
- Then: `<venv>/Scripts/python.exe -m pip install faster-whisper "av<19"`
- Restart the gateway (`/restart` or `hermes gateway restart` from outside the
  gateway process) before the next note will transcribe.

STT config lives under `stt:` in config.yaml (`hermes config get stt`);
`stt.enabled: true` plus `stt.local.model: base` is enough with a local backend
installed. No `stt.provider` key is required for the local path.

## Pin `av<19`

faster-whisper 1.2.x calls `av.open(..., metadata_errors=...)`, a kwarg that
PyAV 19 removed. With av 19 installed, transcription dies with
`TypeError: open() got an unexpected keyword argument 'metadata_errors'` even
though every package is "latest". Pin `av<19` (av 18.1.1 verified) or decode
the audio yourself and pass a numpy array to `model.transcribe()`.

## Verify with a TTS round-trip

Do not declare STT fixed from an `import` alone. Generate speech, then
transcribe it:

1. `text_to_speech(text="The quick brown fox jumps over the lazy dog...")` — on
   WhatsApp the edge provider writes an `.ogg` (Opus), the same format as PTT.
2. Transcribe the returned file and compare to the original sentence.
3. For the gateway venv, also check `from faster_whisper import decode_audio;
   decode_audio(path, sampling_rate=16000)` — that is the call Hermes makes.

`scripts/` has no bundled transcriber; write a small `stt.py` (decode via
`av.AudioResampler(format='flt', layout='mono', rate=16000)` →
`WhisperModel('base', device='cpu', compute_type='int8').transcribe(np_array)`)
when a file must be transcribed outside the gateway.

## What you cannot do

- You cannot hear audio and there is no transcription tool in the agent toolset
  — only the gateway's STT can turn a note into text, and only when it is
  installed and restarted.
- A past voice note is often unrecoverable: on this install the `.ogg` is not
  on disk (search with Everything `es.exe` — `find` may be denied) and the state
  DB has no media tables. Say so plainly and ask for a resend or typed text;
  never invent a transcript.
- `python -m venv` can exit 0 while creating nothing on some Windows Python
  builds — always check `Scripts/python.exe` exists before using the venv, and
  fall back to `pip install --user` with a working interpreter.
