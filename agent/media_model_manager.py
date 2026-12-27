#!/usr/bin/env python3
"""Safe, allowlisted Hugging Face model downloads into the IAlocal AI workspace.

Downloads are staged under Models/Downloads/{TTS,Image}; a successful download
creates a metadata receipt under Models/Registry/{TTS,Image}. Nothing is loaded
or executed by this module.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import fcntl
from contextlib import contextmanager
import io
import json
import os
import re
import shutil
import signal
import stat
import threading
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import artifact_integrity

MAX_DOWNLOAD_BYTES = 100 * 1024**3
MAX_CONCURRENT_DOWNLOADS = 2
MEDIA_CATEGORY_FOLDERS = {"tts": "TTS", "image": "Image", "vision": "Vision"}


def _category_folder(category: str) -> str:
    try:
        return MEDIA_CATEGORY_FOLDERS[category]
    except (KeyError, TypeError):
        raise ValueError("media_model_category_invalid") from None

HF_DOWNLOAD_WORKERS = 4
_START_LOCK = threading.Lock()
DISK_RESERVE_BYTES = 512 * 1024**2
JOB_ID_RE = re.compile(r"^[a-f0-9]{32}$")
TOKEN_RE = re.compile(r"^hf_[A-Za-z0-9]{10,}$")

# Repo IDs are fixed in code. User input can select an ID, never a URL or path.
MEDIA_MODELS: dict[str, dict[str, dict[str, Any]]] = {
    "tts": {
        "piper-cadu-medium": {
            "name": "Piper TTS · Cadu pt-BR", "repo_id": "rhasspy/piper-voices",
            "model_file": "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx",
            "allow_patterns": [
                "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx",
                "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json",
            ],
            "license": "MIT (repositório) · CC0 (dataset)",
            "runtime_license_notice": "Runtime Piper GPL-3.0-or-later; model card Cadu informa dataset CC0.",
            "source": "https://huggingface.co/rhasspy/piper-voices",
            "note": "Inclui somente a voz Cadu Medium pt_BR (.onnx + .json). O Agent instala o runtime Piper isolado, otimiza e valida a voz antes de ativá-la.",
        },
        "piper-edresson-low": {
            "name": "Piper TTS · Edresson pt-BR", "repo_id": "rhasspy/piper-voices",
            "model_file": "pt/pt_BR/edresson/low/pt_BR-edresson-low.onnx",
            "allow_patterns": [
                "pt/pt_BR/edresson/low/pt_BR-edresson-low.onnx",
                "pt/pt_BR/edresson/low/pt_BR-edresson-low.onnx.json",
            ],
            "license": "MIT (repositório) · CC BY 4.0 (dataset TTS-Portuguese-Corpus)",
            "runtime_license_notice": "Runtime Piper GPL-3.0-or-later; dataset TTS-Portuguese-Corpus sob CC BY 4.0, com atribuição.",
            "source": "https://huggingface.co/rhasspy/piper-voices",
            "note": "Voz pt_BR low de aproximadamente 63,1 MB. O manifesto baixa apenas ONNX + JSON; o Agent prepara o runtime Piper e executa benchmark.",
        },
        "piper-faber-medium": {
            "name": "Piper TTS · Faber pt-BR", "repo_id": "rhasspy/piper-voices",
            "model_file": "pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx",
            "allow_patterns": [
                "pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx",
                "pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx.json",
            ],
            "license": "MIT (repositório) · CC0 (dataset)",
            "runtime_license_notice": "Runtime Piper GPL-3.0-or-later; model card do Faber informa dataset CC0.",
            "source": "https://huggingface.co/rhasspy/piper-voices",
            "note": "Voz pt_BR medium de aproximadamente 63,2 MB. O manifesto baixa apenas ONNX + JSON; o Agent prepara o runtime Piper e executa benchmark.",
        },
        "kokoro-82m": {
            "name": "Kokoro TTS · pf_dora", "repo_id": "simonfxr/kokoro.cpp-GGUF",
            "model_file": "kokoro-82m-q8_0.gguf",
            "voice_file": "voices/kokoro-voice-pf_dora.gguf",
            "allow_patterns": [
                "kokoro-82m-q8_0.gguf",
                "voices/kokoro-voice-pf_dora.gguf",
            ],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/simonfxr/kokoro.cpp-GGUF",
            "note": "Inclui o modelo Q8_0 e o pacote de voz brasileiro pf_dora. O Agent compila o runtime kokoro.cpp, executa cinco medições e ativa o backend validado.",
        },
        "kokoro-82m-pm-alex": {
            "name": "Kokoro TTS · pm_alex", "repo_id": "simonfxr/kokoro.cpp-GGUF",
            "model_file": "kokoro-82m-q8_0.gguf",
            "voice_file": "voices/kokoro-voice-pm_alex.gguf",
            "allow_patterns": [
                "kokoro-82m-q8_0.gguf",
                "voices/kokoro-voice-pm_alex.gguf",
            ],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/simonfxr/kokoro.cpp-GGUF",
            "note": "Inclui o modelo Q8_0 e o pacote oficial de voz brasileira pm_alex. O Agent compila e valida o runtime kokoro.cpp antes da ativação.",
        },
        "kokoro-82m-pm-santa": {
            "name": "Kokoro TTS · pm_santa", "repo_id": "simonfxr/kokoro.cpp-GGUF",
            "model_file": "kokoro-82m-q8_0.gguf",
            "voice_file": "voices/kokoro-voice-pm_santa.gguf",
            "allow_patterns": [
                "kokoro-82m-q8_0.gguf",
                "voices/kokoro-voice-pm_santa.gguf",
            ],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/simonfxr/kokoro.cpp-GGUF",
            "note": "Inclui o modelo Q8_0 e o pacote oficial de voz brasileira pm_santa. O Agent compila e valida o runtime kokoro.cpp antes da ativação.",
        },
        "xtts-v2": {
            "name": "XTTS-v2", "repo_id": "coqui/XTTS-v2",
            "license": "Coqui Public Model License", "source": "https://huggingface.co/coqui/XTTS-v2",
            "note": "A licença própria do checkpoint deve ser aceita e respeitada.",
        },
        "f5-tts": {
            "name": "F5-TTS", "repo_id": "SWivid/F5-TTS",
            "license": "CC-BY-NC-4.0", "source": "https://huggingface.co/SWivid/F5-TTS",
            "note": "O repositório é grande; o download não concede uso comercial.",
        },
        "gpt-sovits-pretrained": {
            "name": "GPT-SoVITS", "repo_id": "lj1995/GPT-SoVITS",
            "license": "MIT (repositório de pesos)", "source": "https://huggingface.co/lj1995/GPT-SoVITS",
            "note": "Repositório de pesos publicado por terceiro para o projeto; confirme a proveniência de cada componente.",
        },
        "qwen3-tts-0-6b": {
            "name": "Qwen3-TTS 0.6B", "repo_id": "Qwen/Qwen3-TTS-12Hz-0.6B-Base",
            "license": "Apache-2.0", "source": "https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-Base",
            "note": "Checkpoint oficial Base 0.6B; outros modos/variantes são repositórios separados.",
        },
        "cosyvoice3-0-5b": {
            "name": "CosyVoice 3", "repo_id": "FunAudioLLM/Fun-CosyVoice3-0.5B-2512",
            "license": "Apache-2.0", "source": "https://huggingface.co/FunAudioLLM/Fun-CosyVoice3-0.5B-2512",
            "note": "Checkpoint 0.5B; recursos auxiliares e runtime podem exigir downloads adicionais.",
        },
        "fish-speech-s2-pro": {
            "name": "Fish Speech S2 Pro", "repo_id": "fishaudio/s2-pro",
            "license": "Fish Audio Research License", "source": "https://huggingface.co/fishaudio/s2-pro",
            "note": "Acesso pode exigir aceite da licença de pesquisa e token Hugging Face.",
        },
    },
    "image": {
        "stable-diffusion-1-5": {
            "name": "Stable Diffusion 1.5", "repo_id": "stable-diffusion-v1-5/stable-diffusion-v1-5",
            "allow_patterns": ["v1-5-pruned-emaonly.safetensors"],
            "license": "CreativeML Open RAIL-M", "source": "https://huggingface.co/stable-diffusion-v1-5/stable-diffusion-v1-5",
            "note": "Baixa o checkpoint EMA-only SafeTensors (4,27 GB), sem copiar artefatos desnecessários do repositório.",
        },
        "dreamshaper-8-lcm": {
            "name": "DreamShaper 8 LCM", "repo_id": "Lykon/dreamshaper-8-lcm",
            "allow_patterns": ["DreamShaper8_LCM.safetensors"],
            "license": "Other (verificar model card)", "source": "https://huggingface.co/Lykon/dreamshaper-8-lcm",
            "note": "Checkpoint LCM SafeTensors (2,13 GB). Requer executor compatível com Stable Diffusion 1.5/LCM.",
        },
        "realistic-vision-v6": {
            "name": "Realistic Vision V6.0 + VAE", "repo_id": "SG161222/Realistic_Vision_V6.0_B1_noVAE",
            "allow_patterns": ["Realistic_Vision_V6.0_NV_B1_fp16.safetensors"],
            "sources": [
                {
                    "repo_id": "SG161222/Realistic_Vision_V6.0_B1_noVAE",
                    "allow_patterns": ["Realistic_Vision_V6.0_NV_B1_fp16.safetensors"],
                    "target_subdir": "",
                },
                {
                    "repo_id": "stabilityai/sd-vae-ft-mse-original",
                    "allow_patterns": ["vae-ft-mse-840000-ema-pruned.safetensors"],
                    "target_subdir": "vae",
                },
            ],
            "license": "CreativeML Open RAIL-M (checkpoint) + MIT (VAE)",
            "source": "https://huggingface.co/SG161222/Realistic_Vision_V6.0_B1_noVAE",
            "note": "Bundle fp16 (~2,13 GB) + VAE recomendado (~335 MB); o VAE fica em vae/ no mesmo pacote.",
        },
        "sdxl-turbo": {
            "name": "SDXL Turbo", "repo_id": "stabilityai/sdxl-turbo",
            "license": "Stability AI Community License", "source": "https://huggingface.co/stabilityai/sdxl-turbo",
            "note": "Verifique as condições comerciais da licença Stability AI.",
        },
        "pixart-alpha": {
            "name": "PixArt-Alpha", "repo_id": "PixArt-alpha/PixArt-XL-2-1024-MS",
            "license": "CreativeML Open RAIL++-M", "source": "https://huggingface.co/PixArt-alpha/PixArt-XL-2-1024-MS",
            "note": "Repositório oficial de checkpoint Diffusers; verifique requisitos do T5.",
        },
        "sdxl-1-0": {
            "name": "Stable Diffusion XL 1.0", "repo_id": "stabilityai/stable-diffusion-xl-base-1.0",
            "license": "CreativeML Open RAIL++-M", "source": "https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0",
            "note": "Download completo do repositório Diffusers.",
        },
        "pixart-sigma": {
            "name": "PixArt-Sigma", "repo_id": "PixArt-alpha/PixArt-Sigma",
            "license": "OpenRAIL++", "source": "https://huggingface.co/PixArt-alpha/PixArt-Sigma",
            "note": "Repositório contém checkpoints .pth; baixar não executa nem valida esses arquivos.",
        },
        "playground-v2-5": {
            "name": "Playground v2.5", "repo_id": "playgroundai/playground-v2.5-1024px-aesthetic",
            "license": "Playground v2.5 Community License", "source": "https://huggingface.co/playgroundai/playground-v2.5-1024px-aesthetic",
            "note": "Verifique as condições da licença comunitária.",
        },
        "flux-1-schnell": {
            "name": "FLUX.1 Schnell", "repo_id": "black-forest-labs/FLUX.1-schnell",
            "license": "Apache-2.0", "source": "https://huggingface.co/black-forest-labs/FLUX.1-schnell",
            "note": "Pode solicitar aceite/identificação no Hugging Face; token é opcional.",
        },
        "flux-1-dev": {
            "name": "FLUX.1 Dev", "repo_id": "black-forest-labs/FLUX.1-dev",
            "license": "FLUX.1-dev Non-Commercial License", "source": "https://huggingface.co/black-forest-labs/FLUX.1-dev",
            "note": "Gated. Aceite a licença não comercial e a política de uso no Hugging Face antes do download.",
        },
        "sd-3-5-medium": {
            "name": "Stable Diffusion 3.5 Medium", "repo_id": "stabilityai/stable-diffusion-3.5-medium",
            "license": "Stability AI Community License", "source": "https://huggingface.co/stabilityai/stable-diffusion-3.5-medium",
            "note": "Confira os limites da Stability Community License para uso comercial.",
        },
        "chroma1-hd": {
            "name": "Chroma1-HD · FP8 Mixed + T5 FP8 + VAE",
            "repo_id": "Comfy-Org/Chroma1-HD",
            "sources": [
                {
                    "repo_id": "Comfy-Org/Chroma1-HD",
                    "allow_patterns": ["split_files/diffusion_models/Chroma1-HD-fp8mixed.safetensors"],
                    "target_subdir": "diffusion_models",
                },
                {
                    "repo_id": "comfyanonymous/flux_text_encoders",
                    "allow_patterns": ["t5xxl_fp8_e4m3fn_scaled.safetensors"],
                    "target_subdir": "text_encoders",
                },
                {
                    "repo_id": "Comfy-Org/Lumina_Image_2.0_Repackaged",
                    "allow_patterns": ["split_files/vae/ae.safetensors"],
                    "target_subdir": "vae",
                },
            ],
            "license": "Apache-2.0 (Chroma1-HD); revisar licenças dos componentes T5 e VAE",
            "source": "https://huggingface.co/Comfy-Org/Chroma1-HD",
            "note": "Bundle completo para o workflow oficial do ComfyUI: Chroma1-HD-fp8mixed (~9,19 GB), T5 XXL FP8 (~4,8 GB) e VAE ae.safetensors (~320 MB). Requer ComfyUI compatível e reinicialização para reconhecer os arquivos. Compatibilidade de execução não é garantida em GPUs com menos de 12 GB de VRAM.",
        },
        "chroma1-hd-gguf-q4-ks": {
            "name": "Chroma1-HD · GGUF Q4_K_S",
            "repo_id": "silveroxides/Chroma1-HD-GGUF",
            "allow_patterns": ["Chroma1-HD-Q4_K_S.gguf"],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/silveroxides/Chroma1-HD-GGUF",
            "note": "Transformer Chroma1-HD de 8,9B parâmetros, arquitetura FLUX.1 Schnell modificada, quantização GGUF Q4_K_S (~5,43 GB). Este item baixa somente Chroma1-HD-Q4_K_S.gguf. Para o workflow ComfyUI também são necessários T5 XXL, VAE FLUX e o custom node ComfyUI-GGUF (Unet Loader GGUF); eles não são incluídos nem ativados por este download. Resolução de referência: até 1024 × 1024 e além, condicionada ao workflow e à memória disponível. Requisitos de execução são estimativas; backend AMD/Vulkan não validado.",
        },
    },
    "vision": {
        "qwen3-vl-4b-q4-k-m": {
            "name": "Qwen3-VL-4B-Instruct · Q4_K_M",
            "repo_id": "unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "allow_patterns": ["Qwen3-VL-4B-Instruct-Q4_K_M.gguf", "mmproj-BF16.gguf"],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "note": "Bundle multimodal: pesos Q4_K_M (~2,50 GB) + arquivo mmproj-BF16.gguf (~0,84 GB), total aproximado de 3,34 GB. O download é validado e armazenado em staging; não instala nem ativa o executor multimodal."
        },
        "qwen3-vl-4b-q5-k-m": {
            "name": "Qwen3-VL-4B-Instruct · Q5_K_M",
            "repo_id": "unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "allow_patterns": ["Qwen3-VL-4B-Instruct-Q5_K_M.gguf", "mmproj-BF16.gguf"],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "note": "Bundle multimodal: pesos Q5_K_M (~2,89 GB) + arquivo mmproj-BF16.gguf (~0,84 GB), total aproximado de 3,73 GB. O download é validado e armazenado em staging; não instala nem ativa o executor multimodal."
        },
        "qwen3-vl-4b-q8-0": {
            "name": "Qwen3-VL-4B-Instruct · Q8_0",
            "repo_id": "unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "allow_patterns": ["Qwen3-VL-4B-Instruct-Q8_0.gguf", "mmproj-BF16.gguf"],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "note": "Bundle multimodal: pesos Q8_0 (~4,28 GB) + arquivo mmproj-BF16.gguf (~0,84 GB), total aproximado de 5,12 GB. O download é validado e armazenado em staging; não instala nem ativa o executor multimodal."
        },
        "qwen3-vl-4b-bf16": {
            "name": "Qwen3-VL-4B-Instruct · BF16",
            "repo_id": "unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "allow_patterns": ["Qwen3-VL-4B-Instruct-BF16.gguf", "mmproj-BF16.gguf"],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/unsloth/Qwen3-VL-4B-Instruct-GGUF",
            "note": "Bundle multimodal: pesos BF16 (~8,05 GB) + arquivo mmproj-BF16.gguf (~0,84 GB), total aproximado de 8,89 GB. O download é validado e armazenado em staging; não instala nem ativa o executor multimodal."
        },
    },
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".media-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise



@contextmanager
def _job_state_lock(path: Path):
    """Serialize read/modify/write operations across the Agent and worker processes."""
    path = Path(path)
    lock_path = path.with_name(path.name + ".lock")
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(str(lock_path), flags, 0o600)
    except OSError:
        raise RuntimeError("media_job_state_lock_unavailable") from None
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise RuntimeError("media_job_state_lock_unsafe")
        os.fchmod(descriptor, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)


def _update_job_state(
    path: Path,
    updates: dict[str, Any],
    *,
    expected_status: str | tuple[str, ...] | None = None,
    expected_fields: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool]:
    """Atomically merge job fields without losing another process's updates."""
    with _job_state_lock(path):
        try:
            state = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise RuntimeError("media_download_state_corrupt") from None
        if not isinstance(state, dict):
            raise RuntimeError("media_download_state_corrupt")
        if expected_status is not None:
            expected = (expected_status,) if isinstance(expected_status, str) else expected_status
            if state.get("status") not in expected:
                return state, False
        if expected_fields and any(state.get(key) != value for key, value in expected_fields.items()):
            return state, False
        state.update(updates)
        _write_json(Path(path), state)
        return state, True


