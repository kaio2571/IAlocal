import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openani_runtime


BONES = [
    "hips", "spine", "chest", "upperChest", "neck", "head",
    "leftShoulder", "rightShoulder", "leftUpperArm", "rightUpperArm",
    "leftLowerArm", "rightLowerArm", "leftHand", "rightHand",
    "leftUpperLeg", "rightUpperLeg", "leftLowerLeg", "rightLowerLeg",
    "leftFoot", "rightFoot", "leftToes", "rightToes",
    "leftEye", "rightEye",
]


def _glb_vrm(vrm_version="1"):
    nodes = [{} for _ in range(len(BONES) + 1)]
    joints = list(range(len(BONES)))
    if vrm_version == "1":
        extension = {
            "VRMC_vrm": {
                "specVersion": "1.0",
                "humanoid": {
                    "humanBones": {
                        name: {"node": index} for index, name in enumerate(BONES)
                    }
                },
            }
        }
    else:
        extension = {
            "VRM": {
                "specVersion": "0.0",
                "humanoid": {
                    "humanBones": [
                        {"bone": name, "node": index} for index, name in enumerate(BONES)
                    ]
                },
            }
        }
    document = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": 4}],
        "nodes": nodes,
        "skins": [{"joints": joints}],
        "extensions": extension,
    }
    encoded = json.dumps(document, separators=(",", ":")).encode("utf-8")
    encoded += b" " * ((4 - len(encoded) % 4) % 4)
    binary = b"\x00\x00\x00\x00"
    total = 12 + 8 + len(encoded) + 8 + len(binary)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(encoded), b"JSON")
        + encoded
        + struct.pack("<I4s", len(binary), b"BIN\x00")
        + binary
    )


