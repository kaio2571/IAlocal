# Python dependency manager

The local Python executor inspects imports before each run. Recognized PyPI distributions are installed only after browser confirmation, into `$XDG_RUNTIME_DIR/ialocal-agent/ialocal-python-envs/python`; the environment inherits system site packages but keeps new packages isolated from the system interpreter. The installer deploys `dependency_manager.py` beside `ialocal_agent.py`.

Known system dependencies are reported, not installed automatically. On Arch Linux, Tkinter's missing `tk` shared library is reported as `sudo pacman -S tk`. Unknown imports are displayed for manual review and are never passed blindly to pip.

Package installation is capped at 20 validated distribution names, uses pip without shell interpolation, requires binary wheels, and has a 180-second timeout. The sandbox remains network-isolated during program execution.


## Dedicated model downloader environment

The curl installer provisions `$IALOCAL_AI_ROOT/Environments/MediaDownloader` and installs the bounded Hugging Face Hub client there. It is separate from the IAlocal Agent interpreter and the per-execution Python environment. The downloader process is only used to inspect approved model metadata and fetch snapshots. It does not import or execute downloaded model code or weights.

Downloads use `HF_HOME`, `HF_HUB_CACHE`, and `HF_XET_CACHE` below `$IALOCAL_AI_ROOT/Caches/HuggingFace`; snapshots are written only to `Models/Downloads/TTS` or `Models/Downloads/Image`. The installer adds these paths to the Agent service's `ReadWritePaths`. No media inference stack (PyTorch, Diffusers, Piper, ComfyUI, etc.) is installed by this downloader environment.


## Dedicated voice runtime and optimization

Voice executors are model-specific and live under `Environments/TTS/runtimes`; downloaded and optimized weights remain under `Models/Downloads/TTS` and `Models/Optimized/TTS`. The Agent does not import or execute code from a downloaded model repository.

- Piper: a version-pinned virtual environment contains `piper-tts==1.8.0` and `onnxruntime==1.23.2`. The optimizer creates an offline ONNX Runtime graph-optimized candidate, then benchmarks the original and candidate with the same Brazilian Portuguese sample and CPU provider. Promotion requires at least 5% lower median synthesis time and no more than 5% audio-duration drift. The original voice files remain untouched; if the candidate fails the gate, the original is selected.
- Kokoro: the runtime source is checked out at a fixed upstream commit; git submodules are initialized from the pinned gitlinks. CMake builds are local and bounded to two parallel jobs. The Agent never installs system packages or requests root. Missing compiler, espeak-ng development files, or build prerequisites leave the model downloaded but inactive. Vulkan is selected only when the build exposes it and five measured cold-process runs show at least 5% advantage over the CPU baseline; otherwise CPU remains active.
- Other TTS models remain `downloaded_unprepared` until an adapter and acceptance tests exist. A downloaded checkpoint is not treated as an installed runtime.

The selected runtime is written atomically to `Executors/TTS/active.json`. The loopback service is started on demand, uses a private token in the protected Agent config directory, and serves the existing NDJSON audio stream contract. Preparation is serialized with a filesystem lock to avoid competing model builds and pip installations.

No universal performance gain is claimed. Benchmark records include hardware fingerprint, model hashes, runtime versions, test conditions, medians and limitations. The benchmark is a local operational comparison, not a perceptual MOS/audio-quality evaluation.

## Manifest-driven environment provisioner (Agent 0.29.6)

The IAlocal runtime package is declared in `environment-manifest.json`. The manifest is versioned with the Agent and is the single source of truth for the Python modules and support files fetched by `install.sh`. The installer resolves the repository reference to an immutable commit, downloads the manifest and every declared file from that same commit, rejects path traversal/duplicate entries, parses and compiles the complete Python package, validates internal imports against the manifest, and only then activates it through the existing atomic release helper. A failed validation leaves the active release untouched.

The local diagnostic endpoint is `GET /v1/environment/status`. It reports:

- Linux distribution, architecture and detected package manager;
- required Agent baseline checks (Python 3.10+, Python `venv`/`ensurepip`, Bash, curl and user systemd);
- optional developer/native toolchains (Git, Node.js, C/C++, CMake, Make, Ninja and pkg-config);
- Vulkan headers, loader, SPIR-V tools, Vulkan enumeration and physical GPU detection (software rasterizers do not count);
- development language/source gates (Python, JavaScript modules, Bash, C/C++, HTML/CSS and JSON);
- executor state for Ollama, ComfyUI, stable-diffusion.cpp, TTS and the isolated Hugging Face downloader.

The diagnostic is read-only. It does not run a package manager, request root, create a runtime, clone an executor, install PyTorch, download weights or modify a driver. Suggested Arch/pacman, Debian/Ubuntu/apt and Fedora/dnf commands are returned as text with `manual_user_approval_required`; the web UI only displays and copies them.

### Runtime provisioning boundaries

| Component | Provisioning owner | Policy |
|---|---|---|
| IAlocal Agent modules and manifest | `agent/install.sh` | Download from a pinned commit; validate the complete staged package; atomic activation |
| Ollama | Main installer / existing system service | Install official upstream installer only when the binary is absent; preserve existing services and weights |
| Hugging Face Hub downloader | Main installer | Isolated virtual environment; downloader only, no model-code execution or inference stack |
| ComfyUI and PyTorch | ComfyUI-specific runtime | Detect existing installation and Python/PyTorch; no automatic clone or ROCm/CUDA wheel choice |
| stable-diffusion.cpp | Vulkan runtime manager | Pinned upstream source; user-triggered bounded build after toolchain and hardware checks |
| Piper / Kokoro.cpp | Voice installation manager | Per-runtime isolated environment or pinned native build; only supported adapters are prepared |
| Model weights/checkpoints | Catalog/download lifecycle | Explicit model selection, license and format checks; never downloaded as a side effect of toolchain diagnosis |

A detected compiler, shared library or GPU is not proof that an executor can generate media. Each executor retains its own preparation, smoke tests and acceptance gate. For AMD hardware, Vulkan device enumeration and real inference on the target machine remain separate evidence from package presence.

### Source and toolchain verification

The CI matrix runs Python 3.10 and 3.12, compiles every Python source file under `agent/` and `tests/`, syntax-checks every `.js`, `.mjs` and `.cjs` file, runs `bash -n` on every shell script, parses repository JSON manifests, and compiles C11/C++17 smoke sources. HTML/CSS are validated through the pinned IA Roadmap V1 gate and Chromium V2 browser tests. Rust/Cargo is explicitly recorded as not used by the current IAlocal source tree; it is not installed as an artificial prerequisite.

The manifest/package validator can be run locally:

```bash
python agent/environment_provisioner.py --summary
python agent/environment_provisioner.py --json
python agent/environment_provisioner.py --validate-package --package-dir agent --manifest agent/environment-manifest.json --agent-version 0.29.6
```

The first command reports the required baseline plus optional gaps. The second emits the structured report. The third validates the local Agent package without installing anything.

### systemd user bus in the Agent service context

The environment probe for `systemctl --user show-environment` runs from the Agent's own systemd user unit, not from the interactive installer shell. Generic subprocesses receive a deliberately minimal environment; for this specific probe the provisioner reconstructs only `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` after checking that the runtime directory is private (no group/other permissions), owned by the current UID, and contains a non-symlink Unix `bus` socket owned by that same UID. A caller-supplied D-Bus address is not trusted. The result text is redacted so the user manager's environment variables cannot appear in the UI. If the validated socket is unavailable, the check remains failed; it is not downgraded to optional.
