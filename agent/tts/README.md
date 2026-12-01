# Kokoro TTS runtime

IAlocal's resident Kokoro service is implemented in `kokoro_server.py`.
It binds only to `127.0.0.1:47654`, accepts requests from the configured
IAlocal web origin and streams NDJSON with mono float32 PCM at 24 kHz.

## Runtime

- Engine API: MediaPipe Tasks Text-to-Speech, streaming `open_stream`.
- Pinned Python distribution: `mediapipe==1.2.3` (Apache-2.0).
- Default voice: `pf_dora`; accepted voice IDs: `pf_dora`, `pm_alex`,
  `pm_santa`.
- Model format used by the validated Zyphon deployment:
  `kokoro_int8_fp16.litertlm`.
- The model file is not bundled in Git. Its upstream download URL and
  checksum have not yet been verified for safe unattended provisioning.
  Place a legally obtained model at
  `Speech/Kokoro/models/kokoro_int8_fp16.litertlm`, or set
  `IALOCAL_KOKORO_MODEL_PATH` to an existing absolute model path before
  running the installer.

## Installer behavior

The Linux installer:
1. Creates `Speech/Kokoro/{app,config,models,voices,logs,runtime,cache}`.
2. Creates an isolated Python virtual environment under
   `Speech/Kokoro/runtime/venv`.
3. Installs the pinned MediaPipe TTS dependency as a binary wheel.
4. Installs this service implementation and writes a mode-0600 environment
   file.
5. Enables and starts `ialocal-kokoro-tts.service` only when the model file
   exists. If the model is absent, it leaves the service disabled/not started
   and reports the required model path.

The installer never downloads unverified model weights and never overwrites
an existing model. It preserves the existing Ollama installation.

## API contract

- `GET /health`: service readiness and active voice.
- `POST /v1/speech`: JSON `text`, `voice_id`, and unique
  `operation_id`; response is newline-delimited JSON audio events followed
  by `complete`.
- `POST /v1/cancel`: JSON `operation_id`; cancellation is scoped to that
  operation and cannot cancel a later request.

Requests require the exact allowed web `Origin` and
`X-IAlocal-Client: web-v1` header. The service does not bind to a LAN or
public interface.

## Validation

Run focused tests from the repository root:

```bash
python3 -m unittest discover -s agent/tests -p 'test_kokoro_server.py' -v
```

A host-level smoke test additionally requires a valid `.litertlm` model and
the pinned MediaPipe runtime. Unit tests use fake engines and do not claim to
validate model loading or audio quality.

## Licensing

The MediaPipe Python distribution is Apache-2.0. The model artifact is
distributed separately; verify and preserve its upstream license and terms
before redistribution. IAlocal's repository license governs the IAlocal
integration code.
