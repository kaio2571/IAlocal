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
            values = [gpu_fan.calculate_curve_level(value, profile) for value in temperatures]
            self.assertTrue(all(1 <= value <= 255 for value in values))
            self.assertEqual(values, sorted(values))
        for temperature in temperatures:
            quiet = gpu_fan.calculate_curve_level(temperature, "quiet")
            balanced = gpu_fan.calculate_curve_level(temperature, "balanced")
            cooling = gpu_fan.calculate_curve_level(temperature, "cooling")
            self.assertLessEqual(quiet, balanced)
            self.assertLessEqual(balanced, cooling)

    def test_invalid_profile_and_temperature_are_rejected(self):
        for temperature in (True, -1, 126, "80", float("nan")):
            with self.subTest(temperature=temperature):
                with self.assertRaises(ValueError):
                    gpu_fan.calculate_curve_level(temperature, "balanced")
        with self.assertRaises(ValueError):
            gpu_fan.calculate_curve_level(70, "turbo")
        with self.assertRaises(ValueError):
            gpu_fan.calculate_curve_level(70, [])

    def test_high_temperature_uses_maximum_curve_level(self):
        self.assertEqual(gpu_fan.calculate_curve_level(92, "quiet"), 255)
        self.assertEqual(gpu_fan.calculate_curve_level(100, "cooling"), 255)


