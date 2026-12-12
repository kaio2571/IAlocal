import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stable_diffusion_cpp_runtime as runtime
import image_model_compatibility


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (768).to_bytes(4, "big") + (512).to_bytes(4, "big") + b"\x08\x06\x00\x00\x00" + b"fixture-image-data"
JOB_ID = "job_19ab_00000001"


class StableDiffusionCppRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.home = Path(self.temporary.name)
        self.ai_root = self.home / "AI"
        self.ai_root.mkdir()
        self.environ = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / ".config"),
            "XDG_DATA_HOME": str(self.home / ".local" / "share"),
            "IALOCAL_AI_ROOT": str(self.ai_root),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }
        self.manager = runtime.StableDiffusionCppRuntimeManager(
            ai_root=self.ai_root, environ=self.environ
        )

    def tearDown(self):
        self.temporary.cleanup()

    def discovery_prerequisites(self):
        return {
            "ready": True,
            "checks": [{"name": "vulkan-loader", "ok": True, "detail": "libvulkan"}],
            "missing": [],
            "arch_package_command": "sudo pacman -S --needed vulkan-headers vulkan-icd-loader shaderc spirv-headers spirv-tools",
        }

    def fake_systemctl(self, *args, **kwargs):
        return subprocess.CompletedProcess(args, 0, "", "")

    def create_binary(self, devices=("Vulkan0",)):
        self.manager.binary_path.parent.mkdir(parents=True, exist_ok=True)
        self.manager.binary_path.write_text("#!/bin/sh\n", encoding="utf-8")
        self.manager.binary_path.chmod(0o755)
        self.manager.build_dir.mkdir(parents=True, exist_ok=True)
        return devices

    def test_systemd_path_keeps_spaces_without_quotes_and_escapes_specifiers(self):
        path = "/mnt/AI Workspace/Models 100% Ready"
        self.assertEqual(runtime._systemd_path(path), "/mnt/AI Workspace/Models 100%% Ready")
        self.assertFalse(runtime._systemd_path(path).startswith('"'))
        with self.assertRaisesRegex(ValueError, "sd_cpp_invalid_service_path"):
            runtime._systemd_path("relative/path")
        with self.assertRaisesRegex(ValueError, "sd_cpp_invalid_service_path"):
            runtime._systemd_path("/mnt/AI/../escape")
        with self.assertRaisesRegex(ValueError, "sd_cpp_invalid_service_path"):
            runtime._systemd_path("/mnt/AI/bad\npath")

    @unittest.skipUnless(__import__("shutil").which("systemd-analyze"), "systemd-analyze unavailable")
    def test_generated_build_unit_passes_systemd_analyze_with_workspace_spaces(self):
        spaced_root = self.home / "AI Workspace"
        spaced_root.mkdir()
        manager = runtime.StableDiffusionCppRuntimeManager(
            ai_root=spaced_root,
            environ={**self.environ, "IALOCAL_AI_ROOT": str(spaced_root)},
        )

        def systemctl(*args, **kwargs):
            if args[:2] == ("is-active", "--quiet"):
                return subprocess.CompletedProcess(args, 3, "", "inactive")
            return self.fake_systemctl(*args, **kwargs)

        with mock.patch.object(manager, "build_prerequisites", return_value=self.discovery_prerequisites()), \
             mock.patch.object(manager, "_systemd_available", return_value=True), \
             mock.patch.object(manager, "_systemctl", side_effect=systemctl), \
             mock.patch.object(manager, "status", return_value={"build_status": "queued", "build_active": True}):
            manager.start_build()

        unit = manager.build_unit_path.read_text(encoding="utf-8")
        self.assertIn("WorkingDirectory=" + str(manager.executor_root), unit)
        self.assertNotIn('WorkingDirectory="', unit)
        self.assertIn('ReadWritePaths="' + str(manager.executor_root) + '"', unit)

        result = subprocess.run(
            ["systemd-analyze", "verify", str(manager.build_unit_path)],
            capture_output=True, text=True, check=False, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)

    def test_systemd_quote_escapes_user_paths_and_rejects_controls(self):
        value = 'path with space/"value"%/model'
        quoted = runtime._systemd_quote(value)
        self.assertTrue(quoted.startswith('"') and quoted.endswith('"'))
        self.assertIn("%%", quoted)
        self.assertIn('\\"', quoted)
        with self.assertRaisesRegex(ValueError, "sd_cpp_invalid_service_argument"):
            runtime._systemd_quote("bad\nvalue")

    def test_build_prerequisites_produces_arch_package_hint_without_installing(self):
        vulkan_summary = ("Vulkan summary metadata\n" * 24) + (
            "        deviceName         = AMD Radeon RX 5700 XT (RADV NAVI10)\n"
        )
        requested_output_limits = []

        def check_command(name, args, timeout=5.0, max_output_chars=240):
            if name == "vulkaninfo":
                requested_output_limits.append(max_output_chars)
                return True, vulkan_summary
            if name == "cmake":
                return True, "cmake version 3.30.0"
            return True, "ok"

        with mock.patch.object(self.manager, "_check_command", side_effect=check_command), \
             mock.patch.object(runtime.ctypes.util, "find_library", return_value="libvulkan.so"), \
             mock.patch.object(Path, "is_file", return_value=True):
            result = self.manager.build_prerequisites()
        self.assertTrue(result["ready"])
        self.assertEqual(result["vulkan_devices"], ["AMD Radeon RX 5700 XT (RADV NAVI10)"])
        self.assertEqual(requested_output_limits, [64 * 1024])
        self.assertIn("sudo pacman -S --needed", result["arch_package_command"])
        self.assertIn("vulkan-headers", result["arch_package_command"])
        self.assertIn("shaderc", result["arch_package_command"])
        self.assertNotIn("pip install", result["arch_package_command"])

    def test_check_command_can_retain_vulkan_summary_beyond_default_limit(self):
        summary = ("Vulkan instance metadata\n" * 24) + (
            "        deviceName         = AMD Radeon RX 5700 XT (RADV NAVI10)\n"
        )
        completed = subprocess.CompletedProcess(
            ["/usr/bin/vulkaninfo", "--summary"], 0, summary, ""
        )
        with mock.patch.object(runtime.shutil, "which", return_value="/usr/bin/vulkaninfo"):
            with mock.patch.object(runtime.subprocess, "run", return_value=completed):
                ok, output = self.manager._check_command(
                    "vulkaninfo", ["--summary"], max_output_chars=64 * 1024
                )
        self.assertTrue(ok)
        self.assertGreater(len(output), 240)
        self.assertEqual(len(output.splitlines()), 25)
        self.assertIn("AMD Radeon RX 5700 XT (RADV NAVI10)", output)

    def test_build_prerequisites_does_not_pass_gpu_when_vulkaninfo_fails(self):
        def check_command(name, args, timeout=5.0, max_output_chars=240):
            if name == "vulkaninfo":
                return False, "Vulkan loader could not enumerate a physical device"
            if name == "cmake":
                return True, "cmake version 3.30.0"
            return True, "ok"

        with mock.patch.object(self.manager, "_check_command", side_effect=check_command):
            with mock.patch.object(runtime.ctypes.util, "find_library", return_value="libvulkan.so"):
                with mock.patch.object(Path, "is_file", return_value=True):
                    result = self.manager.build_prerequisites()
        checks = {item["name"]: item["ok"] for item in result["checks"]}
        self.assertFalse(checks["vulkaninfo"])
        self.assertFalse(checks["vulkan-gpu"])
        self.assertIn("vulkaninfo", result["missing"])
        self.assertIn("vulkan-gpu", result["missing"])

    def test_build_prerequisites_rejects_software_vulkan_fallback(self):
        def check_command(name, args, timeout=5.0, max_output_chars=240):
            if name == "vulkaninfo":
                return True, "deviceName = llvmpipe (LLVM 18.1.8, 256 bits)"
            if name == "cmake":
                return True, "cmake version 3.30.0"
            return True, "ok"

        with mock.patch.object(self.manager, "_check_command", side_effect=check_command), \
             mock.patch.object(runtime.ctypes.util, "find_library", return_value="libvulkan.so"), \
             mock.patch.object(Path, "is_file", return_value=True):
            result = self.manager.build_prerequisites()
        self.assertFalse(result["ready"])
        self.assertIn("vulkan-gpu", result["missing"])

    def test_model_catalog_only_exposes_architecture_compatible_checkpoint_recipes(self):
        manager = self.manager
        root = manager.shared_model_root
        root_id = image_model_compatibility.model_root_id(root)

        def write_safe(relative_path, metadata, tensors=None):
            path = root / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            header = dict(tensors or {})
            header["__metadata__"] = metadata
            encoded = json.dumps(header, separators=(",", ":")).encode("utf-8")
            path.write_bytes(len(encoded).to_bytes(8, "little") + encoded)
            return {
                "id": relative_path, "root": root_id,
                "relative_path": relative_path, "name": path.name,
                "category": "checkpoints",
            }

        def write_gguf(relative_path, metadata):
            path = root / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = bytearray(b"GGUF")
            payload.extend((3).to_bytes(4, "little"))
            payload.extend((0).to_bytes(8, "little"))
            payload.extend(len(metadata).to_bytes(8, "little"))
            for key, value in metadata.items():
                key_bytes, value_bytes = key.encode(), str(value).encode()
                payload.extend(len(key_bytes).to_bytes(8, "little"))
                payload.extend(key_bytes)
                payload.extend((8).to_bytes(4, "little"))
                payload.extend(len(value_bytes).to_bytes(8, "little"))
                payload.extend(value_bytes)
            path.write_bytes(payload)
            return {
                "id": relative_path, "root": root_id, "relative_path": relative_path,
                "name": path.name, "category": "checkpoints",
            }

        files = [
            write_safe("checkpoints/realistic-vision-v6.safetensors", {"ss_base_model_version": "sd_v1"}),
            write_safe("checkpoints/sd-turbo.safetensors", {"ss_base_model_version": "sd_v1"}),
            write_safe("checkpoints/sd21-512.safetensors", {"ss_base_model_version": "sd_v2", "ss_resolution": "512"}),
            write_safe("checkpoints/sd21-768.safetensors", {"ss_base_model_version": "sd_v2", "ss_resolution": "768"}),
            write_safe("checkpoints/sdxl-base.safetensors", {"modelspec.architecture": "stable-diffusion-xl-v1-base"}),
            write_gguf("checkpoints/Chroma1-HD-Q4_K_S.gguf", {
                "general.architecture": "flux", "general.name": "Chroma1-HD Q4_K_S"
            }),
            {"id": "../escape.safetensors", "root": root_id, "relative_path": "../escape.safetensors",
             "name": "escape.safetensors", "category": "checkpoints"},
        ]
        recipes = {
            "recipes": [
                {"id": "sd1-checkpoint", "name": "SD 1.x", "slots": [
                    {"id": "model", "required": True}, {"id": "vae", "required": False},
                ]},
                {"id": "sd2-512-checkpoint", "name": "SD 2.1 512", "slots": [
                    {"id": "model", "required": True},
                ]},
                {"id": "sd2-768-checkpoint", "name": "SD 2.1 768", "slots": [
                    {"id": "model", "required": True},
                ]},
                {"id": "sd-turbo", "name": "SD Turbo", "slots": [
                    {"id": "model", "required": True}, {"id": "vae", "required": False},
                ]},
                {"id": "sdxl-checkpoint", "name": "SDXL", "slots": [
                    {"id": "model", "required": True}, {"id": "tae", "required": False},
                ]},
                {"id": "sdxl-turbo", "name": "SDXL Turbo", "slots": [
                    {"id": "model", "required": True},
                ]},
                {"id": "flux1-dev", "name": "FLUX", "slots": [
                    {"id": "diffusion_model", "required": True}, {"id": "clip_l", "required": True},
                ]},
            ],
            "errors": [],
        }
        with mock.patch.object(manager, "_json", side_effect=[recipes, {"files": files}, {"status": "empty"}]):
            result = manager.models()

        self.assertEqual(result["compatibility_schema_version"], 1)
        pairs = {(item["recipe"], item["name"]) for item in result["choices"]}
        self.assertEqual(pairs, {
            ("sd1-checkpoint", "realistic-vision-v6.safetensors"),
            ("sd-turbo", "sd-turbo.safetensors"),
            ("sd2-512-checkpoint", "sd21-512.safetensors"),
            ("sd2-768-checkpoint", "sd21-768.safetensors"),
            ("sdxl-checkpoint", "sdxl-base.safetensors"),
        })
        self.assertFalse(any("Chroma" in item["name"] for item in result["choices"]))
        self.assertFalse(any(
            item["recipe"] == "sdxl-checkpoint" and item["name"] == "realistic-vision-v6.safetensors"
            for item in result["choices"]
        ))
        self.assertFalse(any(
            item["recipe"] == "sd-turbo" and item["name"] == "realistic-vision-v6.safetensors"
            for item in result["choices"]
        ))
        self.assertEqual(result["unsupported_files_total"], 1)
        self.assertIn("FLUX/Chroma", result["unsupported_files"][0]["reason"])
        self.assertTrue(next(
            item for item in result["choices"] if item["recipe"] == "sd1-checkpoint"
        )["auto_recommended"])

    def test_generation_submits_native_async_request_with_curated_model(self):
        model = {
            "recipe": "sd1-checkpoint",
            "models": {"model": "checkpoints/sd15.safetensors"},
        }
        choice = {
            "recipe": "sd1-checkpoint",
            "model": model,
        }
        with mock.patch.object(self.manager, "models", return_value={"choices": [choice]}), \
             mock.patch.object(self.manager, "_json", return_value={"id": JOB_ID}) as post:
            result = self.manager.generate({
                "backend": "stable-diffusion.cpp",
                "model": model,
                "prompt": "a mountain lake",
                "width": 512,
                "height": 512,
                "steps": 18,
                "cfg": 6.5,
                "seed": 0,
            })
        self.assertEqual(result["backend"], "stable-diffusion.cpp")
        self.assertEqual(result["prompt_id"], "sdcpp_" + JOB_ID)
        self.assertEqual(result["status"], "queued")
        request = post.call_args.args[1]
        self.assertEqual(post.call_args.args[0], "/sdcpp/v1/img_gen")
        self.assertEqual(request["model"], model)
        self.assertEqual(request["seed"], -1)
        self.assertEqual(request["sample_params"]["sample_steps"], 18)
        self.assertEqual(request["sample_params"]["guidance"]["txt_cfg"], 6.5)
        self.assertEqual(request["output_format"], "png")

    def test_image_edit_submits_native_init_image_and_preserves_source_dimensions(self):
        model = {
            "recipe": "sd1-checkpoint",
            "models": {"model": "checkpoints/sd15.safetensors"},
        }
        choice = {"recipe": "sd1-checkpoint", "model": model}
        mask_png = (
            b"\\x89PNG\\r\\n\\x1a\\n"
            + b"\\x00\\x00\\x00\\rIHDR"
            + (768).to_bytes(4, "big")
            + (512).to_bytes(4, "big")
            + b"\\x08\\x06\\x00\\x00\\x00"
            + b"mask-fixture"
        )
        mask_url = "data:image/png;base64," + base64.b64encode(mask_png).decode("ascii")
        source = {
            "filename": "sdcpp_job_19ab_00000001_0.png",
            "subfolder": "sdcpp",
            "type": "output",
            "backend": "stable-diffusion.cpp",
        }
        with mock.patch.object(self.manager, "models", return_value={"choices": [choice]}), \
             mock.patch.object(self.manager, "view_image", return_value=(PNG, "image/png")) as load_source, \
             mock.patch.object(self.manager, "_json", return_value={"id": JOB_ID}) as post:
            result = self.manager.generate({
                "backend": "stable-diffusion.cpp",
                "model": model,
                "prompt": "add a small campfire while preserving the forest",
                "source_image": source,
                "edit_strength": 0.42,
                "mask_image": mask_url,
                "steps": 18,
                "cfg": 6.5,
                "seed": 0,
            })
        request = post.call_args.args[1]
        self.assertEqual(result["status"], "queued")
        self.assertEqual(request["init_image"], "data:image/png;base64," + base64.b64encode(PNG).decode("ascii"))
        self.assertEqual(request["strength"], 0.42)
        self.assertEqual(request["mask_image"], mask_url)
        self.assertEqual(request["width"], 768)
        self.assertEqual(request["height"], 512)
        self.assertEqual(request["model"], model)
        self.assertEqual(request["sample_params"]["sample_steps"], 18)
        load_source.assert_called_once_with(source["filename"], "sdcpp", "output")

    def test_image_edit_accepts_comfyui_source_bytes_but_rejects_invalid_inputs(self):
        model = {
            "recipe": "sd1-checkpoint",
            "models": {"model": "checkpoints/sd15.safetensors"},
        }
        source = {
            "filename": "ComfyUI_output_00001.png",
            "subfolder": "",
            "type": "output",
            "backend": "ComfyUI",
        }
        choice = {"recipe": "sd1-checkpoint", "model": model}
        valid_payload = {
            "model": model,
            "prompt": "edit the reference",
            "source_image": source,
            "edit_strength": 0.30,
        }
        with self.assertRaisesRegex(ValueError, "image_edit_source_unavailable"):
            self.manager.generate(valid_payload)

        for strength in (True, "0.30", 0.1, 0.9):
            with self.subTest(strength=strength), self.assertRaisesRegex(ValueError, "invalid_image_edit_strength"):
                self.manager.generate(
                    {**valid_payload, "edit_strength": strength},
                    source_image_data=(PNG, "image/png"),
                )

        with mock.patch.object(self.manager, "models", return_value={"choices": [choice]}), \
             mock.patch.object(self.manager, "_json", return_value={"id": JOB_ID}) as post:
            result = self.manager.generate(valid_payload, source_image_data=(PNG, "image/png"))
        self.assertEqual(result["status"], "queued")
        request = post.call_args.args[1]
        self.assertEqual(request["init_image"], "data:image/png;base64," + base64.b64encode(PNG).decode("ascii"))
        self.assertEqual(request["strength"], 0.30)
        self.assertEqual(request["width"], 768)
        self.assertEqual(request["height"], 512)

        with self.assertRaisesRegex(ValueError, "invalid_image_edit_source"):
            self.manager.generate(
                valid_payload,
                source_image_data=(b"<svg/>", "image/svg+xml"),
            )

    def test_image_edit_rejects_masks_with_wrong_dimensions_or_invalid_data_url(self):
        model = {
            "recipe": "sd1-checkpoint",
            "models": {"model": "checkpoints/sd15.safetensors"},
        }
        source = {
            "filename": "ComfyUI_output_00001.png",
            "subfolder": "",
            "type": "output",
            "backend": "ComfyUI",
        }
        wrong_size_mask = (
            b"\\x89PNG\\r\\n\\x1a\\n"
            + b"\\x00\\x00\\x00\\rIHDR"
            + (512).to_bytes(4, "big")
            + (512).to_bytes(4, "big")
            + b"\\x08\\x06\\x00\\x00\\x00"
        )
        base = {
            "model": model,
            "prompt": "add a second person",
            "source_image": source,
            "edit_strength": 0.60,
        }
        with self.assertRaisesRegex(ValueError, "invalid_image_edit_mask"):
            self.manager.generate(
                {**base, "mask_image": "data:image/png;base64,not-base64"},
                source_image_data=(PNG, "image/png"),
            )
        with self.assertRaisesRegex(ValueError, "invalid_image_edit_mask_dimensions"):
            self.manager.generate(
                {**base, "mask_image": "data:image/png;base64," + base64.b64encode(wrong_size_mask).decode("ascii")},
                source_image_data=(PNG, "image/png"),
            )
        with self.assertRaisesRegex(ValueError, "invalid_image_edit_mask"):
            self.manager.generate(
                {"model": model, "prompt": "invalid mask", "mask_image": "data:image/png;base64,AA=="},
            )

    def test_image_edit_rejects_dimensions_outside_native_checkpoint_constraints(self):
        model = {
            "recipe": "sd1-checkpoint",
            "models": {"model": "checkpoints/sd15.safetensors"},
        }
        source = {
            "filename": "ComfyUI_output_00001.png",
            "subfolder": "",
            "type": "output",
            "backend": "ComfyUI",
        }
        invalid_png = (
            b"\x89PNG\r\n\x1a\n"
            + b"\x00\x00\x00\rIHDR"
            + (770).to_bytes(4, "big")
            + (512).to_bytes(4, "big")
            + b"\x08\x06\x00\x00\x00"
        )
        with self.assertRaisesRegex(ValueError, "invalid_image_edit_dimensions"):
            self.manager.generate({
                "model": model,
                "prompt": "edit reference",
                "source_image": source,
                "edit_strength": 0.30,
            }, source_image_data=(invalid_png, "image/png"))

    def test_generation_rejects_model_not_in_live_catalog(self):
        with mock.patch.object(self.manager, "models", return_value={"choices": []}), \
             mock.patch.object(self.manager, "_json") as request:
            with self.assertRaisesRegex(ValueError, "sd_cpp_model_selection_unavailable"):
                self.manager.generate({
                    "model": {"recipe": "sd1-checkpoint", "models": {"model": "missing.safetensors"}},
                    "prompt": "test",
                })
        request.assert_not_called()

    def test_generation_rejects_unbounded_or_invalid_parameters(self):
        model = {"recipe": "sd1-checkpoint", "models": {"model": "checkpoints/sd15.safetensors"}}
        choice = {"recipe": "sd1-checkpoint", "model": model}
        with mock.patch.object(self.manager, "models", return_value={"choices": [choice]}):
            for values in (
                {"width": 513},
                {"height": 2048},
                {"steps": 51},
                {"cfg": 0},
                {"seed": 2**32},
                {"prompt": " "},
            ):
                payload = {"prompt": "test", "model": model, **values}
                with self.subTest(values=values), self.assertRaises(ValueError):
                    self.manager.generate(payload)

    def test_history_reports_running_without_output_and_persists_completed_png(self):
        self.manager.output_dir.mkdir(parents=True)
        running = {"id": JOB_ID, "status": "generating", "result": None}
        with mock.patch.object(self.manager, "_json", return_value=running):
            result = self.manager.history("sdcpp_" + JOB_ID)
        self.assertEqual(result["status"], "running")
        completed = {
            "id": JOB_ID,
            "status": "completed",
            "result": {"images": [{"b64_json": base64.b64encode(PNG).decode("ascii")}]},
        }
        with mock.patch.object(self.manager, "_json", return_value=completed):
            result = self.manager.history("sdcpp_" + JOB_ID)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["images"], [{
            "filename": "sdcpp_" + JOB_ID + "_0.png",
            "subfolder": "sdcpp",
            "type": "output",
        }])
        target = self.manager.output_dir / result["images"][0]["filename"]
        self.assertEqual(target.read_bytes(), PNG)
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_history_rejects_non_png_and_invalid_base64(self):
        for encoded in (
            base64.b64encode(b"<svg/>").decode("ascii"),
            "not-base64!",
        ):
            payload = {"id": JOB_ID, "status": "completed", "result": {
                "images": [{"b64_json": encoded}]
            }}
            with mock.patch.object(self.manager, "_json", return_value=payload):
                with self.subTest(encoded=encoded), self.assertRaises(RuntimeError):
                    self.manager.history("sdcpp_" + JOB_ID)

    def test_view_image_only_serves_owned_png_under_sdcpp_subfolder(self):
        self.manager.output_dir.mkdir(parents=True)
        filename = "sdcpp_" + JOB_ID + "_0.png"
        (self.manager.output_dir / filename).write_bytes(PNG)
        self.assertEqual(self.manager.view_image(filename, "sdcpp", "output"), (PNG, "image/png"))
        for bad in (
            ("../secret.png", "sdcpp", "output"),
            (filename, "../private", "output"),
            (filename, "", "output"),
            (filename, "sdcpp", "input"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.manager.view_image(*bad)

    def test_list_devices_parses_only_device_name_and_description(self):
        self.create_binary()
        completed = subprocess.CompletedProcess(
            [str(self.manager.binary_path), "--list-devices"],
            0,
            "CPU\tSystem CPU\nVulkan0\tAMD RADV NAVI10\n",
            "",
        )
        with mock.patch.object(runtime.subprocess, "run", return_value=completed):
            devices = self.manager._list_devices()
        self.assertEqual(devices, [
            {"name": "CPU", "description": "System CPU"},
            {"name": "Vulkan0", "description": "AMD RADV NAVI10"},
        ])

    def test_vulkan_device_selection_skips_software_before_hardware(self):
        devices = [
            {"name": "Vulkan0", "description": "llvmpipe (LLVM 20.1.0, 256 bits)"},
            {"name": "Vulkan1", "description": "AMD Radeon RX 5700 XT (RADV NAVI10)"},
        ]
        self.assertEqual(
            runtime.StableDiffusionCppRuntimeManager._select_vulkan_device(devices),
            devices[1],
        )
        self.assertIsNone(
            runtime.StableDiffusionCppRuntimeManager._select_vulkan_device(devices[:1])
        )

    def test_runtime_unit_uses_hardware_vulkan_and_safe_resource_budget(self):
        self.create_binary()
        self.manager._write_unit([
            {"name": "Vulkan0", "description": "llvmpipe (LLVM 20.1.0, 256 bits)"},
            {"name": "Vulkan1", "description": "AMD Radeon RX 5700 XT (RADV NAVI10)"},
        ])
        self.assertTrue(self.manager._unit_owned(self.manager.unit_path, runtime.UNIT_MARKER))
        content = self.manager.unit_path.read_text(encoding="utf-8")
        self.assertIn("--listen-ip", content)
        self.assertIn("127.0.0.1", content)
        self.assertIn("--model-dir", content)
        self.assertIn(str(self.manager.shared_model_root), content)
        self.assertIn(str(self.manager.private_model_root), content)
        self.assertIn(str(self.manager.downloads_model_root), content)
        self.assertEqual(content.count("--model-dir"), 3)
        self.assertIn("diffusion=Vulkan1", content)
        self.assertNotIn("diffusion=Vulkan0", content)
        self.assertIn("te=cpu", content)
        self.assertIn("vae=cpu,diffusion=Vulkan1", content)
        self.assertIn("--offload-to-cpu", content)
        self.assertIn("--max-vram", content)
        self.assertIn("MemoryHigh=6G", content)
        self.assertIn("MemoryMax=8G", content)
        self.assertNotIn("ProtectControlGroups=yes", content)
        self.assertIn("WorkingDirectory=" + str(self.manager.build_dir), content)
        self.assertNotIn('WorkingDirectory="', content)
        self.assertNotIn("0.0.0.0", content)

    def test_runtime_unit_allows_vulkan_vae_override_for_large_memory_gpus(self):
        self.create_binary()
        self.manager.environ["IALOCAL_SD_CPP_VAE_BACKEND"] = "vulkan"
        self.manager._write_unit([
            {"name": "Vulkan1", "description": "AMD Radeon RX 7900 XTX"},
        ])
        content = self.manager.unit_path.read_text(encoding="utf-8")
        self.assertIn("vae=Vulkan1,diffusion=Vulkan1", content)

    def test_runtime_unit_rejects_unknown_vae_backend_override(self):
        self.create_binary()
        self.manager.environ["IALOCAL_SD_CPP_VAE_BACKEND"] = "cuda"
        with self.assertRaisesRegex(RuntimeError, "sd_cpp_invalid_vae_backend"):
            self.manager._write_unit([
                {"name": "Vulkan1", "description": "AMD Radeon RX 5700 XT"},
            ])
        self.assertFalse(self.manager.unit_path.exists())

    def test_runtime_unit_rejects_symlinked_download_checkpoint_category(self):
        self.create_binary()
        self.manager.downloads_model_root.mkdir(parents=True)
        outside = self.home / "outside-checkpoint-index"
        outside.mkdir()
        (self.manager.downloads_model_root / "checkpoints").symlink_to(outside, target_is_directory=True)

        with self.assertRaisesRegex(RuntimeError, "sd_cpp_runtime_path_unsafe"):
            self.manager._write_unit([
                {"name": "Vulkan0", "description": "AMD Radeon RX 5700 XT (RADV NAVI10)"}
            ])
        self.assertFalse(self.manager.unit_path.exists())

    def test_restart_regenerates_owned_unit_and_reloads_new_model_roots(self):
        self.create_binary()
        self.manager.service_dir.mkdir(parents=True, exist_ok=True)
        self.manager.unit_path.write_text(runtime.UNIT_MARKER + "\n[Service]\n", encoding="utf-8")
        commands = []

        def systemctl(*args, **kwargs):
            commands.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(self.manager, "_systemd_available", return_value=True), \
             mock.patch.object(self.manager, "_list_devices", return_value=[
                 {"name": "Vulkan1", "description": "AMD Radeon RX 5700 XT (RADV NAVI10)"}
             ]), \
             mock.patch.object(self.manager, "_systemctl", side_effect=systemctl), \
             mock.patch.object(self.manager, "status", return_value={"state": "running", "available": True}):
            result = self.manager.restart()

        self.assertTrue(result["available"])
        self.assertEqual(commands, [("daemon-reload",), ("restart", runtime.UNIT_NAME)])
        unit = self.manager.unit_path.read_text(encoding="utf-8")
        self.assertEqual(unit.count("--model-dir"), 3)
        self.assertIn(str(self.manager.downloads_model_root), unit)

    def test_start_rejects_software_only_vulkan_devices(self):
        self.create_binary()
        with mock.patch.object(self.manager, "_server_status", return_value=None), \
             mock.patch.object(self.manager, "_list_devices", return_value=[
                 {"name": "Vulkan0", "description": "llvmpipe (LLVM 20.1.0, 256 bits)"}
             ]), \
             mock.patch.object(self.manager, "_systemd_available") as systemd:
            with self.assertRaisesRegex(RuntimeError, "sd_cpp_vulkan_device_not_found"):
                self.manager.start()
        systemd.assert_not_called()
        self.assertFalse(self.manager.unit_path.exists())

    def test_start_refuses_to_adopt_external_server(self):
        external_server = {"available": True, "backend": "stable-diffusion.cpp"}
        with mock.patch.object(self.manager, "_server_status", return_value=external_server), \
             mock.patch.object(self.manager, "_unit_owned", return_value=False), \
             mock.patch.object(self.manager, "_systemctl") as systemctl:
            with self.assertRaisesRegex(RuntimeError, "sd_cpp_external_server_not_managed"):
                self.manager.start()
        systemctl.assert_not_called()
        self.assertFalse(self.manager.unit_path.exists())

    def test_check_command_preserves_stdout_and_stderr_for_diagnostics(self):
        completed = subprocess.CompletedProcess(
            ["/usr/bin/vulkaninfo", "--summary"], 0,
            "Vulkan loader output", "deviceName = AMD Radeon RX 5700 XT (RADV NAVI10)",
        )
        with mock.patch.object(runtime.shutil, "which", return_value="/usr/bin/vulkaninfo"):
            with mock.patch.object(runtime.subprocess, "run", return_value=completed):
                ok, output = self.manager._check_command("vulkaninfo", ["--summary"])
        self.assertTrue(ok)
        self.assertIn("Vulkan loader output", output)
        self.assertIn("AMD Radeon RX 5700 XT (RADV NAVI10)", output)

    def test_status_does_not_offer_start_for_external_server(self):
        self.create_binary()
        external_server = {"available": True, "backend": "stable-diffusion.cpp", "model_status": {}}
        with mock.patch.object(self.manager, "build_prerequisites", return_value=self.discovery_prerequisites()), \
             mock.patch.object(self.manager, "_server_status", return_value=external_server), \
             mock.patch.object(self.manager, "_systemd_available", return_value=True), \
             mock.patch.object(self.manager, "_list_devices", return_value=[
                 {"name": "Vulkan0", "description": "AMD Radeon RX 5700 XT (RADV NAVI10)"}
             ]):
            result = self.manager.status()
        self.assertTrue(result["available"])
        self.assertFalse(result["managed"])
        self.assertFalse(result["can_start"])
        self.assertFalse(result["can_enable_autostart"])

    def test_start_build_is_on_demand_not_enabled_at_login(self):
        commands = []
        def systemctl(*args, **kwargs):
            commands.append(args)
            if args[:2] == ("is-active", "--quiet"):
                return subprocess.CompletedProcess(args, 1, "", "inactive")
            return self.fake_systemctl(*args, **kwargs)

        with mock.patch.object(self.manager, "build_prerequisites", return_value=self.discovery_prerequisites()), \
             mock.patch.object(self.manager, "_systemd_available", return_value=True), \
             mock.patch.object(self.manager, "_systemctl", side_effect=systemctl), \
             mock.patch.object(self.manager, "status", return_value={"build_status": "queued", "build_active": True}):
            result = self.manager.start_build()
        self.assertEqual(result["build_status"], "queued")
        self.assertTrue(self.manager._unit_owned(self.manager.build_unit_path, runtime.BUILD_UNIT_MARKER))
        unit = self.manager.build_unit_path.read_text(encoding="utf-8")
        self.assertIn("TimeoutStartSec=infinity", unit)
        self.assertIn("Nice=10", unit)
        self.assertNotIn("CPUWeight=", unit)
        self.assertNotIn("CPUQuota=", unit)
        self.assertIn("MemoryHigh=6G", unit)
        self.assertIn("MemoryMax=8G", unit)
        self.assertNotIn("ProtectControlGroups=yes", unit)
        self.assertIn("WorkingDirectory=" + str(self.manager.executor_root), unit)
        self.assertNotIn('WorkingDirectory="', unit)
        self.assertIn(str(self.manager.state_path.parent), unit)
        self.assertIn(str(self.ai_root / "Logs"), unit)
        self.assertFalse(any(args[:1] == ("enable",) for args in commands))
        self.assertIn(("--no-block", "start", runtime.BUILD_UNIT_NAME), commands)

    def test_start_build_persists_systemd_failure_diagnostic(self):
        diagnostic = "Failed to start unit: Permission denied while configuring delegated cgroup resources"
        commands = []

        def systemctl(*args, **kwargs):
            commands.append(args)
            if args[:2] == ("is-active", "--quiet"):
                return subprocess.CompletedProcess(args, 1, "", "inactive")
            if args[:3] == ("--no-block", "start", runtime.BUILD_UNIT_NAME):
                return subprocess.CompletedProcess(args, 1, "", diagnostic)
            return self.fake_systemctl(*args, **kwargs)

        with mock.patch.object(self.manager, "build_prerequisites", return_value=self.discovery_prerequisites()), mock.patch.object(self.manager, "_systemd_available", return_value=True), mock.patch.object(self.manager, "_systemctl", side_effect=systemctl):
            with self.assertRaisesRegex(RuntimeError, "sd_cpp_build_start_failed: Failed to start unit"):
                self.manager.start_build()

        state = json.loads(self.manager.state_path.read_text(encoding="utf-8"))
        self.assertEqual(state["status"], "failed")
        self.assertEqual(state["error"], "sd_cpp_build_start_failed")
        self.assertEqual(state["diagnostic"], diagnostic)
        self.assertEqual(state["systemctl_returncode"], 1)
        unit = self.manager.build_unit_path.read_text(encoding="utf-8")
        self.assertNotIn("ProtectControlGroups=yes", unit)
        self.assertIn(("--no-block", "start", runtime.BUILD_UNIT_NAME), commands)

    def test_start_build_refuses_missing_dependencies_without_creating_unit(self):
        missing = {**self.discovery_prerequisites(), "ready": False, "missing": ["glslc"]}
        with mock.patch.object(self.manager, "build_prerequisites", return_value=missing), \
             mock.patch.object(self.manager, "_systemctl") as systemctl:
            with self.assertRaisesRegex(RuntimeError, "sd_cpp_build_prerequisites_missing"):
                self.manager.start_build()
        systemctl.assert_not_called()
        self.assertFalse(self.manager.build_unit_path.exists())

    def test_third_party_service_unit_is_never_overwritten(self):
        self.manager.service_dir.mkdir(parents=True)
        original = "[Service]\nExecStart=/usr/bin/custom\n"
        self.manager.unit_path.write_text(original, encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "sd_cpp_service_unit_conflict"):
            self.manager._write_unit([{"name": "Vulkan0", "description": "RADV"}])
        self.assertEqual(self.manager.unit_path.read_text(encoding="utf-8"), original)

    def test_broken_unit_symlink_is_a_conflict(self):
        self.manager.service_dir.mkdir(parents=True)
        self.manager.unit_path.symlink_to(self.home / "not-there.service")
        self.assertTrue(self.manager._unit_conflict(self.manager.unit_path, runtime.UNIT_MARKER))
        with self.assertRaisesRegex(RuntimeError, "sd_cpp_service_unit_conflict"):
            self.manager._write_unit([{"name": "Vulkan0", "description": "RADV"}])

    def test_service_directory_outside_home_is_rejected(self):
        manager = runtime.StableDiffusionCppRuntimeManager(
            ai_root=self.ai_root,
            environ={
                **self.environ,
                "IALOCAL_SYSTEMD_USER_DIR": str(self.home.parent / "external" / "systemd" / "user"),
            },
        )
        with self.assertRaisesRegex(RuntimeError, "sd_cpp_systemd_user_dir_invalid"):
            manager._validate_service_dir()


if __name__ == "__main__":
    unittest.main()