def _watch_download_process(process: subprocess.Popen[Any], state_path: Path) -> None:
    """Record worker exits that happen outside its Python exception handler (e.g. OOM/SIGKILL)."""
    try:
        return_code = process.wait()
    except Exception:
        return
    if return_code < 0:
        signal_number = -return_code
        try:
            signal_name = signal.Signals(signal_number).name
        except ValueError:
            signal_name = "SIG" + str(signal_number)
        updates = {
            "status": "interrupted",
            "stage": "interrupted",
            "stage_label": "Download interrompido",
            "error": "worker_terminated_by_signal",
            "worker_exit_code": return_code,
            "worker_termination_signal": signal_name,
            "progress_indeterminate": False,
            "updated_at": _now(),
        }
    else:
        updates = {
            "status": "failed",
            "stage": "failed",
            "stage_label": "Download falhou",
            "error": "media_download_worker_exit_without_terminal_state" if return_code == 0
                else "media_download_worker_exit_nonzero",
            "worker_exit_code": return_code,
            "progress_indeterminate": False,
            "updated_at": _now(),
        }
    try:
        _, updated = _update_job_state(state_path, updates, expected_status="running")
        if not updated:
            # Status polling may have recorded a generic interruption first. Preserve
            # its terminal state while enriching it with the exact worker signal/exit.
            _update_job_state(
                state_path, updates,
                expected_status="interrupted",
                expected_fields={"error": "process_ended_unexpectedly"},
            )
    except (OSError, RuntimeError):
        pass

