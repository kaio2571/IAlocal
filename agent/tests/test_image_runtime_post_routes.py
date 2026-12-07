"""Regression tests for the IAlocal Agent's explicit POST route policy."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ialocal_agent


class ImageRuntimePostRouteTests(unittest.TestCase):
    def test_all_executor_lifecycle_routes_are_explicitly_allowed(self):
        expected = {
            "/v1/images/runtime/start",
            "/v1/images/runtime/stop",
            "/v1/images/runtime/restart",
            "/v1/images/sd-cpp/build",
            "/v1/images/sd-cpp/start",
            "/v1/images/sd-cpp/stop",
            "/v1/images/sd-cpp/restart",
            "/v1/models/gguf/runtime/build",
            "/v1/models/gguf/runtime/preflight",
            "/v1/models/gguf/runtime/start",
            "/v1/models/gguf/runtime/stop",
            "/v1/models/gguf/runtime/smoke-test",
        }
        self.assertTrue(expected.issubset(ialocal_agent._POST_ROUTES))
        for route in sorted(expected):
            with self.subTest(route=route):
                self.assertTrue(ialocal_agent._post_route_allowed(route))

    def test_image_route_policy_rejects_unrecognized_paths_and_prefix_variants(self):
        rejected = (
            "/v1/images/runtime",
            "/v1/images/runtime/execute",
            "/v1/images/runtime/start/extra",
            "/v1/images/sd-cpp",
            "/v1/images/sd-cpp/",
            "/v1/images/sd-cpp/unknown",
            "/v1/images/sd-cpp/start/",
            "/v1/images/sd-cpp/../runtime/stop",
        )
        for route in rejected:
            with self.subTest(route=route):
                self.assertFalse(ialocal_agent._post_route_allowed(route))

    def test_existing_chat_upload_route_patterns_remain_supported(self):
        upload_id = "a" * 32
        self.assertTrue(
            ialocal_agent._post_route_allowed(
                f"/v1/chat/uploads/{upload_id}/chunks/0"
            )
        )
        self.assertTrue(
            ialocal_agent._post_route_allowed(
                f"/v1/chat/uploads/{upload_id}/complete"
            )
        )
        self.assertTrue(
            ialocal_agent._post_route_allowed(
                f"/v1/chat/uploads/{upload_id}/cancel"
            )
        )
        self.assertFalse(
            ialocal_agent._post_route_allowed(
                f"/v1/chat/uploads/{upload_id}/chunks/not-a-number"
            )
        )

    def test_existing_mutating_routes_are_preserved(self):
        for route in (
            "/v1/images/activate",
            "/v1/images/generate",
            "/v1/chat",
            "/v1/chat/attachments/ingest",
            "/v1/runtime/execute",
        ):
            with self.subTest(route=route):
                self.assertTrue(ialocal_agent._post_route_allowed(route))


if __name__ == "__main__":
    unittest.main()
