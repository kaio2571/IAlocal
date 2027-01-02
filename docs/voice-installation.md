# Voice engines and installation lifecycle

**Status:** implementation baseline for IAlocal Agent 0.25.2.  
**Scope:** local TTS model downloads, runtime preparation, activation, synthesis and removal.

## Supported automatic installations

The Agent downloads only TTS models with an explicit, fixed artifact manifest in `MEDIA_MODELS`. Runtime preparation and activation are a separate permission: only IDs in `voice_install_manager.SUPPORTED_ADAPTERS` can enter that lifecycle. A model marked `download_only` can be transferred and integrity-verified, but remains `downloaded_unprepared` and cannot be activated.

| Model ID | Engine | Downloaded artifacts | Runtime preparation | Execution backend |
|---|---|---|---|---|
| `piper-cadu-medium` | Piper | Cadu pt-BR ONNX + JSON | Isolated Python venv, pinned Piper/ONNX Runtime, offline ONNX optimization and benchmark | CPUExecutionProvider |
| `kokoro-82m` | kokoro.cpp | Q8 GGUF + pf_dora voice pack | Pinned upstream commit and submodules, CMake Release build, CTest and backend benchmark | CPU or Vulkan only when build and runtime selection verify it |
| `qwen3-tts-0-6b` | Qwen3-TTS Base | Safetensors + tokenizer + 12 Hz speech tokenizer (~2.34 GiB) | Download and source-integrity verification only; state remains `downloaded_unprepared` | None; no runtime adapter or activation |

Os modelos sem manifesto continuam informativos e não podem ser baixados pelo Agent. O `Qwen3-TTS 0.6B Base` é uma exceção deliberada de **download-only**: seu manifesto fixa o repositório oficial e seleciona apenas configuração, tokenizer, pesos Base e speech tokenizer necessários para o snapshot. Após a transferência e verificação, o estado permanece `downloaded_unprepared`, com `can_prepare=false`; ele não entra em `SUPPORTED_ADAPTERS`, não instala dependências de inferência, não cria executor e não substitui nem ativa o Kokoro. O adaptador de runtime será uma implementação separada, sujeita a testes de síntese e benchmark no hardware alvo.

## Lifecycle

1. The IAlocal installer resolves the selected Git reference to one immutable commit SHA.
2. Agent modules are downloaded into a temporary staging directory and syntax-checked as a complete set.
3. The installer validates the package and uses Linux `renameat2(RENAME_EXCHANGE)` to atomically exchange the active application directory. The previous release is moved into `Agents/ialocal-agent/releases/` for rollback. If atomic exchange is unavailable, activation fails closed and the current installation is kept.
4. The separate `MediaDownloader` virtual environment is created by the main installer. It contains `huggingface_hub`, not the voice runtime.
5. The selected model's allowlisted files are downloaded into `Models/Downloads/TTS/<model-id>`. Job state and receipts are stored separately.
5a. Hugging Face Xet-backed files are inspected at the pinned repository revision. When `model_info()` omits LFS digests, the Agent resolves each allowlisted file's HEAD metadata and requires a supported SHA-256 ETag before downloading; file size alone is never accepted as integrity proof.
6. The VoiceInstallManager prepares the adapter in an isolated environment or a pinned local source tree. Heavy voice preparation is serialized.
7. Preparation is only marked ready after required artifacts, smoke checks, benchmarks and registration succeed. Failed preparation preserves the downloaded source files and leaves the model unactivated.
8. The Agent starts the active TTS process on demand on loopback. The browser consumes NDJSON audio events and streams them into an AudioContext.
9. Uninstall removes the selected model and its exclusive runtime artifacts while preserving shared caches.

## Installation progress

Download progress is byte-based. Runtime preparation reports named stages; when CMake, CTest or model initialization cannot expose a reliable percentage, the UI keeps the stage indeterminate instead of presenting a fabricated 0% sub-progress value. The overall bar may still indicate phase milestones and remains visually indeterminate while the stage is active.

## Resource and failure policy