class OpenAniRuntimeTests(unittest.TestCase):
    def test_auto_device_delegates_selection_to_pytorch_runtime(self):
        command = openani_runtime.OpenAniRuntime.producer_command(
            Path("/venv/bin/python"),
            Path("/models/openani-1"),
            Path("/state/active-avatar.vrm"),
            "auto",
        )
        self.assertEqual(command, [
            "/venv/bin/python", "-u", "/models/openani-1/openani_producer.py",
            "--avatar", "/state/active-avatar.vrm",
            "--leash", "0.45",
        ])

    def test_openani_rig_diagnostics_verify_official_retargeting_contract(self):
        code_root = self.root / "OpenANImates" / "models" / "openani-1"
        code_root.mkdir(parents=True)
        parents = ", ".join(["-1", *(str(index) for index in range(60))])
        rig_source = f"""
PARENTS = ({parents})
HUMANOID_TO_BONE = {{
    "leftUpperArm": 10, "rightUpperArm": 32,
    "leftLowerArm": 11, "rightLowerArm": 33,
    "leftHand": 12, "rightHand": 34,
}}
UPRIGHT = R.from_euler("x", 180, degrees=True)
UPRIGHT_INV = UPRIGHT.inv()
def mirrored(rotation):
    quat = np.atleast_2d(rotation.as_quat()) * [1, -1, -1, 1]
    return R.from_quat(quat)
def _world_positions(nodes, parent, is_vrm0):
    basis = np.diag([-1.0, 1.0, -1.0, 1.0]) if is_vrm0 else np.eye(4)
def rotations(frames):
    world_delta = yaw_inv * (UPRIGHT * mirrored(world[bone]) * UPRIGHT_INV)
    away.append(world_delta * to_tpose)
    out[name] = (away[-1] if above < 0 else away[above].inv() * away[-1]).as_quat()
"""
        (code_root / "rig.py").write_text(rig_source, encoding="utf-8")

        result = openani_runtime.inspect_openani_rig(code_root)

        self.assertEqual(result["state"], "contract_verified")
        self.assertEqual(result["contract"], "openani1-vrm-retarget-v1")
        self.assertEqual(len(result["sha256"]), 64)
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual(result["failed_checks"], [])

    def test_openani_rig_diagnostics_flag_lateral_mapping_drift_without_blocking(self):
        code_root = self.root / "OpenANImates" / "models" / "openani-1"
        code_root.mkdir(parents=True)
        parents = ", ".join(["-1", *(str(index) for index in range(60))])
        rig_source = f"""
PARENTS = ({parents})
HUMANOID_TO_BONE = {{
    "leftUpperArm": 32, "rightUpperArm": 10,
    "leftLowerArm": 11, "rightLowerArm": 33,
    "leftHand": 12, "rightHand": 34,
}}
UPRIGHT = R.from_euler("x", 180, degrees=True)
UPRIGHT_INV = UPRIGHT.inv()
def mirrored(rotation):
    quat = np.atleast_2d(rotation.as_quat()) * [1, -1, -1, 1]
    return R.from_quat(quat)
def _world_positions(nodes, parent, is_vrm0):
    basis = np.diag([-1.0, 1.0, -1.0, 1.0]) if is_vrm0 else np.eye(4)
def rotations(frames):
    world_delta = yaw_inv * (UPRIGHT * mirrored(world[bone]) * UPRIGHT_INV)
    away.append(world_delta * to_tpose)
    out[name] = (away[-1] if above < 0 else away[above].inv() * away[-1]).as_quat()
"""
        (code_root / "rig.py").write_text(rig_source, encoding="utf-8")

        result = openani_runtime.inspect_openani_rig(code_root)

        self.assertEqual(result["state"], "unverified")
        self.assertIn("anatomical_left_right_bone_map", result["failed_checks"])
        # Diagnostics report the drift but do not force an automatic axis rewrite.

    def test_status_does_not_claim_actual_device_when_producer_does_not_report_it(self):
        runtime = openani_runtime.OpenAniRuntime(self.root / "AI")
        runtime._device_policy = "auto"
        runtime._ready = {"gestures": ["wave"]}
        status = runtime.status()
        self.assertIsNone(status["device"])
        self.assertEqual(status["device_policy"], "auto")
        self.assertEqual(status["gestures"], ["wave"])

    def test_explicit_cpu_and_cuda_device_overrides_are_preserved(self):
        base = [
            "/venv/bin/python", "-u", "/models/openani-1/openani_producer.py",
            "--avatar", "/state/active-avatar.vrm",
            "--leash", "0.45",
        ]
        for device in ("cpu", "cuda"):
            with self.subTest(device=device):
                self.assertEqual(
                    openani_runtime.OpenAniRuntime.producer_command(
                        Path("/venv/bin/python"), Path("/models/openani-1"),
                        Path("/state/active-avatar.vrm"), device,
                    ),
                    [*base, "--device", device],
                )
        with self.assertRaises(openani_runtime.OpenAniError):
            openani_runtime.OpenAniRuntime.producer_command(
                Path("/venv/bin/python"), Path("/models/openani-1"),
                Path("/state/active-avatar.vrm"), "rocm",
            )

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def test_inspects_vrm_10_humanoid_bones(self):
        result = openani_runtime.inspect_avatar(_glb_vrm("1"))
        self.assertEqual(result["format"], "VRM 1.0")
        self.assertEqual(result["bone_count"], len(BONES))
        self.assertTrue({"hips", "spine", "head"}.issubset(result["bones"]))

    def test_inspects_vrm_0x_humanoid_bones(self):
        result = openani_runtime.inspect_avatar(_glb_vrm("0"))
        self.assertEqual(result["format"], "VRM 0.x")
        self.assertEqual(result["bone_count"], len(BONES))

    def test_rejects_invalid_container_and_incomplete_humanoid(self):
        with self.assertRaises(openani_runtime.OpenAniError):
            openani_runtime.inspect_avatar(b"not-a-glb" * 200)
        incomplete = _glb_vrm("1")
        document_start = 20
        json_length = struct.unpack_from("<I", incomplete, 12)[0]
        document = json.loads(incomplete[document_start:document_start + json_length])
        document["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"].pop("hips")
        encoded = json.dumps(document, separators=(",", ":")).encode()
        encoded += b" " * ((4 - len(encoded) % 4) % 4)
        binary = b"\x00\x00\x00\x00"
        total = 12 + 8 + len(encoded) + 8 + len(binary)
        malformed = (
            struct.pack("<4sII", b"glTF", 2, total)
            + struct.pack("<I4s", len(encoded), b"JSON")
            + encoded
            + struct.pack("<I4s", len(binary), b"BIN\x00")
            + binary
        )
        with self.assertRaises(openani_runtime.OpenAniError):
            openani_runtime.inspect_avatar(malformed)

    def test_store_avatar_is_atomic_private_and_records_format(self):
        manager = openani_runtime.OpenAniRuntime(self.root / "AI")
        result = manager.store_avatar(_glb_vrm("0"))
        self.assertEqual(result["format"], "VRM 0.x")
        self.assertTrue(manager.avatar_path.is_file())
        self.assertFalse(manager.avatar_path.is_symlink())
        self.assertEqual(manager.avatar_path.read_bytes(), _glb_vrm("0"))
        self.assertEqual(manager.avatar_path.stat().st_mode & 0o777, 0o600)

    def test_pose_stream_records_use_real_newline_delimiters(self):
        message = {
            "type": "pose",
            "time_ms": 33,
            "rotations": {"hips": [0.0, 0.0, 0.0, 1.0]},
        }
        record = openani_runtime.encode_pose_stream_record(message)

        self.assertTrue(record.endswith(b"\n"))
        self.assertFalse(record.endswith(b"\\n"))
        self.assertEqual(record.count(b"\n"), 1)
        self.assertEqual(json.loads(record), message)

    def test_pose_stream_allows_bounded_prefetch_before_first_pose(self):
        manager = openani_runtime.OpenAniRuntime(self.root / "AI")
        manager._require_session = lambda session_id: None
        manager._session_clock_snapshot = lambda session_id: (
            0, {"activity": "Idle", "reaction": "Neutral", "motion_preset": "calm"}
        )
        sample_calls = []

        def sample(time_ms, state, *, session_id=None, timeout=2.0):
            sample_calls.append(timeout)
            if len(sample_calls) <= 5:
                raise openani_runtime.OpenAniError("openani_producer_timeout")
            if len(sample_calls) == 6:
                return {"type": "pose", "time_ms": time_ms, "rotations": {}}
            raise openani_runtime.OpenAniError("openani_producer_timeout")

        manager.sample = sample
        with mock.patch.object(openani_runtime.time, "sleep", lambda _delay: None):
            stream = manager.iter_pose_stream("a" * 32)
            first = next(stream)
            self.assertEqual(first["type"], "pose")
            self.assertEqual(sample_calls[:6], [5.0] * 6)

            failure = next(stream)
            self.assertEqual(failure, {
                "type": "error", "error": "openani_producer_timeout"
            })
            self.assertEqual(sample_calls[6:], [2.0] * 4)
            stream.close()

    def test_gesture_requires_checkpoint_capability_and_forwards_timing(self):
        manager = openani_runtime.OpenAniRuntime(self.root / "AI")
        manager._ready = {"gestures": ["wave", "heart-send"]}
        sent = []
        manager._send = sent.append

        result = manager.gesture("wave", 420, 3.6)
        self.assertEqual(result, {"queued": True, "name": "wave"})
        self.assertEqual(sent, [{
            "type": "gesture", "name": "wave",
            "start_ms": 420, "duration_sec": 3.6,
        }])

        with self.assertRaises(openani_runtime.OpenAniError):
            manager.gesture("hem", 420, 3.6)
        with self.assertRaises(openani_runtime.OpenAniError):
            manager.gesture("wave", -1, 3.6)
        with self.assertRaises(openani_runtime.OpenAniError):
            manager.gesture("wave", 420, 0.01)
        self.assertEqual(len(sent), 1, "rejected gestures must never reach the producer")

    def test_speech_chunks_are_written_as_pcm16_wav_for_producer(self):
        manager = openani_runtime.OpenAniRuntime(self.root / "AI")
        sent = []
        manager._send = sent.append
        pcm = struct.pack("<" + "h" * 480, *([1200] * 480))
        result = manager.speech(pcm, 24000, 250)
        self.assertTrue(result["queued"])
        self.assertEqual(result["sample_rate_hz"], 24000)
        self.assertEqual(len(sent), 1)
        message = sent[0]
        self.assertEqual(message["type"], "speech")
        self.assertEqual(message["start_ms"], 250)
        path = Path(message["wav_path"])
        self.assertTrue(path.name.startswith("openani-speech-"))
        with wave.open(str(path), "rb") as wav_file:
            self.assertEqual(wav_file.getnchannels(), 1)
            self.assertEqual(wav_file.getsampwidth(), 2)
            self.assertEqual(wav_file.getframerate(), 24000)
            self.assertEqual(wav_file.getnframes(), 480)
        path.unlink()

    def test_rejects_invalid_speech_payloads(self):
        manager = openani_runtime.OpenAniRuntime(self.root / "AI")
        with self.assertRaises(openani_runtime.OpenAniError):
            manager.speech(b"\x00", 24000, 0)
        with self.assertRaises(openani_runtime.OpenAniError):
            manager.speech(b"\x00\x00", 1000, 0)
        with self.assertRaises(openani_runtime.OpenAniError):
            manager.speech(b"\x00\x00", 24000, -1)


if __name__ == "__main__":
    unittest.main()
