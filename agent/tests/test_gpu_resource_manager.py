from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gpu_resource_manager as gpu


class GpuResourceManagerTests(unittest.TestCase):
    def test_read_snapshot_reports_amd_vram_and_gpu_busy(self):
        with tempfile.TemporaryDirectory() as temporary:
            device = Path(temporary) / "card0" / "device"
            device.mkdir(parents=True)
            (device / "vendor").write_text("0x1002\n", encoding="ascii")
            (device / "product_name").write_text("Navi 10\n", encoding="ascii")
            (device / "mem_info_vram_total").write_text(str(8 * 1024**3), encoding="ascii")
            (device / "mem_info_vram_used").write_text(str(5 * 1024**3), encoding="ascii")
            (device / "gpu_busy_percent").write_text("73\n", encoding="ascii")
            result = gpu.read_snapshot(temporary)
        self.assertTrue(result["detected"])
        self.assertTrue(result["telemetry_available"])
        self.assertEqual(result["vram_total_bytes"], 8 * 1024**3)
        self.assertEqual(result["vram_used_bytes"], 5 * 1024**3)
        self.assertEqual(result["vram_available_bytes"], 3 * 1024**3)
        self.assertEqual(result["gpu_busy_percent"], 73)
        self.assertEqual(result["target_vram_bytes"], int(8 * 1024**3 * 0.8))
        self.assertEqual(result["planned_additional_vram_bytes"], int(8 * 1024**3 * 0.8) - 5 * 1024**3)

    def test_read_snapshot_reports_memory_clocks_power_and_fan(self):
        with tempfile.TemporaryDirectory() as temporary:
            device = Path(temporary) / "card1" / "device"
            hwmon = device / "hwmon" / "hwmon0"
            hwmon.mkdir(parents=True)
            for name, value in {
                "vendor": "0x1002", "mem_info_vram_total": str(8 * 1024**3),
                "mem_info_vram_used": str(7 * 1024**3),
                "mem_info_vis_vram_total": str(8 * 1024**3),
                "mem_info_vis_vram_used": str(7 * 1024**3),
                "mem_info_gtt_total": str(8 * 1024**3),
                "mem_info_gtt_used": str(1080 * 1024**2),
                "pp_dpm_sclk": "0: 300Mhz\n1: 800Mhz *\n2: 2100Mhz\n",
                "pp_dpm_mclk": "0: 100Mhz\n1: 500Mhz\n2: 875Mhz *\n",
            }.items():
                (device / name).write_text(value, encoding="ascii")
            (hwmon / "power1_average").write_text("46000000", encoding="ascii")
            (hwmon / "fan1_input").write_text("2329", encoding="ascii")
            result = gpu.read_snapshot(temporary)
        card = result["devices"][0]
        self.assertEqual(card["vram_visible_available_bytes"], 1024**3)
        self.assertEqual(card["gtt_used_bytes"], 1080 * 1024**2)
        self.assertEqual(card["gpu_clock_mhz"], 800)
        self.assertEqual(card["memory_clock_mhz"], 875)
        self.assertEqual(card["power_w"], 46.0)
        self.assertEqual(card["fan_rpm"], 2329)
        self.assertEqual(result["gtt_used_bytes"], 1080 * 1024**2)

    def test_read_snapshot_reports_labelled_amd_temperatures(self):
        with tempfile.TemporaryDirectory() as temporary:
            device = Path(temporary) / "card0" / "device"
            hwmon = device / "hwmon" / "hwmon0"
            hwmon.mkdir(parents=True)
            (device / "vendor").write_text("0x1002\n", encoding="ascii")
            (device / "mem_info_vram_total").write_text(str(8 * 1024**3), encoding="ascii")
            (device / "mem_info_vram_used").write_text(str(4 * 1024**3), encoding="ascii")
            (hwmon / "temp1_label").write_text("edge\n", encoding="ascii")
            (hwmon / "temp1_input").write_text("69000\n", encoding="ascii")
            (hwmon / "temp2_label").write_text("junction\n", encoding="ascii")
            (hwmon / "temp2_input").write_text("102000\n", encoding="ascii")
            (hwmon / "temp3_label").write_text("mem\n", encoding="ascii")
            (hwmon / "temp3_input").write_text("84000\n", encoding="ascii")
            result = gpu.read_snapshot(temporary)
        self.assertEqual(result["temperatures_celsius"]["edge"], 69.0)
        self.assertEqual(result["temperatures_celsius"]["junction"], 102.0)
        self.assertEqual(result["temperatures_celsius"]["memory"], 84.0)

    def test_read_snapshot_rejects_invalid_counters(self):
        with tempfile.TemporaryDirectory() as temporary:
            device = Path(temporary) / "card0" / "device"
            device.mkdir(parents=True)
            (device / "vendor").write_text("0x1002\n", encoding="ascii")
            (device / "mem_info_vram_total").write_text("bad", encoding="ascii")
            (device / "mem_info_vram_used").write_text("-10", encoding="ascii")
            (device / "gpu_busy_percent").write_text("101", encoding="ascii")
            result = gpu.read_snapshot(temporary)
        self.assertFalse(result["telemetry_available"])
        self.assertIsNone(result["gpu_busy_percent"])

    def test_ollama_requests_maximum_layers_when_gpu_is_detected(self):
        self.assertEqual(gpu.ollama_inference_options({"detected": True}), {"num_gpu": -1})

    def test_ollama_does_not_force_more_gpu_offload_above_thermal_guard(self):
        self.assertEqual(
            gpu.ollama_inference_options({
                "detected": True,
                "temperatures_celsius": {"junction": 102.0},
            }),
            {},
        )
        self.assertEqual(
            gpu.ollama_inference_options({
                "detected": True,
                "temperatures_celsius": {"edge": 88.0},
            }),
            {},
        )

    def test_sampler_summary_reports_junction_temperature_peak(self):
        samples = [
            {
                "detected": True,
                "gpu_busy_percent": 70,
                "vram_used_bytes": 4,
                "vram_total_bytes": 8,
                "temperatures_celsius": {"edge": 68.0, "junction": 94.0, "memory": 80.0},
            },
            {
                "detected": True,
                "gpu_busy_percent": 90,
                "vram_used_bytes": 5,
                "vram_total_bytes": 8,
                "temperatures_celsius": {"edge": 72.0, "junction": 102.0, "memory": 84.0},
            },
        ]
        sampler = gpu.TelemetrySampler(snapshot_reader=lambda: samples.pop(0), interval_seconds=0.1)
        sampler.sample(force=True)
        sampler.sample(force=True)
        summary = sampler.summary()
        self.assertEqual(summary["temperature_peak_celsius"]["edge"], 72.0)
        self.assertEqual(summary["temperature_peak_celsius"]["junction"], 102.0)
        self.assertEqual(summary["temperature_peak_celsius"]["memory"], 84.0)

    def test_sampler_summary_reports_gtt_clock_power_and_fan_peaks(self):
        samples = [
            {"detected": True, "gtt_used_bytes": 100, "gtt_total_bytes": 200,
             "gpu_clock_mhz": 800, "memory_clock_mhz": 875, "power_w": 46.0, "fan_rpm": 2329},
            {"detected": True, "gtt_used_bytes": 150, "gtt_total_bytes": 200,
             "gpu_clock_mhz": 2100, "memory_clock_mhz": 875, "power_w": 117.0, "fan_rpm": 3500},
        ]
        sampler = gpu.TelemetrySampler(snapshot_reader=lambda: samples.pop(0), interval_seconds=0.1)
        sampler.sample(force=True)
        sampler.sample(force=True)
        summary = sampler.summary()
        self.assertEqual(summary["gtt_peak_used_bytes"], 150)
        self.assertEqual(summary["gtt_peak_occupancy_percent"], 75.0)
        self.assertEqual(summary["gpu_clock_mhz_max"], 2100)
        self.assertEqual(summary["memory_clock_mhz_min"], 875)
        self.assertEqual(summary["power_peak_w"], 117.0)
        self.assertEqual(summary["fan_peak_rpm"], 3500)

    def test_sampler_start_stop_collects_read_only_gpu_samples(self):
        import time
        calls = []
        sampler = gpu.TelemetrySampler(
            snapshot_reader=lambda: calls.append(True) or {
                "detected": True, "gpu_busy_percent": 72,
                "vram_used_bytes": 5, "vram_total_bytes": 8,
            },
            interval_seconds=0.1,
        )
        sampler.start()
        time.sleep(0.03)
        summary = sampler.stop()
        self.assertTrue(summary["available"])
        self.assertGreaterEqual(summary["sample_count"], 2)
        self.assertGreaterEqual(len(calls), 2)
        self.assertEqual(summary["gpu_busy_peak_percent"], 72)

    def test_ollama_keeps_default_placement_when_gpu_is_not_detected(self):
        self.assertEqual(gpu.ollama_inference_options({"detected": False}), {})

    def test_ollama_model_placement_reports_real_vram_fraction(self):
        result = gpu.model_placement(
            {"models": [
                {"name": "other:latest", "size": 10, "size_vram": 10},
                {"name": "gemma:latest", "size": 8 * 1024**3, "size_vram": 6 * 1024**3},
            ]},
            "gemma:latest",
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["gpu_offload_percent"], 75.0)
        self.assertEqual(result["host_resident_percent"], 25.0)
        self.assertEqual(result["model_vram_bytes"], 6 * 1024**3)
        self.assertEqual(
            result["interpretation"],
            "model_weight_residency_not_compute_utilization",
        )

    def test_ollama_model_placement_does_not_guess_when_api_omits_vram(self):
        result = gpu.model_placement(
            {"models": [{"name": "gemma:latest", "size": 100}]},
            "gemma:latest",
        )
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "invalid_ollama_placement")

    def test_model_not_resident_is_not_reported_as_cpu_execution(self):
        result = gpu.model_placement({"models": []}, "gemma:latest")
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "model_not_resident")

    def test_sampler_treats_telemetry_failure_as_unavailable_without_raising(self):
        sampler = gpu.TelemetrySampler(
            snapshot_reader=lambda: (_ for _ in ()).throw(PermissionError("sysfs denied")),
        )
        result = sampler.sample(force=True)
        self.assertFalse(result["detected"])
        self.assertEqual(result["telemetry_error"], "PermissionError")
        self.assertEqual(sampler.summary()["sample_count"], 1)

    def test_sampler_throttles_reads_and_computes_peak_and_mean(self):
        now = [0.0]
        snapshots = [
            {"detected": True, "gpu_busy_percent": 30, "vram_used_bytes": 4, "vram_total_bytes": 8},
            {"detected": True, "gpu_busy_percent": 90, "vram_used_bytes": 7, "vram_total_bytes": 8},
        ]
        def read():
            return snapshots.pop(0)
        sampler = gpu.TelemetrySampler(snapshot_reader=read, interval_seconds=0.75, clock=lambda: now[0])
        sampler.sample(force=True)
        self.assertIsNone(sampler.sample())
        now[0] = 0.8
        sampler.sample()
        result = sampler.summary()
        self.assertEqual(result["sample_count"], 2)
        self.assertEqual(result["gpu_busy_peak_percent"], 90)
        self.assertEqual(result["gpu_busy_mean_percent"], 60.0)
        self.assertEqual(result["vram_peak_used_bytes"], 7)
        self.assertEqual(result["vram_peak_occupancy_percent"], 87.5)


if __name__ == "__main__":
    unittest.main()