def _process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    if sys.platform.startswith("linux"):
        try:
            fields = Path(f"/proc/{pid}/stat").read_text(encoding="ascii").split(") ", 1)[1].split()
            if fields and fields[0] in {"Z", "X"}:
                return False
        except (OSError, IndexError):
            pass
    return True


def _process_group_alive(pgid: int, session_id: int | None = None) -> bool:
    """Check the complete managed process group, optionally bounded to its session.

    Download workers use start_new_session=True, so their PGID and SID equal
    the worker PID. Checking both prevents an unrelated process group from
    being mistaken for a still-running download after PID reuse.
    """
    if pgid <= 0:
        return False
    if sys.platform.startswith("linux"):
        for stat_path in Path("/proc").glob("[0-9]*/stat"):
            try:
                fields = stat_path.read_text(encoding="ascii").rsplit(") ", 1)[1].split()
                if len(fields) < 4 or fields[0] in {"Z", "X"}:
                    continue
                if int(fields[2]) != pgid:
                    continue
                if session_id is not None and int(fields[3]) != session_id:
                    continue
                return True
            except (OSError, ValueError, IndexError):
                continue
        return False
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _managed_download_alive(state: dict[str, Any]) -> bool:
    """Use a job's complete process group; retain compatibility with old records."""
    try:
        pid = int(state.get("pid") or 0)
        pgid = int(state.get("process_group_id") or 0)
        session_id = int(state.get("process_session_id") or 0)
    except (TypeError, ValueError, OverflowError):
        return False
    if pid <= 0:
        return False
    if pgid > 0:
        return _process_group_alive(pgid, session_id or pgid)
    return _process_alive(pid)


def _terminate_process_group(pgid: int, term_timeout: float = 5.0, kill_timeout: float = 3.0) -> None:
    """Stop the complete installer process group before exposing a terminal job state."""
    if pgid <= 0:
        raise RuntimeError("media_job_process_starting")
    if not _process_group_alive(pgid):
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + max(0.0, term_timeout)
    while _process_group_alive(pgid) and time.monotonic() < deadline:
        time.sleep(0.1)
    if not _process_group_alive(pgid):
        return
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + max(0.0, kill_timeout)
    while _process_group_alive(pgid) and time.monotonic() < deadline:
        time.sleep(0.1)
    if _process_group_alive(pgid):
        raise RuntimeError("media_job_termination_unconfirmed")


