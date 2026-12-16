import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model_runtime_lifecycle as lifecycle


class ModelRuntimeLifecycleTests(unittest.TestCase):
    def test_nested_backend_calls_share_one_active_generation_lease(self):
        with lifecycle.generation_lease():
            self.assertEqual(lifecycle.state_snapshot()["active_generations"], 1)
            with lifecycle.generation_lease():
                self.assertEqual(lifecycle.state_snapshot()["active_generations"], 1)
            self.assertEqual(lifecycle.state_snapshot()["active_generations"], 1)
        self.assertEqual(lifecycle.state_snapshot()["active_generations"], 0)

    def test_switch_refuses_to_terminate_an_active_generation(self):
        with lifecycle.generation_lease():
            with self.assertRaisesRegex(RuntimeError, "chat_runtime_generation_busy"):
                with lifecycle.model_switch(timeout=0):
                    self.fail("switch must not enter while a generation is active")
        self.assertEqual(lifecycle.state_snapshot(), {
            "active_generations": 0,
            "switching": False,
        })

    def test_new_generation_is_rejected_during_runtime_switch(self):
        with lifecycle.model_switch(timeout=0):
            self.assertTrue(lifecycle.state_snapshot()["switching"])
            with self.assertRaisesRegex(RuntimeError, "chat_model_switch_in_progress"):
                with lifecycle.generation_lease(timeout=0):
                    self.fail("generation must wait until the switch is complete")
        self.assertFalse(lifecycle.state_snapshot()["switching"])

    def test_decorator_releases_lease_after_success_and_failure(self):
        @lifecycle.generation_leased
        def successful():
            self.assertEqual(lifecycle.state_snapshot()["active_generations"], 1)
            return "ok"

        @lifecycle.generation_leased
        def failing():
            raise ValueError("expected")

        self.assertEqual(successful(), "ok")
        self.assertEqual(lifecycle.state_snapshot()["active_generations"], 0)
        with self.assertRaisesRegex(ValueError, "expected"):
            failing()
        self.assertEqual(lifecycle.state_snapshot()["active_generations"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
