import http.client
import json
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tts"))
import kokoro_server as tts


class FakeRuntime:
    voice_id = "pf_dora"

    def cancel(self):
        self.cancelled = True

    def synthesize(self, text, voice_id):
        yield {"type": "audio", "sample_rate_hz": 24000, "samples_f32le": "AAAAAA==", "sample_count": 1, "word_timestamps": []}


class TtsHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tts.Handler.runtime = FakeRuntime()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), tts.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def request(self, method, path, body=None, origin=tts.ALLOWED_ORIGIN, client=tts.CLIENT_VALUE):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        headers = {"Origin": origin, tts.CLIENT_HEADER: client}
        raw = None
        if body is not None:
            raw = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
            headers["Content-Length"] = str(len(raw))
        conn.request(method, path, body=raw, headers=headers)
        response = conn.getresponse()
        data = response.read()
        result = response.status, response.getheader("Access-Control-Allow-Origin"), data
        conn.close()
        return result

    def test_health_is_loopback_service_ready(self):
        status, origin, data = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(origin, tts.ALLOWED_ORIGIN)
        self.assertTrue(json.loads(data)["ready"])

    def test_stream_returns_pcm_then_complete(self):
        status, origin, data = self.request("POST", "/v1/speech", {"text": "Olá mundo", "voice_id": "pf_dora"})
        self.assertEqual(status, 200)
        self.assertEqual(origin, tts.ALLOWED_ORIGIN)
        events = [json.loads(line) for line in data.splitlines()]
        self.assertEqual([event["type"] for event in events], ["audio", "complete"])
        self.assertEqual(events[0]["sample_rate_hz"], 24000)

    def test_cancel_endpoint_calls_runtime_cancel(self):
        status, origin, data = self.request("POST", "/v1/cancel")
        self.assertEqual(status, 200)
        self.assertEqual(origin, tts.ALLOWED_ORIGIN)
        self.assertEqual(json.loads(data)["type"], "cancelled")

    def test_rejects_untrusted_origin(self):
        status, _, data = self.request("POST", "/v1/speech", {"text": "Olá"}, origin="https://attacker.invalid")
        self.assertEqual(status, 403)
        self.assertIn(b"origin_or_client_not_allowed", data)

    def test_rejects_unapproved_voice(self):
        status, _, data = self.request("POST", "/v1/speech", {"text": "Olá", "voice_id": "unknown"})
        self.assertEqual(status, 400)
        self.assertIn(b"invalid_voice", data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
