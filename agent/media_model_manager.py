#!/usr/bin/env python3
"""Safe, allowlisted Hugging Face model downloads into the IAlocal AI workspace.

Downloads are staged under Models/Downloads/{TTS,Image}; a successful download
creates a metadata receipt under Models/Registry/{TTS,Image}. Nothing is loaded
or executed by this module.
"""
from __future__ import annotations

import argparse
import fnmatch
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

MAX_DOWNLOAD_BYTES = 100 * 1024**3
MAX_CONCURRENT_DOWNLOADS = 2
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
            "allow_patterns": [
                "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx",
                "pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json",
            ],
            "license": "Piper GPL-3.0; voz Cadu MIT",
            "source": "https://huggingface.co/rhasspy/piper-voices",
            "note": "Inclui somente a voz Cadu Medium pt_BR (.onnx + .json). O runtime Piper é um componente separado.",
        },
        "kokoro-82m": {
            "name": "Kokoro TTS · Q8 + pf_dora", "repo_id": "simonfxr/kokoro.cpp-GGUF",
            "allow_patterns": [
                "kokoro-82m-q8_0.gguf",
                "voices/kokoro-voice-pf_dora.gguf",
            ],
            "license": "Apache-2.0",
            "source": "https://huggingface.co/simonfxr/kokoro.cpp-GGUF",
            "note": "Inclui o modelo GGUF Q8_0 e a voz brasileira pf_dora. Requer o runtime kokoro.cpp, que não é instalado por este download.",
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


def _process_group_alive(pgid: int) -> bool:
    if pgid <= 0:
        return False
    if sys.platform.startswith("linux"):
        for stat_path in Path("/proc").glob("[0-9]*/stat"):
            try:
                fields = stat_path.read_text(encoding="ascii").rsplit(") ", 1)[1].split()
                if len(fields) > 2 and int(fields[2]) == pgid and fields[0] not in {"Z", "X"}:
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


class MediaDownloadManager:
    def __init__(self, root: Path, agent_dir: Path):
        self.root = Path(root).expanduser().resolve()
        self.agent_dir = Path(agent_dir).resolve()
        self.python = self.root / "Environments" / "MediaDownloader" / "bin" / "python"
        self.worker = self.agent_dir / "media_model_manager.py"
        self.jobs_dir = self.root / "Catalog" / "media-downloads"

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
            raise RuntimeError(error if error in {
                "huggingface_auth_required", "huggingface_repo_not_found",
                "huggingface_connection_failed", "huggingface_metadata_incomplete",
            } else "huggingface_inspection_failed")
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
        if not self.python.is_file() or not self.worker.is_file():
            raise RuntimeError("media_downloader_not_installed")

        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        running_count = 0
        for path in self.jobs_dir.glob("*.json"):
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if existing.get("status") != "running":
                continue
            pid = int(existing.get("pid") or 0)
            if _process_alive(pid):
                running_count += 1
                if existing.get("category") == category and existing.get("model_id") == model_id:
                    return {**existing, "already_running": True}
            else:
                existing["status"] = "interrupted"
                existing["error"] = "process_ended_unexpectedly"
                existing["updated_at"] = _now()
                _write_json(path, existing)
        if running_count >= MAX_CONCURRENT_DOWNLOADS:
            raise RuntimeError("media_download_concurrency_limit")

        category_folder = "TTS" if category == "tts" else "Image"
        registry = self.root / "Models" / "Registry" / category_folder / (model_id + ".json")
        target = self.root / "Models" / "Downloads" / category_folder / model_id
        if registry.is_file() and target.is_dir():
            try:
                current = json.loads(registry.read_text(encoding="utf-8"))
                size, files = _directory_bytes(target)
                if current.get("status") in {"downloaded", "downloaded_unprepared", "ready"} and files:
                    return {
                        "already_downloaded": True, "status": "downloaded",
                        "downloaded_bytes": size, "target": str(target),
                        "model": definition["name"],
                    }
            except (OSError, ValueError):
                pass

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
            })
        if total_bytes <= 0 or total_bytes > MAX_DOWNLOAD_BYTES:
            raise RuntimeError("media_model_size_out_of_policy")
        free_bytes = shutil.disk_usage(self.root).free
        required_bytes = total_bytes + DISK_RESERVE_BYTES
        if free_bytes < required_bytes:
            raise OSError("insufficient_disk_space")

        job_id = uuid.uuid4().hex
        state_path = self._state_path(job_id)
        log_path = self.jobs_dir / (job_id + ".log")
        target.mkdir(parents=True, exist_ok=True)
        initial = {
            "job_id": job_id, "category": category, "model_id": model_id,
            "model": definition["name"], "repo_id": definition["repo_id"],
            "revision": download_plan[0]["revision"], "download_plan": download_plan,
            "status": "running", "pid": 0,
            "total_bytes": total_bytes, "total_files": total_files,
            "downloaded_bytes": 0, "files": 0,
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
        initial["pid"] = process.pid
        initial["updated_at"] = _now()
        _write_json(state_path, initial)
        return {**initial, "available_bytes": free_bytes, "already_running": False}

    def start(self, category: str, model_id: str, token: str = "") -> dict[str, Any]:
        # The Agent serves requests on multiple threads; serialize preflight and
        # reservation so simultaneous requests cannot overcommit disk space.
        with _START_LOCK:
            return self._start_unlocked(category, model_id, token)

    def status(self, job_id: str) -> dict[str, Any]:
        path = self._state_path(job_id)
        if not path.is_file():
            raise FileNotFoundError("media_download_not_found")
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise RuntimeError("media_download_state_corrupt") from None
        if state.get("status") == "running":
            pid = int(state.get("pid") or 0)
            if pid and not _process_alive(pid):
                state["status"] = "interrupted"
                state["error"] = "process_ended_unexpectedly"
                state["updated_at"] = _now()
                _write_json(path, state)
            else:
                size, files = _directory_bytes(Path(state["target"]))
                state["downloaded_bytes"] = size
                state["files"] = files
                state["progress"] = min(99.9, (size / state["total_bytes"] * 100)) if state.get("total_bytes") else 0
                state["stage"] = "download"
                state["stage_label"] = "Baixando modelo"
                state["stage_progress"] = state["progress"]
                state["overall_progress"] = round(state["progress"] * 0.35, 1)
                state["progress_indeterminate"] = False
                state["updated_at"] = _now()
        if state.get("status") == "preparing":
            pid = int(state.get("prepare_pid") or 0)
            if pid and not _process_alive(pid):
                state.update({
                    "status": "downloaded_unprepared",
                    "stage": "unprepared",
                    "stage_label": "Preparação interrompida",
                    "preparation_reason": "voice_prepare_process_ended",
                    "stage_message": "O processo de preparação foi encerrado sem recibo de ativação. O download original foi preservado.",
                    "activated": False,
                    "updated_at": _now(),
                })
                _write_json(path, state)
        if state.get("status") == "completed":
            category_folder = "TTS" if state["category"] == "tts" else "Image"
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
            if state.get("category") == "tts":
                from voice_install_manager import VoiceInstallManager
                installer = VoiceInstallManager(self.root, self.agent_dir, MEDIA_MODELS["tts"])
                state = installer.start_prepare(path)
        return state

    def list(self) -> dict[str, Any]:
        jobs: list[dict[str, Any]] = []
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.jobs_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True)[:30]:
            job_id = path.stem
            if not JOB_ID_RE.fullmatch(job_id):
                continue
            try:
                jobs.append(self.status(job_id))
            except (OSError, ValueError, RuntimeError):
                continue
        return {"jobs": jobs}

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
        _terminate_process_group(pid)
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
    try:
        from huggingface_hub import HfApi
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
        for item in siblings:
            size = getattr(item, "size", None)
            if size is None:
                lfs = getattr(item, "lfs", None)
                size = lfs.get("size") if isinstance(lfs, dict) else getattr(lfs, "size", None)
            if isinstance(size, int) and size >= 0:
                total += size
            else:
                unknown += 1
        if not siblings or total <= 0 or unknown:
            return {"ok": False, "error": "huggingface_metadata_incomplete"}
        return {
            "ok": True, "revision": str(info.sha), "total_bytes": total,
            "file_count": len(siblings),
            "selected_files": [str(getattr(item, "rfilename", "")) for item in siblings],
        }
    except Exception as exc:
        name = type(exc).__name__
        if name in {"GatedRepoError", "RepositoryNotFoundError", "HfHubHTTPError"}:
            return {"ok": False, "error": "huggingface_auth_required" if name != "RepositoryNotFoundError" else "huggingface_repo_not_found"}
        if name in {"ConnectError", "ConnectionError", "Timeout", "LocalEntryNotFoundError"}:
            return {"ok": False, "error": "huggingface_connection_failed"}
        return {"ok": False, "error": "huggingface_inspection_failed"}


