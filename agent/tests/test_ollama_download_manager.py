import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ollama_download_manager as downloads


class OllamaDownloadLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "AI"
        self.started = threading.Event()
        self.release = threading.Event()

    def tearDown(self):
        self.release.set()
        self.temp.cleanup()

    @staticmethod
    def validate(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("invalid_model_name")
        return value.strip()

    def manager(self, pull, installed=(), online=True):
        return downloads.OllamaDownloadManager(
            self.root, pull=pull, validate_model=self.validate,
            installed_models=installed, ollama_online=online,
        )

    def wait_status(self, manager, job_id, expected, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = manager.status(job_id)
            if state.get("status") == expected:
                return state
            time.sleep(0.01)
        self.fail(f"job {job_id} did not reach {expected}: {manager.status(job_id)}")

    def test_completed_attempt_is_persisted_and_can_be_reconciled_as_uninstalled(self):
        def pull(model, on_progress, *, cancel_event):
            self.started.set()
            self.release.wait(2.0)
            on_progress({
                "status": "pulling layer", "digest": "sha256:" + "a" * 64,
                "progress_scope": "digest", "completed": 40, "total": 100,
            })
            return {"model": model, "status": "success"}

        manager = self.manager(pull, installed=[])
        started = manager.start("qwen3:4b")
        self.assertTrue(self.started.wait(1.0), "accepted pull must begin in its background worker")
        with downloads._LOCK:
            active = downloads._ACTIVE.get(started["job_id"])
            worker = active.get("thread") if active else None
        self.assertIsNotNone(worker, "accepted pull must register its background worker")
        self.release.set()
        worker.join(timeout=2.0)
        self.assertFalse(worker.is_alive(), "completed pull worker must terminate")
        stored = json.loads(manager._path(started["job_id"]).read_text(encoding="utf-8"))
        self.assertEqual(stored["status"], "completed")
        self.assertEqual(stored["model"], "qwen3:4b")
        self.assertEqual(stored["result"]["status"], "success")
        reconciled = self.manager(pull, installed=[], online=True).status(started["job_id"])
        self.assertEqual(reconciled["status"], "uninstalled")

    def test_browser_stream_disconnect_does_not_cancel_background_pull(self):
        def pull(model, on_progress, *, cancel_event):
            self.started.set()
            on_progress({
                "status": "pulling layer", "digest": "sha256:" + "b" * 64,
                "progress_scope": "digest", "completed": 1, "total": 4,
            })
            while not self.release.wait(0.01):
                if cancel_event.is_set():
                    raise RuntimeError("ollama_pull_cancelled")
            return {"model": model, "status": "success"}

        manager = self.manager(pull)
        started = manager.start("gemma3:1b")
        stream = manager.stream(started["job_id"])
        first = next(stream)
        self.assertEqual(first["type"], "job")
        stream.close()
        self.assertTrue(self.started.wait(1.0))
        self.release.set()
        result = self.wait_status(manager, started["job_id"], "completed")
        self.assertEqual(result["model"], "gemma3:1b")

    def test_cancel_is_durable_and_worker_observes_it(self):
        def pull(model, on_progress, *, cancel_event):
            self.started.set()
            while not cancel_event.is_set():
                time.sleep(0.01)
            raise RuntimeError("ollama_pull_cancelled")

        manager = self.manager(pull)
        started = manager.start("qwen3:4b")
        self.assertTrue(self.started.wait(1.0))
        requested = manager.cancel(started["job_id"])
        self.assertEqual(requested["status"], "cancelling")
        final = self.wait_status(manager, started["job_id"], "cancelled")
        self.assertEqual(final["error"], "cancelled_by_user")
        # Wait for worker cleanup before TemporaryDirectory is removed.
        with downloads._LOCK:
            active = downloads._ACTIVE.get(started["job_id"])
            worker = active.get("thread") if active else None
        if worker:
            worker.join(timeout=1.0)
            self.assertFalse(worker.is_alive())
        stored = json.loads(manager._path(started["job_id"]).read_text(encoding="utf-8"))
        self.assertEqual(stored["status"], "cancelled")
        self.assertFalse(stored["cancel_requested"])

    def test_same_model_start_reuses_active_job_instead_of_spawning_a_duplicate(self):
        def pull(model, on_progress, *, cancel_event):
            self.started.set()
            self.release.wait(2.0)
            return {"model": model, "status": "success"}

        manager_a = self.manager(pull)
        manager_b = self.manager(pull)
        first = manager_a.start("qwen3:4b")
        self.assertTrue(self.started.wait(1.0))
        second = manager_b.start("qwen3:4b")
        self.assertEqual(first["job_id"], second["job_id"])
        self.assertTrue(second["already_running"])
        self.release.set()
        self.wait_status(manager_a, first["job_id"], "completed")

    def test_already_installed_model_is_not_queued_again(self):
        manager = self.manager(lambda *_args, **_kwargs: {"status": "success"}, installed=["qwen3:4b"])
        with self.assertRaisesRegex(RuntimeError, "ollama_model_already_installed"):
            manager.start("qwen3:4b")

    def test_stale_running_record_becomes_interrupted_after_agent_restart(self):
        manager = self.manager(lambda *_args, **_kwargs: {"status": "success"})
        job_id = "a" * 32
        manager._write({
            "job_id": job_id, "model": "llama3.2:latest",
            "status": "running", "stage": "download",
            "agent_pid": 99999999, "started_at": "2026-12-01T00:00:00+00:00",
            "updated_at": "2026-12-01T00:00:00+00:00",
        })
        state = manager.status(job_id)
        self.assertEqual(state["status"], "interrupted")
        self.assertEqual(state["error"], "agent_process_ended")

    def test_worker_record_owned_by_current_agent_without_thread_becomes_interrupted(self):
        manager = self.manager(lambda *_args, **_kwargs: {"status": "success"})
        job_id = "e" * 32
        manager._write({
            "job_id": job_id, "model": "qwen3:4b",
            "status": "running", "stage": "download",
            "agent_pid": __import__("os").getpid(),
            "started_at": "2026-12-01T00:00:00+00:00",
            "updated_at": "2026-12-01T00:00:00+00:00",
        })
        self.assertEqual(manager.status(job_id)["status"], "interrupted")

    def test_offline_inventory_does_not_claim_installation_state(self):
        manager = self.manager(lambda *_args, **_kwargs: {"status": "success"}, online=False)
        self.assertFalse(manager.list()["online"])
        with self.assertRaisesRegex(ConnectionError, "ollama_unavailable"):
            manager.start("qwen3:4b")


    def test_clear_history_removes_only_terminal_records(self):
        manager = self.manager(lambda *_args, **_kwargs: {"status": "success"})
        manager.jobs_dir.mkdir(parents=True, exist_ok=True)
        active_id = "a" * 32
        terminal_id = "b" * 32
        manager._write({
            "job_id": active_id, "model": "qwen3:4b",
            "status": "running", "agent_pid": __import__("os").getpid(),
            "started_at": "2026-12-11T00:00:00+00:00",
            "updated_at": "2026-12-11T00:00:00+00:00",
        })
        manager._write({
            "job_id": terminal_id, "model": "llama3.2:latest",
            "status": "failed", "error": "ollama_pull_failed",
            "started_at": "2026-12-11T00:00:00+00:00",
            "updated_at": "2026-12-11T00:00:01+00:00",
        })
        weights = self.root / "Models" / "ollama" / "preserve.bin"
        weights.parent.mkdir(parents=True)
        weights.write_bytes(b"model weights")
        worker_release = threading.Event()
        worker = threading.Thread(target=worker_release.wait, daemon=True)
        worker.start()
        with downloads._LOCK:
            downloads._ACTIVE[active_id] = {"thread": worker}

        try:
            result = manager.clear_history()
        finally:
            with downloads._LOCK:
                downloads._ACTIVE.pop(active_id, None)
            worker_release.set()
            worker.join(timeout=1.0)

        self.assertEqual(result["deleted"], 1)
        self.assertEqual(result["preserved_active"], 1)
        self.assertFalse(manager._path(terminal_id).exists())
        self.assertTrue(manager._path(active_id).exists())
        self.assertEqual(weights.read_bytes(), b"model weights")

    def test_clear_history_removes_only_terminal_attempt_logs(self):
        manager = self.manager(lambda *_args, **_kwargs: {"status": "success"})
        manager.jobs_dir.mkdir(parents=True, exist_ok=True)
        job_id = "d" * 32
        manager._write({
            "job_id": job_id, "model": "qwen3:4b",
            "status": "failed", "error": "ollama_pull_failed",
        })
        log_path = manager.jobs_dir / (job_id + ".log")
        log_path.write_text("worker output", encoding="utf-8")
        result = manager.clear_history()
        self.assertEqual(result["deleted"], 1)
        self.assertFalse(manager._path(job_id).exists())
        self.assertFalse(log_path.exists())


if __name__ == "__main__":
    unittest.main()