def _directory_bytes(directory: Path) -> tuple[int, int]:
    total = 0
    count = 0
    if not directory.is_dir():
        return 0, 0
    for current, dirs, files in os.walk(directory, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
        for name in files:
            path = Path(current) / name
            try:
                if path.is_symlink():
                    continue
                file_stat = path.stat()
                if stat.S_ISREG(file_stat.st_mode):
                    total += file_stat.st_size
                    count += 1
            except OSError:
                continue
    return total, count


def _directory_has_regular_file(directory: Path) -> bool:
    """Stop at the first regular payload file; do not rescan multi-GB models."""
    if not directory.is_dir() or directory.is_symlink():
        return False
    for current, dirs, files in os.walk(directory, followlinks=False):
        dirs[:] = [name for name in dirs if not (Path(current) / name).is_symlink()]
        for name in files:
            candidate = Path(current) / name
            try:
                if not candidate.is_symlink() and stat.S_ISREG(candidate.stat(follow_symlinks=False).st_mode):
                    return True
            except OSError:
                continue
    return False


def _assert_confined_path(root: Path, path: Path, *, directory: bool = False) -> None:
    """Reject pre-existing symlinks and non-directory parents before writing managed downloads."""
    root = Path(root).resolve()
    candidate = Path(path)
    try:
        relative = candidate.relative_to(root)
    except ValueError:
        raise RuntimeError("media_download_storage_unsafe") from None
    if any(part in {"", ".", ".."} for part in relative.parts):
        raise RuntimeError("media_download_storage_unsafe")
    current = root
    for index, part in enumerate(relative.parts):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            raise RuntimeError("media_download_storage_unsafe") from None
        if stat.S_ISLNK(info.st_mode):
            raise RuntimeError("media_download_storage_unsafe")
        is_leaf = index == len(relative.parts) - 1
        if not is_leaf or directory:
            if not stat.S_ISDIR(info.st_mode):
                raise RuntimeError("media_download_storage_unsafe")
        elif not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise RuntimeError("media_download_storage_unsafe")


def _download_plan_complete(target: Path, plan: list[dict[str, Any]]) -> bool:
    """Fast completion gate backed by a freshly source-verified local manifest.

    It deliberately avoids re-hashing multi-gigabyte weights during UI polling.
    A deep re-check is available through artifact_integrity.verify_directory_manifest.
    """
    if not plan:
        return False
    expected_source_files: dict[str, dict[str, Any]] = {}
    requires_source_manifest = False
    for source in plan:
        if not isinstance(source, dict) or not isinstance(source.get("files"), list) or not source["files"]:
            return False
        subdir_text = str(source.get("target_subdir") or "")
        subdir = Path(subdir_text)
        if subdir.is_absolute() or any(part in {"", ".", ".."} for part in subdir.parts if subdir_text):
            return False
        source_root = target / subdir
        for item in source["files"]:
            if not isinstance(item, dict):
                return False
            relative_text = str(item.get("path") or "")
            relative = Path(relative_text)
            expected_size = item.get("size_bytes")
            if (not relative_text or "\\" in relative_text or relative.is_absolute()
                    or any(part in {"", ".", ".."} for part in relative.parts)
                    or isinstance(expected_size, bool) or not isinstance(expected_size, int) or expected_size < 0):
                return False
            candidate = source_root / relative
            try:
                if candidate.is_symlink():
                    return False
                info = candidate.stat(follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_size != expected_size:
                    return False
                if candidate.resolve(strict=True) != candidate:
                    return False
            except (OSError, RuntimeError):
                return False
            source_sha256 = item.get("source_sha256")
            source_sha1 = item.get("source_git_blob_sha1")
            requires_source_manifest = requires_source_manifest or bool(source_sha256 or source_sha1)
            root_relative = (subdir / relative).as_posix() if subdir_text else relative.as_posix()
            expected_source_files[root_relative] = {
                "size_bytes": expected_size,
                "source_sha256": source_sha256,
                "source_git_blob_sha1": item.get("source_git_blob_sha1"),
            }

    manifest_path = target / artifact_integrity.MANIFEST_FILENAME
    if not manifest_path.exists() and not manifest_path.is_symlink():
        return not requires_source_manifest
    try:
        if manifest_path.is_symlink() or not manifest_path.is_file():
            return False
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            not isinstance(manifest, dict)
            or manifest.get("schema_version") != 2
            or manifest.get("local_integrity_verified") is not True
            or manifest.get("source_integrity_verified") is not True and requires_source_manifest
            or not isinstance(manifest.get("manifest_digest"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", manifest["manifest_digest"])
            or not isinstance(manifest.get("files"), list)
        ):
            return False
        entries = manifest["files"]
        if manifest.get("file_count") != len(entries):
            return False
        entry_map: dict[str, dict[str, Any]] = {}
        aggregate = hashlib.sha256()
        for item in entries:
            if not isinstance(item, dict):
                return False
            relative_text = str(item.get("path") or "")
            relative = Path(relative_text)
            size = item.get("size_bytes")
            digest = item.get("sha256")
            if (
                not relative_text or "\\" in relative_text or relative.is_absolute()
                or any(part in {"", ".", ".."} for part in relative.parts)
                or isinstance(size, bool) or not isinstance(size, int) or size < 0
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or relative_text in entry_map
            ):
                return False
            entry_map[relative_text] = item
            aggregate.update(f"{relative_text}:{size}:{digest}\n".encode("utf-8"))
        if aggregate.hexdigest() != manifest["manifest_digest"]:
            return False
        source_summary = manifest.get("source_verification")
        source_proofs: dict[str, dict[str, Any]] = {}
        if requires_source_manifest:
            if (
                not isinstance(source_summary, dict)
                or source_summary.get("ok") is not True
                or source_summary.get("expected_files") != len(expected_source_files)
                or source_summary.get("verified_files") != len(expected_source_files)
                or not isinstance(source_summary.get("files"), list)
            ):
                return False
            for item in source_summary["files"]:
                if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                    return False
                if item["path"] in source_proofs:
                    return False
                source_proofs[item["path"]] = item
            if set(source_proofs) != set(expected_source_files):
                return False
        for relative, expected in expected_source_files.items():
            entry = entry_map.get(relative)
            if not isinstance(entry, dict) or entry.get("size_bytes") != expected["size_bytes"]:
                return False
            proof = source_proofs.get(relative)
            upstream_sha = expected.get("source_sha256")
            upstream_git_sha1 = expected.get("source_git_blob_sha1")
            if requires_source_manifest and not isinstance(proof, dict):
                return False
            if upstream_sha and entry.get("sha256") != upstream_sha:
                return False
            if proof is not None:
                expected_algorithm = "sha256" if upstream_sha else "git_blob_sha1"
                expected_digest = upstream_sha or upstream_git_sha1
                if (
                    proof.get("source_algorithm") != expected_algorithm
                    or proof.get("local_sha256") != entry.get("sha256")
                    or proof.get("source_digest") != expected_digest
                ):
                    return False
        return True
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


class MediaDownloadManager:
    def __init__(self, root: Path, agent_dir: Path):
        self.root = Path(root).expanduser().resolve()
        self.agent_dir = Path(agent_dir).resolve()
        self.python = self.root / "Environments" / "MediaDownloader" / "bin" / "python"
        self.worker = self.agent_dir / "media_model_manager.py"
        self.jobs_dir = self.root / "Catalog" / "media-downloads"

    @contextmanager
    def _manager_lock(self, timeout: float = 600.0):
        """Serialize job admission across threads and independent Agent processes."""
        _assert_confined_path(self.root, self.jobs_dir, directory=True)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        lock_path = self.jobs_dir / ".manager.lock"
        _assert_confined_path(self.root, lock_path)
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            descriptor = os.open(str(lock_path), flags, 0o600)
        except OSError:
            raise RuntimeError("media_download_manager_lock_unavailable") from None
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise RuntimeError("media_download_manager_lock_unsafe")
            os.fchmod(descriptor, 0o600)
            deadline = time.monotonic() + max(0.0, timeout)
            while True:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("media_download_manager_busy")
                    time.sleep(0.05)
            try:
                yield
            finally:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
        finally:
            os.close(descriptor)

    @staticmethod
    def catalog() -> dict[str, dict[str, dict[str, Any]]]:
        return MEDIA_MODELS

    def _definition(self, category: str, model_id: str) -> dict[str, Any]:
        if category not in MEDIA_MODELS or model_id not in MEDIA_MODELS[category]:
            raise KeyError("media_model_not_supported")
        return MEDIA_MODELS[category][model_id]

    def _worker_env(self, token: str | None = None) -> dict[str, str]:
        env = os.environ.copy()
        env["HF_HOME"] = str(self.root / "Caches" / "HuggingFace")
        env["HF_HUB_CACHE"] = str(self.root / "Caches" / "HuggingFace" / "hub")
        env["HF_XET_CACHE"] = str(self.root / "Caches" / "HuggingFace" / "xet")
        env["HF_HUB_DISABLE_TELEMETRY"] = "1"
        env["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
        env.pop("HF_TOKEN", None)
        if token:
            env["HF_TOKEN"] = token
        return env

    def _inspect(
        self, repo_id: str, token: str | None, allow_patterns: list[str] | None = None
    ) -> dict[str, Any]:
        if not self.python.is_file() or not self.worker.is_file():
            raise RuntimeError("media_downloader_not_installed")
        command = [str(self.python), str(self.worker), "--inspect", "--repo", repo_id]
        for pattern in allow_patterns or []:
            command.extend(["--allow-pattern", pattern])
        try:
            result = subprocess.run(
                command, cwd=str(self.agent_dir), env=self._worker_env(token),
                capture_output=True, text=True, timeout=120, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError("huggingface_inspection_failed") from None
        except OSError:
            raise RuntimeError("media_downloader_not_installed") from None
        try:
            payload = json.loads(result.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            raise RuntimeError("huggingface_inspection_failed") from None
        if result.returncode != 0 or not payload.get("ok"):
            error = payload.get("error") if isinstance(payload, dict) else None
            allowed = {
                "huggingface_auth_required", "huggingface_repo_not_found",
                "huggingface_connection_failed", "huggingface_metadata_incomplete",
                "media_downloader_dependency_missing",
            }
            safe_error = error if error in allowed else "huggingface_inspection_failed"
            diagnostic = payload.get("diagnostic") if isinstance(payload, dict) else None
            if isinstance(diagnostic, str) and diagnostic:
                diagnostic = re.sub(r"hf_[A-Za-z0-9]{10,}", "[redacted]", diagnostic)[:400]
                raise RuntimeError(safe_error + ": " + diagnostic)
            raise RuntimeError(safe_error)
        return payload

    def _state_path(self, job_id: str) -> Path:
        if not JOB_ID_RE.fullmatch(job_id):
            raise ValueError("invalid_media_job_id")
        return self.jobs_dir / (job_id + ".json")

    def _start_unlocked(self, category: str, model_id: str, token: str = "") -> dict[str, Any]:
        definition = self._definition(category, model_id)
        if category == "tts":
            try:
                from voice_install_manager import SUPPORTED_ADAPTERS
            except ImportError:
                raise RuntimeError("voice_runtime_adapter_unavailable") from None
            if model_id not in SUPPORTED_ADAPTERS:
                raise RuntimeError("voice_runtime_adapter_not_verified")
        token = token.strip()
        if token and not TOKEN_RE.fullmatch(token):
            raise ValueError("invalid_huggingface_token")
        _assert_confined_path(self.root, self.jobs_dir, directory=True)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        running_count = 0
        reserved_download_bytes = 0
        for path in self.jobs_dir.glob("*.json"):
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            existing_status = existing.get("status")
            if existing_status not in {"running", "preparing"}:
                continue
            if existing_status == "running":
                pid = int(existing.get("pid") or 0)
                alive = _managed_download_alive(existing)
            else:
                pid = int(existing.get("prepare_pid") or 0)
                alive = _process_alive(pid)
            if alive:
                if existing_status == "running":
                    running_count += 1
                    try:
                        planned = max(0, int(existing.get("total_bytes") or 0))
                        downloaded = max(0, int(existing.get("downloaded_bytes") or 0))
                        reserved_download_bytes += max(0, planned - min(planned, downloaded))
                    except (TypeError, ValueError, OverflowError):
                        # Corrupt progress must not release a disk reservation.
                        reserved_download_bytes += MAX_DOWNLOAD_BYTES
                if existing.get("category") == category and existing.get("model_id") == model_id:
                    return {**existing, "already_running": True}
            elif existing_status == "running":
                existing, _ = _update_job_state(path, {
                    "status": "interrupted", "error": "process_ended_unexpectedly",
                    "stage": "interrupted", "progress_indeterminate": False,
                    "updated_at": _now(),
                }, expected_status="running")
            else:
                existing, _ = _update_job_state(path, {
                    "status": "downloaded_unprepared", "stage": "unprepared",
                    "stage_label": "Preparação interrompida",
                    "stage_message": "A preparação foi encerrada sem concluir a ativação. Os arquivos baixados foram preservados.",
                    "preparation_reason": "voice_prepare_process_ended",
                    "activated": False, "progress_indeterminate": False,
                    "updated_at": _now(),
                }, expected_status="preparing")
        if running_count >= MAX_CONCURRENT_DOWNLOADS:
            raise RuntimeError("media_download_concurrency_limit")

        category_folder = _category_folder(category)
        registry = self.root / "Models" / "Registry" / category_folder / (model_id + ".json")
        target = self.root / "Models" / "Downloads" / category_folder / model_id
        _assert_confined_path(self.root, registry.parent, directory=True)
        _assert_confined_path(self.root, registry)
        _assert_confined_path(self.root, target, directory=True)
        for cache_path in (
            self.root / "Caches" / "HuggingFace",
            self.root / "Caches" / "HuggingFace" / "hub",
            self.root / "Caches" / "HuggingFace" / "xet",
        ):
            _assert_confined_path(self.root, cache_path, directory=True)
        if registry.is_file() and target.is_dir():
            try:
                current = json.loads(registry.read_text(encoding="utf-8"))
                existing_plan = current.get("download_plan") or []
                receipt_status = current.get("status") in {"downloaded", "downloaded_unprepared", "ready"}
                if receipt_status and _download_plan_complete(target, existing_plan):
                    verified_bytes = sum(
                        int(item.get("size_bytes") or 0)
                        for source in existing_plan for item in (source.get("files") or [])
                    )
                    return {
                        "already_downloaded": True, "status": "downloaded",
                        "downloaded_bytes": verified_bytes, "total_bytes": verified_bytes,
                        "verification": "manifest_files_and_sizes",
                        "target": str(target), "model": definition["name"],
                    }
                # Older receipts did not persist per-file manifest sizes. Preserve
                # those previously completed installs without pretending we can
                # validate their exact transfer total.
                has_file_manifest = any(
                    bool(source.get("files")) for source in existing_plan if isinstance(source, dict)
                )
                if receipt_status and not has_file_manifest:
                    legacy_bytes, legacy_files = _directory_bytes(target)
                    if legacy_files:
                        return {
                            "already_downloaded": True, "status": "downloaded",
                            "downloaded_bytes": legacy_bytes, "total_bytes": 0,
                            "verification": "legacy_completion_receipt",
                            "target": str(target), "model": definition["name"],
                        }
            except (OSError, ValueError):
                pass

        if not self.python.is_file() or not self.worker.is_file():
            raise RuntimeError("media_downloader_not_installed")

        configured_sources = definition.get("sources")
        if configured_sources is None:
            configured_sources = [{
                "repo_id": definition["repo_id"],
                "allow_patterns": definition.get("allow_patterns", []),
                "target_subdir": "",
            }]
        if not isinstance(configured_sources, list) or not configured_sources:
            raise RuntimeError("media_model_download_plan_invalid")
        download_plan: list[dict[str, Any]] = []
        total_bytes = 0
        total_files = 0
        for source in configured_sources:
            if not isinstance(source, dict):
                raise RuntimeError("media_model_download_plan_invalid")
            source_repo = source.get("repo_id")
            patterns = source.get("allow_patterns", [])
            subdir = source.get("target_subdir", "")
            if not isinstance(source_repo, str) or not re.fullmatch(
                r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", source_repo
            ):
                raise RuntimeError("media_model_download_plan_invalid")
            if not isinstance(patterns, list) or any(
                not isinstance(pattern, str) or not pattern or pattern.startswith("/")
                or ".." in Path(pattern).parts for pattern in patterns
            ):
                raise RuntimeError("media_model_download_plan_invalid")
            if not isinstance(subdir, str):
                raise RuntimeError("media_model_download_plan_invalid")
            subpath = Path(subdir) if subdir else Path()
            if subpath.is_absolute() or any(part in {"", ".", ".."} for part in subpath.parts if subdir):
                raise RuntimeError("media_model_download_plan_invalid")
            info = self._inspect(source_repo, token or None, patterns or None)
            source_bytes = int(info["total_bytes"])
            if source_bytes <= 0:
                raise RuntimeError("media_model_size_out_of_policy")
            total_bytes += source_bytes
            total_files += int(info.get("file_count") or 0)
            download_plan.append({
                "repo_id": source_repo,
                "revision": info["revision"],
                "allow_patterns": patterns,
                "target_subdir": subdir,
                "file_count": int(info.get("file_count") or 0),
                "total_bytes": source_bytes,
                "files": info.get("files") or [],
            })
        if total_bytes <= 0 or total_bytes > MAX_DOWNLOAD_BYTES:
            raise RuntimeError("media_model_size_out_of_policy")
        free_bytes = shutil.disk_usage(self.root).free
        required_bytes = total_bytes + reserved_download_bytes + DISK_RESERVE_BYTES
        if free_bytes < required_bytes:
            raise OSError("insufficient_disk_space")

        job_id = uuid.uuid4().hex
        state_path = self._state_path(job_id)
        log_path = self.jobs_dir / (job_id + ".log")
        _assert_confined_path(self.root, target, directory=True)
        _assert_confined_path(self.root, state_path)
        _assert_confined_path(self.root, log_path)
        target.mkdir(parents=True, exist_ok=True)
        initial = {
            "job_id": job_id, "category": category, "model_id": model_id,
            "model": definition["name"], "repo_id": definition["repo_id"],
            "revision": download_plan[0]["revision"], "download_plan": download_plan,
            "status": "running", "stage": "download",
            "stage_label": "Aguardando transferência", "pid": 0,
            "process_group_id": 0, "process_session_id": 0,
            "total_bytes": total_bytes, "total_files": total_files,
            "downloaded_bytes": 0, "download_progress": 0.0,
            "progress": 0.0, "progress_indeterminate": True,
            "files": 0, "progress_schema_version": 2,
            "target": str(target), "license": definition["license"],
            "note": definition["note"], "started_at": _now(), "updated_at": _now(),
        }
        _write_json(state_path, initial)
        log_handle = open(log_path, "ab", buffering=0)
        try:
            process = subprocess.Popen(
                [str(self.python), str(self.worker), "--download",
                 "--repo", download_plan[0]["repo_id"], "--revision", str(download_plan[0]["revision"]),
                 "--destination", str(target), "--state", str(state_path)],
                cwd=str(self.agent_dir), env=self._worker_env(token or None),
                stdin=subprocess.DEVNULL, stdout=log_handle, stderr=subprocess.STDOUT,
                start_new_session=True, close_fds=True,
            )
        except OSError:
            initial["status"] = "failed"
            initial["error"] = "media_download_start_failed"
            initial["updated_at"] = _now()
            _write_json(state_path, initial)
            raise RuntimeError("media_download_start_failed") from None
        finally:
            log_handle.close()
        # The worker can publish progress before Popen returns. Merge PID metadata
        # under the per-job interprocess lock so neither side can erase the other's fields.
        current_state, _ = _update_job_state(state_path, {
            "pid": process.pid,
            # start_new_session=True makes the worker PID both process-group and session ID.
            "process_group_id": process.pid,
            "process_session_id": process.pid,
            "updated_at": _now(),
        })
        if callable(getattr(process, "wait", None)):
            threading.Thread(
                target=_watch_download_process,
                args=(process, state_path),
                name="ialocal-download-watch-" + job_id[:8],
                daemon=True,
            ).start()
        return {**current_state, "available_bytes": free_bytes, "already_running": False}

    def start(self, category: str, model_id: str, token: str = "") -> dict[str, Any]:
        # The in-process lock protects request threads; flock also protects
        # overlapping Agent instances that share this AI root during updates.
        with _START_LOCK:
            with self._manager_lock():
                return self._start_unlocked(category, model_id, token)

    def status(self, job_id: str, *, advance_prepare: bool = True) -> dict[str, Any]:
        path = self._state_path(job_id)
        if not path.is_file():
            raise FileNotFoundError("media_download_not_found")
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise RuntimeError("media_download_state_corrupt") from None
        if state.get("status") in {"completed", "ready", "downloaded_unprepared", "downloaded"}:
            category_folder = _category_folder(str(state.get("category") or ""))
            model_id = str(state.get("model_id") or "")
            target = Path(str(state.get("target") or self.root / "Models" / "Downloads" / category_folder / model_id))
            registry = self.root / "Models" / "Registry" / category_folder / (model_id + ".json")
            try:
                _assert_confined_path(self.root, target, directory=True)
                _assert_confined_path(self.root, registry.parent, directory=True)
                _assert_confined_path(self.root, registry)
            except RuntimeError:
                state.update({
                    "status": "failed", "stage": "verification_failed",
                    "stage_label": "Armazenamento não seguro",
                    "error": "media_download_storage_unsafe",
                    "activated": False, "progress_indeterminate": False, "updated_at": _now(),
                })
                _write_json(path, state)
                return state

            receipt: dict[str, Any] = {}
            if registry.is_file() and not registry.is_symlink():
                try:
                    value = json.loads(registry.read_text(encoding="utf-8"))
                    if isinstance(value, dict):
                        receipt = value
                except (OSError, ValueError):
                    receipt = {}
            plan = state.get("download_plan") or receipt.get("download_plan") or []
            target_exists = target.is_dir() and not target.is_symlink()
            if plan:
                complete = target_exists and _download_plan_complete(target, plan)
                has_files = _directory_has_regular_file(target) if target_exists else False
                integrity = "complete" if complete else ("incomplete" if has_files else "missing")
            else:
                integrity = "complete" if target_exists and _directory_has_regular_file(target) else "missing"

            if integrity == "missing":
                state.update({
                    "status": "uninstalled", "stage": "uninstalled",
                    "stage_label": "Modelo desinstalado",
                    "error": "managed_model_files_missing",
                    "activated": False, "progress_indeterminate": False, "updated_at": _now(),
                })
                if receipt:
                    receipt.update({
                        "status": "uninstalled", "activated": False,
                        "uninstalled_at": state["updated_at"],
                        "uninstall_reason": "managed_model_files_missing",
                    })
                    _write_json(registry, receipt)
                _write_json(path, state)
                return state
            if integrity == "incomplete":
                state.update({
                    "status": "failed", "stage": "verification_failed",
                    "stage_label": "Arquivos do modelo incompletos",
                    "error": "media_download_artifacts_incomplete",
                    "activated": False, "progress_indeterminate": False, "updated_at": _now(),
                })
                if receipt:
                    receipt.update({
                        "status": "failed", "activated": False,
                        "verification_error": "media_download_artifacts_incomplete",
                    })
                    _write_json(registry, receipt)
                _write_json(path, state)
                return state
        if state.get("status") == "running":
            pid = int(state.get("pid") or 0)
            if pid and not _managed_download_alive(state):
                state, _ = _update_job_state(path, {
                    "status": "interrupted", "error": "process_ended_unexpectedly",
                    "stage": "interrupted", "stage_label": "Download interrompido",
                    "progress_indeterminate": False, "updated_at": _now(),
                }, expected_status="running")
            else:
                # Progress is written by the transfer worker. Never rescan a multi-GB
                # model directory on every status poll just to redraw the UI.
                state.setdefault("progress_indeterminate", True)
                state.setdefault("stage", "download")
                state.setdefault("stage_label", "Baixando modelo")
        if state.get("status") == "preparing":
            pid = int(state.get("prepare_pid") or 0)
            if pid and not _process_alive(pid):
                state, _ = _update_job_state(path, {
                    "status": "downloaded_unprepared",
                    "stage": "unprepared",
                    "stage_label": "Preparação interrompida",
                    "preparation_reason": "voice_prepare_process_ended",
                    "stage_message": "O processo de preparação foi encerrado sem recibo de ativação. O download original foi preservado.",
                    "activated": False,
                    "updated_at": _now(),
                }, expected_status="preparing")
        if state.get("status") == "completed":
            category_folder = _category_folder(str(state.get("category") or ""))
            registry = self.root / "Models" / "Registry" / category_folder / (state["model_id"] + ".json")
            if not registry.is_file():
                receipt = {
                    "schema_version": 1, "status": "downloaded",
                    "category": state["category"], "model_id": state["model_id"],
                    "name": state["model"], "repo_id": state["repo_id"],
                    "revision": state["revision"], "license": state["license"],
                    "path": state["target"], "downloaded_at": state.get("completed_at") or _now(),
                    "download_plan": state.get("download_plan") or [],
                    "verified_by": "huggingface_hub.snapshot_download",
                    "activated": False,
                }
                _write_json(registry, receipt)
            if state.get("category") == "tts" and advance_prepare:
                from voice_install_manager import VoiceInstallManager
                installer = VoiceInstallManager(self.root, self.agent_dir, MEDIA_MODELS["tts"])
                state = installer.start_prepare(path)
        return state

    def list(self) -> dict[str, Any]:
        """Return active work, models needing attention, and one recent record per model."""
        jobs: list[dict[str, Any]] = []
        attention: list[dict[str, Any]] = []
        history: list[dict[str, Any]] = []
        latest_by_model: dict[tuple[str, str], dict[str, Any]] = {}
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        paths = sorted(
            self.jobs_dir.glob("*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )[:100]
        def lifecycle_priority(state: dict[str, Any]) -> int:
            status = state.get("status")
            if status in {"running", "preparing"}:
                return 3
            if status == "downloaded_unprepared":
                return 2
            return 1

        for path in paths:
            job_id = path.stem
            if not JOB_ID_RE.fullmatch(job_id):
                continue
            try:
                state = self.status(job_id, advance_prepare=False)
            except (OSError, ValueError, RuntimeError):
                continue
            key = (str(state.get("category") or ""), str(state.get("model_id") or job_id))
            existing = latest_by_model.get(key)
            # An active process always wins over a newer stale terminal record.
            # Within the same lifecycle class, paths are already newest-first.
            if existing is None or lifecycle_priority(state) > lifecycle_priority(existing):
                latest_by_model[key] = state

        for state in latest_by_model.values():
            status = state.get("status")
            if status in {"running", "preparing"}:
                jobs.append(state)
            elif status == "downloaded_unprepared":
                attention.append(state)
            elif status in {"completed", "ready", "failed", "interrupted", "cancelled", "downloaded", "uninstalled"}:
                history.append(state)

        sort_recent = lambda items: items.sort(
            key=lambda item: str(item.get("updated_at") or item.get("started_at") or ""),
            reverse=True,
        )
        sort_recent(jobs)
        sort_recent(attention)
        sort_recent(history)
        return {
            "jobs": jobs[:MAX_CONCURRENT_DOWNLOADS + 2],
            "attention": attention[:8],
            "history": history[:12],
        }

    def clear_history(self) -> dict[str, int]:
        """Remove terminal attempt metadata/logs, never model data or receipts."""
        deleted = 0
        removed_logs = 0
        preserved_active = 0
        preserved_attention = 0
        skipped = 0
        with _START_LOCK:
            with self._manager_lock():
                _assert_confined_path(self.root, self.jobs_dir, directory=True)
                self.jobs_dir.mkdir(parents=True, exist_ok=True)
                for path in self.jobs_dir.iterdir():
                    if path.suffix != ".json" or path.is_symlink() or not JOB_ID_RE.fullmatch(path.stem):
                        continue
                    try:
                        if not stat.S_ISREG(path.lstat().st_mode):
                            skipped += 1
                            continue
                        state = self.status(path.stem, advance_prepare=False)
                    except (OSError, ValueError, RuntimeError):
                        skipped += 1
                        continue
                    status = state.get("status")
                    if status in {"running", "preparing"}:
                        preserved_active += 1
                        continue
                    # Downloaded-but-unprepared jobs carry a pending user action.
                    if status == "downloaded_unprepared":
                        preserved_attention += 1
                        continue
                    if status not in {"completed", "ready", "failed", "interrupted", "cancelled", "downloaded", "uninstalled"}:
                        skipped += 1
                        continue
                    try:
                        path.unlink()
                        deleted += 1
                    except FileNotFoundError:
                        continue
                    except OSError:
                        skipped += 1
                        continue
                    log_path = self.jobs_dir / (path.stem + ".log")
                    try:
                        log_info = log_path.lstat()
                        if stat.S_ISREG(log_info.st_mode) and not stat.S_ISLNK(log_info.st_mode):
                            log_path.unlink()
                            removed_logs += 1
                    except FileNotFoundError:
                        pass
                    except OSError:
                        skipped += 1
        return {
            "deleted": deleted,
            "removed_logs": removed_logs,
            "preserved_active": preserved_active,
            "preserved_attention": preserved_attention,
            "skipped": skipped,
        }

    def cancel(self, job_id: str) -> dict[str, Any]:
        path = self._state_path(job_id)
        if not path.is_file():
            raise FileNotFoundError("media_download_not_found")
        state = json.loads(path.read_text(encoding="utf-8"))
        status = state.get("status")
        if status == "preparing":
            pid = int(state.get("prepare_pid") or 0)
            _terminate_process_group(pid)
            # The worker may have completed immediately before SIGTERM arrived.
            state = json.loads(path.read_text(encoding="utf-8"))
            if state.get("status") != "preparing":
                return state
            state.update({
                "status": "downloaded_unprepared", "stage": "unprepared",
                "stage_label": "Preparação cancelada", "stage_message": "A preparação foi encerrada. Os pesos originais foram preservados.",
                "preparation_reason": "cancelled_by_user", "activated": False, "updated_at": _now(),
            })
            _write_json(path, state)
            return state
        if status != "running":
            return state
        pid = int(state.get("pid") or 0)
        process_group_id = int(state.get("process_group_id") or pid)
        _terminate_process_group(process_group_id)
        # Do not overwrite a completion record if the worker won the cancellation race.
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("status") != "running":
            return state
        state["status"] = "cancelled"
        state["error"] = "cancelled_by_user"
        state["updated_at"] = _now()
        _write_json(path, state)
        return state


def _inspect_repo(
    repo_id: str, token: str | None, allow_patterns: list[str] | None = None
) -> dict[str, Any]:
    """Inspect immutable HF metadata, retaining source digests per snapshot file."""
    try:
        from huggingface_hub import HfApi, get_hf_file_metadata, hf_hub_url
        info = HfApi(token=token).model_info(repo_id, files_metadata=True)
        siblings = list(info.siblings or [])
        if allow_patterns:
            siblings = [
                item for item in siblings
                if any(fnmatch.fnmatchcase(str(getattr(item, "rfilename", "")), pattern)
                       for pattern in allow_patterns)
            ]
        total = 0
        unknown = 0
        selected_files: list[dict[str, Any]] = []
        for item in siblings:
            lfs = getattr(item, "lfs", None)
            lfs_oid = lfs.get("oid") if isinstance(lfs, dict) else getattr(lfs, "oid", None)
            lfs_size = lfs.get("size") if isinstance(lfs, dict) else getattr(lfs, "size", None)
            size = getattr(item, "size", None)
            if size is None:
                size = lfs_size
            filename = str(getattr(item, "rfilename", ""))
            relative = Path(filename)
            safe_name = (
                bool(filename) and not filename.startswith(("/", "\\"))
                and "\\" not in filename and not relative.is_absolute()
                and all(part not in {"", ".", ".."} for part in relative.parts)
            )
            source_sha256 = None
            if isinstance(lfs_oid, str):
                candidate = lfs_oid.removeprefix("sha256:").lower()
                if re.fullmatch(r"[0-9a-f]{64}", candidate):
                    source_sha256 = candidate
            blob_id = getattr(item, "blob_id", None)
            if not isinstance(blob_id, str):
                blob_id = getattr(item, "blobId", None)
            source_git_blob_sha1 = (
                blob_id.lower()
                if isinstance(blob_id, str) and re.fullmatch(r"[0-9a-fA-F]{40}", blob_id)
                else None
            )
            suffix = relative.suffix.lower()
            git_sha1_allowed = (
                bool(source_git_blob_sha1)
                and isinstance(size, int) and not isinstance(size, bool)
                and size < artifact_integrity.LARGE_ARTIFACT_THRESHOLD
                and suffix not in artifact_integrity.WEIGHT_SUFFIXES
            )
            has_source_digest = bool(source_sha256 or git_sha1_allowed)
            # Xet-backed files may omit the lfs field from RepoSibling even though
            # the Hub still exposes the authoritative Git-LFS SHA-256 through the
            # version-pinned file HEAD metadata. Resolve only files that do not
            # already have a supported digest; never accept size-only validation.
            if safe_name and not has_source_digest:
                file_url = hf_hub_url(
                    repo_id=repo_id, filename=filename, repo_type="model",
                    revision=str(info.sha),
                )
                remote = get_hf_file_metadata(file_url, token=token)
                remote_size = getattr(remote, "size", None)
                remote_etag = getattr(remote, "etag", None)
                remote_commit = getattr(remote, "commit_hash", None)
                if remote_commit and str(remote_commit) != str(info.sha):
                    raise RuntimeError("huggingface_metadata_revision_mismatch")
                if isinstance(remote_size, int) and not isinstance(remote_size, bool) and remote_size > 0:
                    size = remote_size
                if isinstance(remote_etag, str):
                    normalized_etag = remote_etag.strip().strip('"')
                    if re.fullmatch(r"[0-9a-fA-F]{64}", normalized_etag):
                        source_sha256 = normalized_etag.lower()
                    elif (
                        re.fullmatch(r"[0-9a-fA-F]{40}", normalized_etag)
                        and isinstance(size, int) and not isinstance(size, bool)
                        and size < artifact_integrity.LARGE_ARTIFACT_THRESHOLD
                        and suffix not in artifact_integrity.WEIGHT_SUFFIXES
                    ):
                        source_git_blob_sha1 = normalized_etag.lower()
                        git_sha1_allowed = True
                has_source_digest = bool(source_sha256 or git_sha1_allowed)
            if (isinstance(size, int) and not isinstance(size, bool) and size > 0
                    and safe_name and has_source_digest):
                total += size
                selected_files.append({
                    "path": filename,
                    "size_bytes": size,
                    "source_sha256": source_sha256,
                    "source_git_blob_sha1": source_git_blob_sha1,
                })
            else:
                unknown += 1
        if not siblings or total <= 0 or unknown or len(selected_files) != len(siblings):
            missing_count = max(0, len(siblings) - len(selected_files))
            return {
                "ok": False,
                "error": "huggingface_metadata_incomplete",
                "diagnostic": (
                    "source integrity metadata incomplete: "
                    + str(missing_count) + " of " + str(len(siblings))
                    + " selected files lack a supported size/digest"
                )[:400],
            }
        return {
            "ok": True, "revision": str(info.sha), "total_bytes": total,
            "file_count": len(siblings), "files": selected_files,
            "selected_files": [item["path"] for item in selected_files],
            "source_integrity": "per_file_lfs_sha256_or_git_blob_sha1",
        }
    except Exception as exc:
        name = type(exc).__name__
        message = re.sub(r"hf_[A-Za-z0-9]{10,}", "[redacted]", str(exc))
        message = re.sub(r"(?i)(token|authorization|password|secret)(\s*[=:]\s*)[^\s,;]+", r"\1\2[redacted]", message)
        message = re.sub(r"https?://[^\s]+", lambda match: match.group(0).split("?", 1)[0] + ("?[redacted]" if "?" in match.group(0) else ""), message)
        diagnostic = (name + (": " + message if message else ""))[:400]
        status_code = getattr(exc, "response", None)
        status_code = getattr(status_code, "status_code", None) or getattr(exc, "status_code", None)
        if name == "RepositoryNotFoundError" or status_code == 404:
            error = "huggingface_repo_not_found"
        elif name == "GatedRepoError" or status_code in {401, 403}:
            error = "huggingface_auth_required"
        elif name in {
            "ConnectError", "ConnectTimeout", "ConnectionError", "Timeout",
            "ReadTimeout", "WriteTimeout", "RemoteProtocolError",
            "LocalEntryNotFoundError", "ProxyError", "SSLError",
        }:
            error = "huggingface_connection_failed"
        elif name in {"ImportError", "ModuleNotFoundError"}:
            error = "media_downloader_dependency_missing"
        else:
            error = "huggingface_inspection_failed"
        return {"ok": False, "error": error, "diagnostic": diagnostic}

def _worker_download(repo_id: str, revision: str, destination: Path, state_path: Path) -> int:
    try:
        from huggingface_hub import snapshot_download
        try:
            from tqdm.auto import tqdm
        except ImportError:
            # Unit-test and constrained environments can still use the worker
            # contract; production MediaDownloader installs tqdm with HF Hub.
            class tqdm:
                def __init__(self, *args: Any, **kwargs: Any):
                    self.n = int(kwargs.get("initial") or 0)
                def update(self, amount: float = 1) -> bool:
                    self.n += amount
                    return True
                def close(self) -> None:
                    return None

        token = os.environ.get("HF_TOKEN") or None
        state = json.loads(state_path.read_text(encoding="utf-8"))
        # The worker rechecks managed paths after process start; a symlink introduced
        # between preflight and launch must not redirect writes outside AI storage.
        storage_root = Path(str(state.get("storage_root") or destination.parent)).resolve()
        _assert_confined_path(storage_root, destination, directory=True)
        plan = state.get("download_plan")
        if not isinstance(plan, list) or not plan:
            plan = [{
                "repo_id": repo_id, "revision": revision,
                "allow_patterns": [], "target_subdir": "",
                "total_bytes": int(state.get("total_bytes") or 0),
            }]

        total_bytes = max(0, int(state.get("total_bytes") or sum(
            int(source.get("total_bytes") or 0) for source in plan if isinstance(source, dict)
        )))
        completed_base = 0
        last_write = 0.0
        last_bytes = 0
        state_lock = threading.Lock()
        source_verifications: list[dict[str, Any]] = []

        def persist_progress(source_index: int, source_count: int, source_repo: str,
                             source_total: int, transfer_bytes: int, written_bytes: int,
                             *, force: bool = False) -> None:
            nonlocal last_write, last_bytes, completed_base
            current = min(source_total, max(transfer_bytes, written_bytes))
            aggregate = min(total_bytes, completed_base + current) if total_bytes else 0
            percent = min(99.9, aggregate / total_bytes * 100) if total_bytes else 0.0
            now = time.monotonic()
            with state_lock:
                if not force and now - last_write < 0.35 and aggregate - last_bytes < 1024 * 1024:
                    return
                try:
                    _, updated = _update_job_state(state_path, {
                        "stage": "download",
                        "stage_label": "Baixando modelo",
                        "stage_progress": round(percent, 1),
                        "download_progress": round(percent, 1),
                        "progress": round(percent, 1),
                        "downloaded_bytes": aggregate,
                        "progress_indeterminate": False,
                        "progress_schema_version": 2,
                        "stage_message": f"Arquivo(s) do repositório {source_index}/{source_count}: {source_repo}",
                        "updated_at": _now(),
                    }, expected_status="running")
                except (OSError, RuntimeError):
                    return
                if not updated:
                    return
                last_write = now
                last_bytes = aggregate

        for index, source in enumerate(plan, 1):
            if not isinstance(source, dict):
                raise ValueError("invalid_media_model_download_plan")
            source_repo = str(source.get("repo_id") or "")
            source_revision = str(source.get("revision") or "")
            subdir = str(source.get("target_subdir") or "")
            patterns = source.get("allow_patterns") or []
            relative = Path(subdir) if subdir else Path()
            if (not source_repo or not source_revision or relative.is_absolute()
                    or any(part in {"", ".", ".."} for part in relative.parts if subdir)
                    or not isinstance(patterns, list)):
                raise ValueError("invalid_media_model_download_plan")

            local_dir = destination / relative
            _assert_confined_path(destination, local_dir, directory=True)
            _assert_confined_path(destination, local_dir / ".cache" / "huggingface", directory=True)
            for planned_file in source.get("files", []):
                if not isinstance(planned_file, dict):
                    raise RuntimeError("invalid_media_model_download_plan")
                relative_file = Path(str(planned_file.get("path") or ""))
                if (not str(planned_file.get("path") or "") or relative_file.is_absolute()
                        or "\\" in str(planned_file.get("path") or "")
                        or any(part in {"", ".", ".."} for part in relative_file.parts)):
                    raise RuntimeError("invalid_media_model_download_plan")
                _assert_confined_path(destination, local_dir / relative_file)
            local_dir.mkdir(parents=True, exist_ok=True)
            source_total = max(
                0,
                int(source.get("total_bytes") or sum(
                    int(item.get("size_bytes") or 0)
                    for item in source.get("files", []) if isinstance(item, dict)
                )),
            )
            progress_values = {"transfer": 0, "written": 0}
            progress_lock = threading.Lock()

            def on_progress(kind: str, amount: int) -> None:
                with progress_lock:
                    progress_values[kind] = max(progress_values[kind], max(0, amount))
                    transfer = progress_values["transfer"]
                    written = progress_values["written"]
                if source_total:
                    persist_progress(index, len(plan), source_repo, source_total, transfer, written)

            class DownloadProgressTqdm(tqdm):
                """Bridge Hugging Face transfer and reconstruction bars into durable job state."""

                def __init__(self, *args: Any, **kwargs: Any):
                    description = str(kwargs.get("desc") or "").lower()
                    unit = str(kwargs.get("unit") or "").upper()
                    self._ialocal_progress_kind = (
                        "transfer" if "download" in description or "transfer" in description
                        else "written" if "reconstruct" in description or unit == "B"
                        else ""
                    )
                    # Keep tqdm alive without writing terminal escape codes into the worker log.
                    kwargs["file"] = io.StringIO()
                    kwargs["disable"] = False
                    kwargs.setdefault("mininterval", 0.15)
                    kwargs.setdefault("miniters", 1)
                    super().__init__(*args, **kwargs)

                def update(self, n: float = 1) -> bool | None:
                    changed = super().update(n)
                    if self._ialocal_progress_kind and changed:
                        on_progress(self._ialocal_progress_kind, int(self.n))
                    return changed

            persist_progress(
                index, len(plan), source_repo, source_total, 0, 0, force=True
            )
            snapshot_download(
                repo_id=source_repo, repo_type="model", revision=source_revision,
                local_dir=str(local_dir), token=token, max_workers=HF_DOWNLOAD_WORKERS,
                allow_patterns=patterns or None, tqdm_class=DownloadProgressTqdm,
            )
            with progress_lock:
                transfer = progress_values["transfer"]
                written = progress_values["written"]
            # Close this source at its inspected total before advancing the
            # aggregate base to the next repository.
            persist_progress(
                index, len(plan), source_repo, source_total,
                source_total, source_total, force=True,
            )
            completed_base += source_total

        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("status") != "running":
            return 0
        has_exact_manifest = bool(plan) and all(
            isinstance(source, dict) and bool(source.get("files")) for source in plan
        )
        if not has_exact_manifest:
            raise RuntimeError("media_download_source_integrity_metadata_missing")
        source_files: list[dict[str, Any]] = []
        source_repositories: list[dict[str, str]] = []
        for source in plan:
            if not isinstance(source, dict):
                raise RuntimeError("invalid_media_model_download_plan")
            subdir = Path(str(source.get("target_subdir") or ""))
            if subdir.is_absolute() or any(part in {"", ".", ".."} for part in subdir.parts if str(source.get("target_subdir") or "")):
                raise RuntimeError("invalid_media_model_download_plan")
            for item in source.get("files") or []:
                if not isinstance(item, dict):
                    raise RuntimeError("invalid_media_model_download_plan")
                relative = Path(str(item.get("path") or ""))
                if (
                    not str(item.get("path") or "") or relative.is_absolute()
                    or "\\" in str(item.get("path") or "")
                    or any(part in {"", ".", ".."} for part in relative.parts)
                ):
                    raise RuntimeError("invalid_media_model_download_plan")
                root_relative = (subdir / relative).as_posix() if str(source.get("target_subdir") or "") else relative.as_posix()
                source_files.append({
                    "path": root_relative,
                    "size_bytes": item.get("size_bytes"),
                    "source_sha256": item.get("source_sha256"),
                    "source_git_blob_sha1": item.get("source_git_blob_sha1"),
                })
            source_repositories.append({
                "repo_id": str(source.get("repo_id") or ""),
                "revision": str(source.get("revision") or ""),
            })
        try:
            manifest = artifact_integrity.write_directory_manifest(
                destination,
                source_info={"provider": "huggingface", "repositories": source_repositories},
                source_files=source_files,
            )
        except artifact_integrity.IntegrityError as exc:
            raise RuntimeError("media_download_source_integrity_failed") from exc
        if manifest.get("source_integrity_verified") is not True:
            raise RuntimeError("media_download_source_integrity_failed")
        if not _download_plan_complete(destination, plan):
            raise RuntimeError("media_download_artifact_manifest_verification_failed")
        source_summary = manifest.get("source_verification") or {}
        source_verifications = [
            {
                "repo_id": item["repo_id"],
                "revision": item["revision"],
                "ok": True,
                "verified_files": int(source_summary.get("verified_files") or 0),
                "expected_files": int(source_summary.get("expected_files") or 0),
            }
            for item in source_repositories
        ]
        final_bytes = total_bytes or int(state.get("downloaded_bytes") or 0)
        _, completed = _update_job_state(state_path, {
            "status": "completed", "stage": "download_complete",
            "stage_label": "Download concluído",
            "stage_progress": 100.0, "download_progress": 100.0,
            "progress": 100.0, "downloaded_bytes": final_bytes,
            "progress_indeterminate": False, "progress_schema_version": 2,
            "path": str(destination), "completed_at": _now(), "updated_at": _now(),
            "integrity": {
                "local_integrity_verified": True,
                "source_integrity_verified": True,
                "verified_file_count": int(manifest.get("file_count") or 0),
                "source_repositories": source_verifications,
            },
        }, expected_status="running")
        # A concurrent cancellation owns the terminal state and must not be overwritten.
        return 0 if completed else 1
    except Exception as exc:
        try:
            name = type(exc).__name__
            error = (
                "media_download_artifacts_incomplete"
                if isinstance(exc, RuntimeError) and str(exc) == "media_download_artifacts_incomplete"
                else "media_download_source_integrity_failed"
                if isinstance(exc, RuntimeError) and str(exc) in {
                    "media_download_source_integrity_failed",
                    "media_download_source_integrity_metadata_missing",
                    "media_download_artifact_manifest_verification_failed",
                }
                else "media_download_storage_unsafe"
                if isinstance(exc, RuntimeError) and str(exc) == "media_download_storage_unsafe"
                else "huggingface_auth_required" if name in {
                    "GatedRepoError", "RepositoryNotFoundError", "HfHubHTTPError"
                } else "media_download_failed"
            )
            safe_message = re.sub(r"hf_[A-Za-z0-9]{10,}", "[redacted]", str(exc))[:500]
            # Cancellation owns the terminal transition; the status guard prevents
            # this exception path from replacing a confirmed cancellation.
            _update_job_state(state_path, {
                "status": "failed", "stage": "failed", "stage_label": "Download falhou",
                "error": error, "worker_error_type": name[:120],
                "worker_error_message": safe_message,
                "progress_indeterminate": False, "updated_at": _now(),
            }, expected_status="running")
        except Exception:
            pass
        return 1


def _worker_cli() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--inspect", action="store_true")
    group.add_argument("--download", action="store_true")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--revision", default="")
    parser.add_argument("--destination", default="")
    parser.add_argument("--state", default="")
    parser.add_argument("--allow-pattern", action="append", default=[])
    args = parser.parse_args()
    token = os.environ.get("HF_TOKEN") or None
    if args.inspect:
        result = _inspect_repo(args.repo, token, args.allow_pattern or None)
        print(json.dumps(result, separators=(",", ":")))
        return 0 if result.get("ok") else 1
    if not args.revision or not args.destination or not args.state:
        print(json.dumps({"ok": False, "error": "invalid_worker_arguments"}))
        return 2
    return _worker_download(args.repo, args.revision, Path(args.destination), Path(args.state))


if __name__ == "__main__":
    raise SystemExit(_worker_cli())
