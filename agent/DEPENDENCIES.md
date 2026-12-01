# Python dependency manager

The local Python executor inspects imports before each run. Recognized PyPI distributions are installed only after browser confirmation, into `$XDG_RUNTIME_DIR/ialocal-agent/ialocal-python-envs/python`; the environment inherits system site packages but keeps new packages isolated from the system interpreter. The installer deploys `dependency_manager.py` beside `ialocal_agent.py`.

Known system dependencies are reported, not installed automatically. On Arch Linux, Tkinter's missing `tk` shared library is reported as `sudo pacman -S tk`. Unknown imports are displayed for manual review and are never passed blindly to pip.

Package installation is capped at 20 validated distribution names, uses pip without shell interpolation, requires binary wheels, and has a 180-second timeout. The sandbox remains network-isolated during program execution.


## Dedicated model downloader environment

The curl installer provisions `$IALOCAL_AI_ROOT/Environments/MediaDownloader` and installs the bounded Hugging Face Hub client there. It is separate from the IAlocal Agent interpreter and the per-execution Python environment. The downloader process is only used to inspect approved model metadata and fetch snapshots. It does not import or execute downloaded model code or weights.

Downloads use `HF_HOME`, `HF_HUB_CACHE`, and `HF_XET_CACHE` below `$IALOCAL_AI_ROOT/Caches/HuggingFace`; snapshots are written only to `Models/Downloads/TTS` or `Models/Downloads/Image`. The installer adds these paths to the Agent service's `ReadWritePaths`. No media inference stack (PyTorch, Diffusers, Piper, ComfyUI, etc.) is installed by this downloader environment.
