import signal
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import media_model_manager as media


class ProcessGroupTerminationTests(unittest.TestCase):
    def _run_and_terminate(self, source: str, expected_signal: int) -> None:
        process = subprocess.Popen(
            [sys.executable, "-c", source],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        try:
            # Do not signal the child until its Python interpreter has installed
            # any custom signal handler and announced that it is ready.
            ready = process.stdout.readline() if process.stdout else b""
            self.assertEqual(ready, b"ready\n", "child did not enter its test state")
            media._terminate_process_group(process.pid, term_timeout=0.25, kill_timeout=2.0)
            exit_code = process.wait(timeout=2.0)
            self.assertEqual(exit_code, -expected_signal)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2.0)
            if process.stdout:
                process.stdout.close()

    def test_terminates_a_real_process_group_with_sigterm(self):
        self._run_and_terminate(
            "import time; print('ready', flush=True); time.sleep(30)",
            signal.SIGTERM,
        )

    def test_escalates_to_sigkill_when_process_ignores_sigterm(self):
        self._run_and_terminate(
            "import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('ready', flush=True); time.sleep(30)",
            signal.SIGKILL,
        )


if __name__ == "__main__":
    unittest.main()