- Piper requires at least 2 GiB free before runtime preparation and checks available RAM before loading/optimizing.
- Kokoro requires a development toolchain and eSpeak NG development files. It checks for disk reserve before fetching missing submodules and before compiling.
- Kokoro's Vulkan status is recorded from the build result, not from the presence of Vulkan tools. Its runtime benchmark may still select CPU.
- Downloads and preparation run in process groups. Cancellation waits for termination and escalates to SIGKILL when necessary before publishing a terminal job state. A process that cannot be confirmed stopped leaves the job state non-terminal.
- Unsupported TTS adapters are rejected by the Agent before any Hugging Face metadata inspection or download.
- The installer resolves a branch/tag to a commit SHA so files cannot come from different moving revisions during one installation.

## Selecting and verifying a voice

- The Settings page lists only TTS models whose registry receipt is `ready` and whose preparation/benchmark completed. Downloaded or unprepared models cannot be activated.
- Activation validates the model and runtime file paths against the managed workspace, then atomically writes the active voice configuration. Switching models stops the Agent-owned runtime so the next request starts the selected engine.
- The voice status endpoint distinguishes configuration validity from runtime state. The local TTS runtime is normally started on demand; a ready-on-demand state is not treated as a failed runtime.
- The **Test audio** action sends a real local synthesis request, validates NDJSON PCM chunks and attempts browser playback through Web Audio. It reports synthesis and browser playback success. It cannot prove that physical speakers are connected, unmuted or at an audible volume.
- Legacy runtime token files ending in the literal characters `\\n` are migrated to a real newline using an atomic mode-0600 rewrite. The Agent does not kill an unknown process occupying TCP port 47655; it reports a port conflict instead.
- Piper is loaded with the exact ONNX JSON config file recorded by the installer. The configured voice is Cadu Medium; the Kokoro package currently contains `pf_dora`.

## Speech timing

**Neural Speech Streaming (experimental implementation):** when automatic speech is enabled in Chat and a supported voice is active, the browser feeds actual Ollama text deltas to a bounded speech queue. The segmenter waits for sentence boundaries or a maximum segment size, then sends each segment to the existing local TTS endpoint. The browser schedules returned PCM chunks progressively through the existing AudioContext while Ollama is still generating the answer.

- The browser pauses consumption of the model event stream when the bounded speech queue is full, applying backpressure instead of allowing unbounded audio work to accumulate.
- Generation cancellation, disabling automatic speech, or starting another playback cancels queued synthesis and active TTS requests.
- TTS failure is isolated from text generation. The complete text response is retained and can still be played with its message-level speaker control.
- Code/file-generation requests are excluded from live narration; their validated summary continues to use the existing post-completion voice path.
- Queue depth, segment count, first-audio latency and synthesized-audio timing are measured locally. Internal Ollama timings are only used when the local API reports them.
- Automatic speech remains subject to the browser's user-gesture audio policy. The Chat toggle/Send action unlocks the AudioContext before streaming begins.

The first implementation is behind the existing automatic-speech preference and uses the active voice adapter without changing Piper/Kokoro runtime contracts. Host validation is still required for actual Piper Cadu synthesis, browser audio playback, cancellation under load and resource usage. CI mocks validate segmentation, ordering, queue backpressure and cancellation; they do not prove audible playback on physical hardware.

## License and provenance

The repository's root `LICENSE` is GNU GPL version 2. Component and model licenses remain separate and must be checked against the exact upstream revision and model card before redistribution. The Piper runtime, Cadu voice, Kokoro source/build dependencies and model weights do not share one license by assumption. The voice registry stores per-runtime license notices and upstream revision details where available.

## Validation

Run the software checks from the repository root:

```bash
bash -n agent/install.sh
node --check assets/js/settings/voice.js
node tests/media-model-download-readiness.test.cjs
python -m py_compile agent/ialocal_agent.py agent/media_model_manager.py agent/voice_install_manager.py agent/voice_runtime_server.py agent/install_release.py
python -m unittest discover -s agent/tests -v
```

These checks do not replace compiling Kokoro on a supported Linux host, installing Piper in a clean environment, exercising both TTS engines against actual model files, testing AMD/Vulkan on a real GPU, or listening to the resulting speech in a browser. Those validations must be reported separately.