def _worker_download(repo_id: str, revision: str, destination: Path, state_path: Path) -> int:
    try:
        from huggingface_hub import snapshot_download
        token = os.environ.get("HF_TOKEN") or None
        state = json.loads(state_path.read_text(encoding="utf-8"))
        plan = state.get("download_plan")
        if not isinstance(plan, list) or not plan:
            plan = [{
                "repo_id": repo_id, "revision": revision,
                "allow_patterns": [], "target_subdir": "",
            }]
        for source in plan:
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
            local_dir.mkdir(parents=True, exist_ok=True)
            snapshot_download(
                repo_id=source_repo, repo_type="model", revision=source_revision,
                local_dir=str(local_dir), token=token, max_workers=HF_DOWNLOAD_WORKERS,
                allow_patterns=patterns or None,
            )
        state = json.loads(state_path.read_text(encoding="utf-8"))
        state.update({"status": "completed", "path": str(destination), "completed_at": _now(), "updated_at": _now()})
        _write_json(state_path, state)
        return 0
    except Exception as exc:
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            name = type(exc).__name__
            error = "huggingface_auth_required" if name in {"GatedRepoError", "RepositoryNotFoundError", "HfHubHTTPError"} else "media_download_failed"
            state.update({"status": "failed", "error": error, "updated_at": _now()})
            _write_json(state_path, state)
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
