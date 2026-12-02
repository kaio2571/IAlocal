# Python dependency manager

The local Python executor inspects imports before each run. Recognized PyPI distributions are installed only after browser confirmation, into `$XDG_RUNTIME_DIR/ialocal-agent/ialocal-python-envs/python`; the environment inherits system site packages but keeps new packages isolated from the system interpreter. The installer deploys `dependency_manager.py` beside `ialocal_agent.py`.

Known system dependencies are reported, not installed automatically. On Arch Linux, Tkinter's missing `tk` shared library is reported as `sudo pacman -S tk`. Unknown imports are displayed for manual review and are never passed blindly to pip.

Package installation is capped at 20 validated distribution names, uses pip without shell interpolation, requires binary wheels, and has a 180-second timeout. The sandbox remains network-isolated during program execution.


## Dedicated model downloader environment

The curl installer provisions `$IALOCAL_AI_ROOT/Environments/MediaDownloader` and installs the bounded Hugging Face Hub client there. It is separate from the IAlocal Agent interpreter and the per-execution Python environment. The downloader process is only used to inspect approved model metadata and fetch snapshots. It does not import or execute downloaded model code or weights.

Downloads use `HF_HOME`, `HF_HUB_CACHE`, and `HF_XET_CACHE` below `$IALOCAL_AI_ROOT/Caches/HuggingFace`; snapshots are written only to `Models/Downloads/TTS` or `Models/Downloads/Image`. The installer adds these paths to the Agent service's `ReadWritePaths`. No media inference stack (PyTorch, Diffusers, Piper, ComfyUI, etc.) is installed by this downloader environment.


## Dedicated voice runtime and optimization

Voice executors are model-specific and live under `Environments/TTS/runtimes`; downloaded and optimized weights remain under `Models/Downloads/TTS` and `Models/Optimized/TTS`. The Agent does not import or execute code from a downloaded model repository.

- Piper: a version-pinned virtual environment contains `piper-tts==1.3.1` and `onnxruntime==1.23.2`. The optimizer creates an offline ONNX Runtime graph-optimized candidate, then benchmarks the original and candidate with the same Brazilian Portuguese sample and CPU provider. Promotion requires at least 5% lower median synthesis time and no more than 5% audio-duration drift. The original voice files remain untouched; if the candidate fails the gate, the original is selected.
- Kokoro: the runtime source is checked out at a fixed upstream commit; git submodules are initialized from the pinned gitlinks. CMake builds are local and bounded to two parallel jobs. The Agent never installs system packages or requests root. Missing compiler, espeak-ng development files, or build prerequisites leave the model downloaded but inactive. Vulkan is selected only when the build exposes it and five measured cold-process runs show at least 5% advantage over the CPU baseline; otherwise CPU remains active.
- Other TTS models remain `downloaded_unprepared` until an adapter and acceptance tests exist. A downloaded checkpoint is not treated as an installed runtime.

The selected runtime is written atomically to `Executors/TTS/active.json`. The loopback service is started on demand, uses a private token in the protected Agent config directory, and serves the existing NDJSON audio stream contract. Preparation is serialized with a filesystem lock to avoid competing model builds and pip installations.

No universal performance gain is claimed. Benchmark records include hardware fingerprint, model hashes, runtime versions, test conditions, medians and limitations. The benchmark is a local operational comparison, not a perceptual MOS/audio-quality evaluation.
