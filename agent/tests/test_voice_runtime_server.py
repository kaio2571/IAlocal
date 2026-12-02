import base64
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice_runtime_server as runtime


class VoiceAudioProtocolTests(unittest.TestCase):
    def test_audio_event_contains_base64_float_pcm_and_sample_rate(self):
        samples = struct.pack("<ff", 0.25, -0.5)
        event = json.loads(runtime._audio_event(samples, 24000).decode("utf-8"))
        self.assertEqual(event["type"], "audio")
        self.assertEqual(base64.b64decode(event["samples_f32le"]), samples)
        self.assertEqual(event["sample_rate_hz"], 24000)

    def test_piper_int16_is_converted_to_little_endian_float32(self):
        raw = struct.pack("<hhh", 0, 16384, -32768)
        converted = runtime._int16_to_float32(raw)
        self.assertEqual(struct.unpack("<fff", converted), (0.0, 0.5, -1.0))

    def test_kokoro_text_chunks_respect_the_character_limit(self):
        text = "A" * 260 + " " + "B" * 20 + ". " + "C" * 40
        chunks = runtime._kokoro_sentences(text)
        self.assertTrue(chunks)
        self.assertTrue(all(len(chunk) <= 260 for chunk in chunks))
        self.assertEqual(" ".join(chunks), text)

    def test_empty_or_odd_piper_pcm_is_rejected(self):
        for raw in (b"", b"\x00"):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    runtime._int16_to_float32(raw)


class PiperRuntimeAdapterTests(unittest.TestCase):
    def test_piper_adapter_emits_streamable_audio_events(self):
        class FakeVoice:
            def synthesize(self, _text):
                yield SimpleNamespace(
                    audio_int16_bytes=struct.pack("<hh", 0, 16384),
                    sample_rate=22050,
                    sample_width=2,
                )

        class FakePiperVoice:
            @staticmethod
            def load(_path, config_path=None, use_cuda=False):
                if use_cuda:
                    raise AssertionError("CPU adapter must not request CUDA")
                if config_path != str(config):
                    raise AssertionError("runtime must load the explicitly validated config file")
                return FakeVoice()

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "voice.onnx"
            config = root / "voice.onnx.json"
            model.write_bytes(b"model")
            config.write_text("{}", encoding="utf-8")
            with mock.patch.dict(sys.modules, {"piper": SimpleNamespace(PiperVoice=FakePiperVoice)}):
                instance = runtime.VoiceRuntime({
                    "engine": "piper",
                    "model_path": str(model),
                    "config_path": str(config),
                })
                events = list(instance.events("Olá"))
            self.assertEqual(len(events), 1)
            event = json.loads(events[0].decode("utf-8"))
            samples = struct.unpack("<ff", base64.b64decode(event["samples_f32le"]))
            self.assertEqual(samples, (0.0, 0.5))
            self.assertEqual(event["sample_rate_hz"], 22050)

    def test_piper_adapter_rejects_unsupported_sample_width(self):
        class FakeVoice:
            def synthesize(self, _text):
                yield SimpleNamespace(audio_int16_bytes=b"\x00\x00", sample_rate=22050, sample_width=1)

        class FakePiperVoice:
            @staticmethod
            def load(_path, config_path=None, use_cuda=False):
                if config_path != str(config):
                    raise AssertionError("runtime must load the explicitly validated config file")
                return FakeVoice()

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            model = root / "voice.onnx"
            config = root / "voice.onnx.json"
            model.write_bytes(b"model")
            config.write_text("{}", encoding="utf-8")
            with mock.patch.dict(sys.modules, {"piper": SimpleNamespace(PiperVoice=FakePiperVoice)}):
                instance = runtime.VoiceRuntime({
                    "engine": "piper",
                    "model_path": str(model),
                    "config_path": str(config),
                })
                with self.assertRaisesRegex(RuntimeError, "piper_audio_format_unsupported"):
                    list(instance.events("Olá"))


if __name__ == "__main__":
    unittest.main()
