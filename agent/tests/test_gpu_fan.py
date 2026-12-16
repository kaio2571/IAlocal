import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gpu_fan


class GPUFanCurveTests(unittest.TestCase):
    def test_profile_curves_are_bounded_monotonic_and_ordered_by_cooling_strength(self):
        temperatures = list(range(25, 101))
        for profile in gpu_fan.VALID_PROFILES:
            values = [gpu_fan.calculate_pwm(value, profile) for value in temperatures]
            self.assertTrue(all(1 <= value <= 255 for value in values))
            self.assertEqual(values, sorted(values))
        for temperature in temperatures:
            quiet = gpu_fan.calculate_pwm(temperature, "quiet")
            balanced = gpu_fan.calculate_pwm(temperature, "balanced")
            cooling = gpu_fan.calculate_pwm(temperature, "cooling")
            self.assertLessEqual(quiet, balanced)
            self.assertLessEqual(balanced, cooling)

    def test_invalid_profile_and_temperature_are_rejected(self):
        for temperature in (True, -1, 126, "80", float("nan")):
            with self.subTest(temperature=temperature):
                with self.assertRaises(ValueError):
                    gpu_fan.calculate_pwm(temperature, "balanced")
        with self.assertRaises(ValueError):
            gpu_fan.calculate_pwm(70, "turbo")
        with self.assertRaises(ValueError):
            gpu_fan.calculate_pwm(70, [])

    def test_high_temperature_requests_full_fan(self):
        self.assertEqual(gpu_fan.calculate_pwm(92, "quiet"), 255)
        self.assertEqual(gpu_fan.calculate_pwm(100, "cooling"), 255)


class GPUFanRampTests(unittest.TestCase):
    def test_rpm_ceiling_uses_tachometer_feedback_without_assuming_linear_pwm(self):
        reduced = gpu_fan.calculate_rpm_limited_pwm(180, 220, 2200, 2000, pwm_min=61)
        self.assertLess(reduced, 180)
        self.assertGreaterEqual(reduced, 61)
        self.assertEqual(gpu_fan.calculate_rpm_limited_pwm(180, 220, 1950, 2000), 180)
        self.assertEqual(gpu_fan.calculate_rpm_limited_pwm(180, 220, 1800, 2000), 180)
        self.assertEqual(gpu_fan.calculate_rpm_limited_pwm(180, 150, 1800, 2000), 150)

    def test_high_temperature_never_overrides_user_rpm_ceiling(self):
        self.assertLess(
            gpu_fan.calculate_rpm_limited_pwm(180, 255, 2600, 2000),
            180,
        )
        self.assertEqual(
            gpu_fan.calculate_rpm_limited_pwm(180, 255, 1800, 2000),
            180,
        )

    def test_rpm_ceiling_requires_live_tachometer_feedback(self):
        self.assertEqual(gpu_fan.calculate_rpm_limited_pwm(100, 150, 1200, None), 150)
        for rpm in (None, 0, -1):
            with self.subTest(rpm=rpm):
                with self.assertRaises(gpu_fan.GPUFanError):
                    gpu_fan.calculate_rpm_limited_pwm(100, 150, rpm, 1200)

    def test_rpm_limit_defaults_to_driver_maximum_and_never_exceeds_it(self):
        telemetry = {"fan_min_rpm": 1100, "fan_max_rpm": 3500}
        self.assertEqual(gpu_fan.resolve_max_rpm(None, telemetry), 3500)
        self.assertEqual(gpu_fan.resolve_max_rpm(4000, telemetry), 3500)
        self.assertEqual(gpu_fan.resolve_max_rpm(700, telemetry), 1100)
        self.assertEqual(gpu_fan.minimum_configurable_rpm({"fan_max_rpm": 3500}), 1750)
        self.assertIsNone(gpu_fan.resolve_max_rpm(2500, {"fan_max_rpm": None}))

    def test_pwm_ramps_up_at_high_temperature_without_forcing_full_pwm(self):
        self.assertEqual(gpu_fan.calculate_next_pwm(80, 180, 85.0, 84.0), 112)
        self.assertEqual(gpu_fan.calculate_next_pwm(180, 200, 90.0, 89.0), 212)

    def test_pwm_ramps_down_gradually_after_cooling_or_stable_temperature(self):
        self.assertEqual(gpu_fan.calculate_next_pwm(180, 100, 65.0, 65.0), 172)

    def test_pwm_does_not_ramp_down_while_temperature_is_rising(self):
        self.assertEqual(gpu_fan.calculate_next_pwm(180, 100, 66.0, 65.0), 180)

    def test_pwm_hysteresis_holds_small_target_changes(self):
        self.assertEqual(gpu_fan.calculate_next_pwm(130, 125, 60.0, 60.0), 130)

class GPUFanHwmonTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.device = root / "card1" / "device"
        self.hwmon = self.device / "hwmon" / "hwmon1"
        self.hwmon.mkdir(parents=True)
        (self.device / "vendor").write_text("0x1002", encoding="ascii")
        (self.hwmon / "name").write_text("amdgpu", encoding="ascii")
        self.pwm = self.hwmon / "pwm1"
        self.mode = self.hwmon / "pwm1_enable"
        self.pwm.write_text("87", encoding="ascii")
        self.mode.write_text("2", encoding="ascii")
        (self.hwmon / "pwm1_min").write_text("0", encoding="ascii")
        (self.hwmon / "pwm1_max").write_text("255", encoding="ascii")
        (self.hwmon / "fan1_input").write_text("2081", encoding="ascii")
        (self.hwmon / "fan1_min").write_text("1100", encoding="ascii")
        (self.hwmon / "fan1_max").write_text("3500", encoding="ascii")
        for index, label, value in (
            (1, "edge", 58000),
            (2, "junction", 61000),
            (3, "mem", 68000),
        ):
            (self.hwmon / f"temp{index}_label").write_text(label, encoding="ascii")
            (self.hwmon / f"temp{index}_input").write_text(str(value), encoding="ascii")
        self.ai_root = root / "AI"
        self.expected_glob = str(self.hwmon / "pwm1")
        self.glob_patch = mock.patch.object(gpu_fan.glob, "glob", return_value=[self.expected_glob])
        self.glob_patch.start()

    def tearDown(self):
        self.glob_patch.stop()
        self.temporary.cleanup()

    def test_status_maps_edge_junction_memory_and_uses_hottest_sensor(self):
        result = gpu_fan.status()
        self.assertTrue(result["supported"])
        self.assertEqual(result["sensors"], {"edge": 58.0, "junction": 61.0, "memory": 68.0})
        self.assertEqual(result["control_temp_c"], 68.0)
        self.assertEqual(result["control_sensor"], "memory")
        self.assertEqual(result["fan_rpm"], 2081)
        self.assertEqual(result["fan_min_rpm"], 1100)
        self.assertEqual(result["fan_max_rpm"], 3500)
        self.assertEqual(gpu_fan.minimum_configurable_rpm(result), 1100)
        self.assertEqual(result["mode"], 2)

    def test_initial_pwm_is_clamped_to_the_driver_advertised_minimum(self):
        self.pwm.write_text("145", encoding="ascii")
        (self.hwmon / "pwm1_min").write_text("140", encoding="ascii")
        gpu_fan._begin_control("balanced", self.ai_root)
        self.assertGreaterEqual(int(self.pwm.read_text(encoding="ascii")), 140)
        gpu_fan.restore(self.ai_root)
    def test_begin_control_switches_only_after_saving_original_driver_mode(self):
        candidate, original = gpu_fan._begin_control("balanced", self.ai_root)
        self.assertEqual(original["original_mode"], 2)
        self.assertEqual(self.mode.read_text(encoding="ascii"), "1")
        self.assertEqual(int(self.pwm.read_text(encoding="ascii")), gpu_fan.calculate_pwm(68.0, "balanced"))
        state_path = gpu_fan._state_path(self.ai_root)
        self.assertTrue(state_path.is_file())
        self.assertEqual(json.loads(state_path.read_text(encoding="utf-8"))["original_mode"], 2)
        self.assertEqual(candidate["device"].resolve(), self.device.resolve())

    def test_restore_returns_driver_to_automatic_mode_and_removes_lease(self):
        gpu_fan._begin_control("balanced", self.ai_root)
        result = gpu_fan.restore(self.ai_root)
        self.assertTrue(result["restored"])
        self.assertEqual(result["mode"], 2)
        self.assertEqual(self.mode.read_text(encoding="ascii"), "2")
        self.assertFalse(gpu_fan._state_path(self.ai_root).exists())

    def test_restore_does_not_override_external_mode_change(self):
        gpu_fan._begin_control("balanced", self.ai_root)
        self.mode.write_text("2", encoding="ascii")
        result = gpu_fan.restore(self.ai_root)
        self.assertFalse(result["restored"])
        self.assertEqual(self.mode.read_text(encoding="ascii"), "2")

    def test_manual_mode_conflict_is_not_taken_over(self):
        self.mode.write_text("1", encoding="ascii")
        with self.assertRaises(gpu_fan.GPUFanError) as error:
            gpu_fan._begin_control("balanced", self.ai_root)
        self.assertEqual(str(error.exception), "gpu_fan_manual_control_conflict")
        self.assertFalse(gpu_fan._state_path(self.ai_root).exists())

    def test_run_controller_restores_driver_automatic_mode_after_stop(self):
        class StopAfterTwoSamples(__import__("threading").Event):
            def __init__(self):
                super().__init__()
                self.samples = 0
            def wait(self, timeout=None):
                self.samples += 1
                if self.samples >= 2:
                    self.set()
                return self.is_set()

        stop = StopAfterTwoSamples()
        with mock.patch.object(gpu_fan, "_systemd_notify"):
            gpu_fan.run_controller("balanced", ai_root=self.ai_root, stop_event=stop, sample_interval=0)
        self.assertEqual(self.mode.read_text(encoding="ascii"), "2")
        self.assertFalse(gpu_fan._state_path(self.ai_root).exists())
    def test_non_amd_hwmon_is_not_selected(self):
        (self.device / "vendor").write_text("0x10de", encoding="ascii")
        self.assertIsNone(gpu_fan._candidate())


if __name__ == "__main__":
    unittest.main(verbosity=2)
