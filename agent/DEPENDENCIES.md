# Python dependency manager

The local Python executor inspects imports before each run. Recognized PyPI distributions are installed only after browser confirmation, into `$XDG_RUNTIME_DIR/ialocal-agent/ialocal-python-envs/python`; the environment inherits system site packages but keeps new packages isolated from the system interpreter. The installer deploys `dependency_manager.py` beside `ialocal_agent.py`.

Known system dependencies are reported, not installed automatically. On Arch Linux, Tkinter's missing `tk` shared library is reported as `sudo pacman -S tk`. Unknown imports are displayed for manual review and are never passed blindly to pip.

Package installation is capped at 20 validated distribution names, uses pip without shell interpolation, requires binary wheels, and has a 180-second timeout. The sandbox remains network-isolated during program execution.
