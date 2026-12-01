from __future__ import annotations

import json
import threading
import unittest
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tts"))
import kokoro_server as tts


class FakeSamples:
    def astype(self, _dtype, copy=False):
        return self

    def tobytes(self):
        return b"\x00\x00\x00\x00"

    def __len__(self):
        return 1


class FakeChunk:
    samples = FakeSamples()
    sample_rate_hz = 24000
    word_timestamps = []


class BlockingStream:
    def __init__(self, engine):
        self.engine = engine
        self.closed = False

    def __iter__(self):
        while not self.engine.release.wait(0.01):
            if self.engine.cancelled.is_set():
                return
        if not self.engine.cancelled.is_set():
            yield FakeChunk()

    def cancel(self):
        self.engine.cancelled.set()

    def close(self):
        self.closed = True


class BlockingEngine:
    def __init__(self):
        self.started = threading.Event()
        self.allow_open = threading.Event()
        self.allow_open.set()
        self.release = threading.Event()
        self.cancelled = threading.Event()
        self.closed = False

    def open_stream(self, initial_text="", voice_id=None, finish_input=False):
        self.started.set()
        self.allow_open.wait(2)
        return BlockingStream(self)

    def close(self):
        self.closed = True


class SpeechRuntimeConcurrencyTests(unittest.TestCase):
    def make_runtime(self, engine):
        from collections import deque
        runtime = tts.SpeechRuntime.__new__(tts.SpeechRuntime)
        runtime.model_path = Path(".")
        runtime.cache_dir = Path(".")
        runtime.voice_id = "pf_dora"
        runtime.lock = threading.Lock()
        runtime.condition = threading.Condition(threading.Lock())
        runtime.active_operation_id = None
        runtime.active_stream = None
        runtime.cancelled_operation_ids = set()
        runtime.cancelled_operation_order = deque()
        runtime.engine = engine
        return runtime

    def test_cancel_before_synthesis_prevents_engine_start(self):
        engine = BlockingEngine()
        runtime = self.make_runtime(engine)
        runtime.cancel("op-before")
        self.assertEqual(list(runtime.synthesize("não falar", "pf_dora", "op-before")), [])
        self.assertFalse(engine.started.is_set())

    def test_cancel_during_stream_creation_is_not_lost(self):
        engine = BlockingEngine()
        engine.allow_open.clear()
        runtime = self.make_runtime(engine)
        output = []
        worker = threading.Thread(
            target=lambda: output.extend(list(runtime.synthesize("fala", "pf_dora", "op-opening")))
        )
        worker.start()
        self.assertTrue(engine.started.wait(1))
        runtime.cancel("op-opening")
        engine.allow_open.set()
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(engine.cancelled.is_set())
        self.assertEqual(output, [])

    def test_cancel_only_targets_matching_active_operation(self):
        engine = BlockingEngine()
        runtime = self.make_runtime(engine)
        output = []
        worker = threading.Thread(
            target=lambda: output.extend(list(runtime.synthesize("fala", "pf_dora", "op-active")))
        )
        worker.start()
        self.assertTrue(engine.started.wait(1))
        runtime.cancel("op-stale")
        self.assertFalse(engine.cancelled.is_set())
        runtime.cancel("op-active")
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertTrue(engine.cancelled.is_set())
        self.assertEqual(output, [])
        self.assertIsNone(runtime.active_operation_id)

    def test_late_cancel_does_not_cancel_next_operation(self):
        engine = BlockingEngine()
        runtime = self.make_runtime(engine)
        first = threading.Thread(target=lambda: list(runtime.synthesize("primeira", "pf_dora", "op-old")))
        first.start()
        self.assertTrue(engine.started.wait(1))
        engine.release.set()
        first.join(2)
        self.assertFalse(first.is_alive())
        engine.started.clear()
        engine.release.clear()
        engine.cancelled.clear()
        second = threading.Thread(target=lambda: list(runtime.synthesize("segunda", "pf_dora", "op-new")))
        second.start()
        self.assertTrue(engine.started.wait(1))
        runtime.cancel("op-old")
        self.assertFalse(engine.cancelled.is_set())
        engine.release.set()
        second.join(2)
        self.assertFalse(second.is_alive())

    def test_cancelled_operation_ids_are_bounded(self):
        runtime = self.make_runtime(BlockingEngine())
        for index in range(300):
            runtime.cancel(f"op-{index}")
        self.assertLessEqual(len(runtime.cancelled_operation_ids), 256)


class TtsHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = SpeechRuntimeConcurrencyTests().make_runtime(BlockingEngine())
        cls.runtime.engine.release.set()
        tts.Handler.runtime = cls.runtime
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), tts.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def request(self, method, path, payload=None, origin=tts.ALLOWED_ORIGIN, client=tts.CLIENT_VALUE):
        data = None if payload is None else json.dumps(payload).encode()
        headers = {"Origin": origin, tts.CLIENT_HEADER: client}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = Request(self.url + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=3) as response:
                return response.status, response.headers.get("Access-Control-Allow-Origin"), response.read()
        except HTTPError as error:
            return error.code, error.headers.get("Access-Control-Allow-Origin"), error.read()

    def test_health_is_loopback_service_ready(self):
        status, origin, data = self.request("GET", "/health")
        payload = json.loads(data)
        self.assertEqual(status, 200)
        self.assertEqual(origin, tts.ALLOWED_ORIGIN)
        self.assertTrue(payload["ready"])
        self.assertEqual(payload["engine"], "Kokoro-82M")

    def test_stream_returns_pcm_then_complete(self):
        status, origin, data = self.request(
            "POST", "/v1/speech",
            {"text": "Olá mundo", "voice_id": "pf_dora", "operation_id": "http-op-1"},
        )
        events = [json.loads(line) for line in data.splitlines()]
        self.assertEqual(status, 200)
        self.assertEqual(origin, tts.ALLOWED_ORIGIN)
        self.assertEqual(events[-1]["type"], "complete")
        self.assertEqual(events[0]["sample_rate_hz"], 24000)

    def test_cancel_endpoint_requires_operation_id(self):
        status, _, data = self.request("POST", "/v1/cancel", {})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(data)["error"], "invalid_operation_id")

    def test_cancel_endpoint_accepts_operation_id(self):
        status, origin, data = self.request(
            "POST", "/v1/cancel", {"operation_id": "http-op-cancel"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(origin, tts.ALLOWED_ORIGIN)
        self.assertEqual(json.loads(data)["type"], "cancelled")
        self.assertIn("http-op-cancel", self.runtime.cancelled_operation_ids)

    def test_rejects_unapproved_voice(self):
        status, _, data = self.request(
            "POST", "/v1/speech",
            {"text": "Olá", "voice_id": "not-approved", "operation_id": "bad-voice"},
        )
        self.assertEqual(status, 400)
        self.assertIn(b"invalid_voice", data)

    def test_rejects_untrusted_origin(self):
        status, _, data = self.request(
            "POST", "/v1/speech",
            {"text": "Olá", "voice_id": "pf_dora", "operation_id": "bad-origin"},
            origin="https://attacker.invalid",
        )
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_client_not_allowed", data)

    def test_rejects_wrong_client_header(self):
        status, _, data = self.request(
            "POST", "/v1/speech",
            {"text": "Olá", "voice_id": "pf_dora", "operation_id": "bad-client"},
            client="wrong",
        )
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_client_not_allowed", data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
