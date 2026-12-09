# SPDX-License-Identifier: GPL-3.0-only
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "benchmark_qwen3next_ttft_zyphon.py"
SPEC = importlib.util.spec_from_file_location("qwen3next_ttft_probe", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("cannot load Qwen TTFT probe module")
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class Qwen3NextTTFTProbeTests(unittest.TestCase):
    def test_parse_sse_event_with_content_delta(self):
        event = probe.parse_sse_line(
            b'data: {"choices":[{"delta":{"content":"OK"}}]}\n'
        )
        self.assertEqual(probe.content_piece(event), "OK")

    def test_parse_sse_event_with_usage_only(self):
        event = probe.parse_sse_line(
            b'data: {"choices":[],"usage":{"prompt_tokens":12,"completion_tokens":1}}\n'
        )
        self.assertEqual(event["usage"]["prompt_tokens"], 12)
        self.assertEqual(probe.content_piece(event), "")

    def test_parse_sse_done_marker(self):
        event = probe.parse_sse_line(b"data: [DONE]\n")
        self.assertEqual(event, {"_done": True})

    def test_ignore_non_data_sse_lines(self):
        self.assertIsNone(probe.parse_sse_line(b": keep-alive\n"))
        self.assertIsNone(probe.parse_sse_line(b"event: ping\n"))

    def test_parse_proc_stat_handles_spaces_in_command_name(self):
        raw = "123 (llama server worker) R 1 2 3 4 5 6 7 101 0 202 0 11 12 0 0"
        result = probe.read_process_stat_from_text(raw)
        self.assertEqual(result["state"], "R")
        self.assertEqual(result["minflt"], 101)
        self.assertEqual(result["majflt"], 202)
        self.assertEqual(result["cpu_ticks"], 23)

    def test_extract_profile_parses_value_and_boolean_flags(self):
        result = probe.extract_profile(
            "/usr/bin/llama-server --ctx-size 2048 --cpu-moe "
            "--load-mode mmap --n-gpu-layers 0"
        )
        self.assertEqual(result["ctx_size"], "2048")
        self.assertTrue(result["cpu_moe"])
        self.assertEqual(result["load_mode"], "mmap")
        self.assertEqual(result["n_gpu_layers"], "0")

    def test_delta_returns_none_when_a_counter_is_missing(self):
        self.assertIsNone(probe.delta({"read_bytes": 12}, {}, "read_bytes"))
        self.assertEqual(probe.delta({"read_bytes": 20}, {"read_bytes": 8}, "read_bytes"), 12)


if __name__ == "__main__":
    unittest.main()