class GPURpmRampTests(unittest.TestCase):
    def test_rpm_target_ramps_up_in_bounded_steps(self):
        self.assertEqual(
            gpu_fan.calculate_next_target_rpm(2000, 3000, 70.0, 69.0, 3500),
            2250,
        )

    def test_critical_temperature_uses_guarded_driver_ceiling_not_full_pwm(self):
        self.assertEqual(
            gpu_fan.calculate_next_target_rpm(2000, 3500, 90.0, 89.0, 3500),
            3395,
        )

    def test_rpm_target_ramps_down_after_cooling_or_stable_temperature(self):
        self.assertEqual(
            gpu_fan.calculate_next_target_rpm(3000, 2000, 65.0, 65.0, 3500),
            2895,
        )

    def test_rpm_target_does_not_ramp_down_while_temperature_is_rising(self):
        self.assertEqual(
            gpu_fan.calculate_next_target_rpm(3000, 2000, 66.0, 65.0, 3500),
            3000,
        )

    def test_rpm_ramp_clamps_existing_target_below_driver_ceiling(self):
        self.assertEqual(
            gpu_fan.calculate_next_target_rpm(3450, 4000, 70.0, 70.0, 3500),
            3395,
        )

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
        self.target = self.hwmon / "fan1_target"
        self.pwm.write_text("87", encoding="ascii")
        self.mode.write_text("2", encoding="ascii")
        self.target.write_text("2081", encoding="ascii")
        (self.hwmon / "pwm1_min").write_text("0", encoding="ascii")
        (self.hwmon / "pwm1_max").write_text("255", encoding="ascii")
        (self.hwmon / "fan1_input").write_text("2081", encoding="ascii")
        (self.hwmon / "fan1_min").write_text("0", encoding="ascii")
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
        self.assertEqual(result["fan_min_rpm"], 0)
        self.assertEqual(result["fan_max_rpm"], 3500)
        self.assertEqual(result["fan_target_rpm"], 2081)
        self.assertTrue(result["fan_target_writable"])
        self.assertTrue(result["rpm_limit_enforced"])
        self.assertEqual(result["control_method"], "driver_rpm_target")
        self.assertEqual(result["mode"], 2)

    def test_rpm_target_uses_live_calibration_and_stays_below_driver_limit(self):
        calibration = 2081 / 87
        target = gpu_fan.calculate_target_rpm(
            68.0,
            "balanced",
            3500,
            calibration_rpm_per_pwm=calibration,
        )
        self.assertGreater(target, 2081)
        self.assertLessEqual(target, 3395)

        critical = gpu_fan.calculate_target_rpm(
            95.0,
            "cooling",
            3500,
            calibration_rpm_per_pwm=calibration,
        )
        self.assertEqual(critical, 3395)

    def test_rpm_target_rejects_missing_or_invalid_driver_limit(self):
        for value in (0, -1, True, None):
            with self.subTest(fan_max_rpm=value):
                with self.assertRaises(ValueError):
                    gpu_fan.calculate_target_rpm(70, "balanced", value)

    def test_rpm_clamp_never_returns_more_than_driver_ceiling(self):
        self.assertEqual(
            gpu_fan._bounded_rpm(4000, {"fan_min_rpm": 0, "fan_max_rpm": 3500}),
            3395,
        )
    def test_begin_control_switches_only_after_saving_original_driver_mode(self):
        candidate, original = gpu_fan._begin_control("balanced", self.ai_root)
        self.assertEqual(original["original_mode"], 2)
        self.assertEqual(original["original_target_rpm"], 2081)
        self.assertEqual(self.mode.read_text(encoding="ascii"), "1")
        self.assertEqual(self.target.read_text(encoding="ascii"), str(original["initial_target_rpm"]))
        self.assertLessEqual(int(self.target.read_text(encoding="ascii")), 3395)
        self.assertEqual(self.pwm.read_text(encoding="ascii"), "87")
        state_path = gpu_fan._state_path(self.ai_root)
        self.assertTrue(state_path.is_file())
        saved = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["original_mode"], 2)
        self.assertEqual(saved["original_target_rpm"], 2081)
        self.assertEqual(candidate["device"].resolve(), self.device.resolve())

    def test_restore_returns_driver_to_automatic_mode_and_removes_lease(self):
        gpu_fan._begin_control("balanced", self.ai_root)
        result = gpu_fan.restore(self.ai_root)
        self.assertTrue(result["restored"])
        self.assertTrue(result["target_restored"])
        self.assertEqual(result["mode"], 2)
        self.assertEqual(self.mode.read_text(encoding="ascii"), "2")
        self.assertEqual(self.target.read_text(encoding="ascii"), "2081")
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
        self.assertEqual(self.pwm.read_text(encoding="ascii"), "87")
        self.assertEqual(self.target.read_text(encoding="ascii"), "2081")
        self.assertFalse(gpu_fan._state_path(self.ai_root).exists())

    def test_tachometer_failure_never_forces_full_pwm(self):
        import threading

        self.hwmon.joinpath("fan1_input").write_text("0", encoding="ascii")
        with mock.patch.object(gpu_fan, "_systemd_notify"):
            with self.assertRaises(gpu_fan.GPUFanError) as error:
                gpu_fan.run_controller(
                    "balanced",
                    ai_root=self.ai_root,
                    stop_event=threading.Event(),
                    sample_interval=0,
                )
        self.assertEqual(str(error.exception), "gpu_fan_tachometer_unresponsive")
        self.assertEqual(self.pwm.read_text(encoding="ascii"), "87")
        self.assertEqual(self.mode.read_text(encoding="ascii"), "2")
    def test_permission_helper_grants_rpm_target_without_pwm_write_access(self):
        helper = Path(__file__).resolve().parents[1] / "configure-gpu-power-permissions.sh"
        content = helper.read_text(encoding="utf-8")
        self.assertIn("fan1_target", content)
        self.assertIn("pwm1_enable", content)
        self.assertIn('chgrp root /sys%p/pwm1', content)
        self.assertIn('chmod 0644 /sys%p/pwm1', content)
        self.assertNotIn('chgrp ialocal-gpu /sys%p/pwm1', content)
        self.assertNotIn('chmod 0660 /sys%p/pwm1', content)
        self.assertNotIn("hwmon*/pwm1 ", content)

    def test_missing_driver_rpm_limit_disables_fan_control(self):
        (self.hwmon / "fan1_max").unlink()
        self.assertFalse(gpu_fan.status()["supported"])

    def test_missing_tachometer_disables_fan_control(self):
        (self.hwmon / "fan1_input").unlink()
        result = gpu_fan.status()
        self.assertFalse(result["supported"])
        self.assertFalse(result["rpm_limit_enforced"])

    def test_non_amd_hwmon_is_not_selected(self):
        (self.device / "vendor").write_text("0x10de", encoding="ascii")
        self.assertIsNone(gpu_fan._candidate())


if __name__ == "__main__":
    unittest.main(verbosity=2)
