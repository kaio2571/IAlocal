# SPDX-License-Identifier: GPL-2.0-only
"""Read-only HTTP routes for ComfyUI and stable-diffusion.cpp image services."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

ComfyUIRuntimeFactory = Callable[[Path], Any]
StableDiffusionCppRuntimeFactory = Callable[[Path], Any]
ImageGenerationManagerFactory = Callable[[], Any]
ImageModelBridgeFactory = Callable[[Path], Any]


def handle_get(
    request_handler: Any,
    route: str,
    *,
    ai_root: Path,
    comfyui_runtime_manager: ComfyUIRuntimeFactory,
    stable_diffusion_cpp_runtime_manager: StableDiffusionCppRuntimeFactory,
    image_generation_manager: ImageGenerationManagerFactory,
    image_model_bridge: ImageModelBridgeFactory,
) -> bool:
    """Handle image status, catalogs, history and binary view routes."""
    if route == "/v1/images/runtime":
        try:
            request_handler._json(
                200,
                comfyui_runtime_manager(ai_root).status(),
            )
        except Exception as exc:
            request_handler._json(
                503,
                {
                    "state": "error",
                    "available": False,
                    "can_start": False,
                    "reason": str(exc)[:160],
                },
            )
        return True

    if route == "/v1/images/sd-cpp/runtime":
        try:
            request_handler._json(
                200,
                stable_diffusion_cpp_runtime_manager(ai_root).status(),
            )
        except Exception as exc:
            request_handler._json(
                503,
                {
                    "backend": "stable-diffusion.cpp",
                    "available": False,
                    "state": "error",
                    "reason": str(exc)[:160],
                },
            )
        return True

    if route == "/v1/images/sd-cpp/models":
        try:
            request_handler._json(
                200,
                stable_diffusion_cpp_runtime_manager(ai_root).models(),
            )
        except RuntimeError as exc:
            request_handler._json(503, {"error": str(exc)[:160]})
        except Exception:
            request_handler._json(500, {"error": "sd_cpp_model_catalog_failed"})
        return True

    if route == "/v1/images/status":
        try:
            request_handler._json(
                200,
                image_generation_manager().status(),
            )
        except ValueError:
            request_handler._json(
                503,
                {"available": False, "error": "invalid_comfyui_url"},
            )
        return True

    if route == "/v1/images/models":
        try:
            request_handler._json(
                200,
                image_generation_manager().models(),
            )
        except ValueError:
            request_handler._json(503, {"error": "invalid_comfyui_url"})
        except RuntimeError as exc:
            request_handler._json(503, {"error": str(exc)})
        return True

    if route == "/v1/images/library":
        try:
            request_handler._json(
                200,
                image_model_bridge(ai_root).list_models(),
            )
        except Exception as exc:
            request_handler._json(
                500,
                {
                    "error": "image_model_library_failed",
                    "message": type(exc).__name__,
                },
            )
        return True

    if route.startswith("/v1/images/history/"):
        prompt_id = route.rsplit("/", 1)[-1]
        try:
            if prompt_id.startswith("sdcpp_"):
                result = stable_diffusion_cpp_runtime_manager(ai_root).history(prompt_id)
            else:
                result = image_generation_manager().history(prompt_id)
            request_handler._json(200, result)
        except ValueError:
            request_handler._json(400, {"error": "invalid_image_prompt_id"})
        except RuntimeError as exc:
            request_handler._json(503, {"error": str(exc)})
        return True

    if route == "/v1/images/view":
        try:
            query = parse_qs(
                urlparse(request_handler.path).query,
                keep_blank_values=True,
            )
            filename = query.get("filename", [""])[0]
            subfolder = query.get("subfolder", [""])[0]
            image_type = query.get("type", ["output"])[0]
            if subfolder == "sdcpp":
                body, content_type = stable_diffusion_cpp_runtime_manager(ai_root).view_image(
                    filename,
                    subfolder,
                    image_type,
                )
            else:
                body, content_type = image_generation_manager().view_image(
                    filename,
                    subfolder,
                    image_type,
                )
            request_handler._binary(200, body, content_type)
        except ValueError:
            request_handler._json(400, {"error": "invalid_image_reference"})
        except RuntimeError as exc:
            request_handler._json(503, {"error": str(exc)})
        return True

    return False
