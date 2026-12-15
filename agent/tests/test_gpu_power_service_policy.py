import re
import unittest
from pathlib import Path


AGENT_DIR = Path(__file__).resolve().parents[1]
INSTALLER = (AGENT_DIR / "install.sh").read_text(encoding="utf-8")
PERMISSION_SETUP = (AGENT_DIR / "configure-gpu-power-permissions.sh").read_text(encoding="utf-8")
README = (AGENT_DIR / "README.md").read_text(encoding="utf-8")


class GpuPowerSystemdPolicyTests(unittest.TestCase):
    def test_agent_service_keeps_hardening_without_masking_the_udev_acl(self):
        match = re.search(
            r'cat > "\$AGENT_SERVICE" <<EOF\n(.*?)\nEOF',
            INSTALLER,
            re.DOTALL,
        )
        self.assertIsNotNone(match, "installer must generate the Agent user service")
        service = match.group(1)

        # The feature needs the host's normal sysfs DAC checks to remain visible.
        self.assertIn("ProtectKernelTunables=no", service)
        self.assertNotRegex(service, r"(?m)^ProtectKernelTunables=yes$")
        self.assertIn("NoNewPrivileges=yes", service)
        self.assertIn("ProtectSystem=strict", service)
        self.assertIn("ProtectHome=read-only", service)
        self.assertIn("ProtectKernelModules=yes", service)
        self.assertIn("ProtectControlGroups=yes", service)
        self.assertIn("RestrictSUIDSGID=yes", service)
        self.assertIn("LockPersonality=yes", service)
        self.assertIn("UMask=0077", service)

        # This remains a user unit; it is not switched to root or given capabilities.
        self.assertIn('SERVICE_DIR="$CONFIG_BASE/systemd/user"', INSTALLER)
        self.assertIn("systemctl --user daemon-reload", INSTALLER)
        self.assertNotRegex(service, r"(?m)^User=root$")
        self.assertNotIn("CAP_SYS_ADMIN", service)

        # No broad /sys write exception is introduced.
        rw_paths = next(line for line in service.splitlines() if line.startswith("ReadWritePaths="))
        self.assertNotRegex(rw_paths, r"(?:^|\s)-?/sys(?:/|\s|$)")

    def test_udev_grants_only_rpm_target_and_power_cap_write_access(self):
        rule_match = re.search(
            r'cat > "\$RULE" <<\x27EOF\x27\n(.*?)\nEOF',
            PERMISSION_SETUP,
            re.DOTALL,
        )
        self.assertIsNotNone(rule_match, "permission setup must install one udev rule")
        rule = rule_match.group(1)

        self.assertIn('SUBSYSTEM=="hwmon"', rule)
        self.assertIn('ATTR{name}=="amdgpu"', rule)
        self.assertIn('ATTRS{vendor}=="0x1002"', rule)
        self.assertIn('RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/power1_cap"', rule)
        self.assertIn('RUN+="/usr/bin/chmod 0660 /sys%p/power1_cap"', rule)
        self.assertIn('RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/pwm1_enable"', rule)
        self.assertIn('RUN+="/usr/bin/chmod 0660 /sys%p/pwm1_enable"', rule)
        self.assertIn('RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/fan1_target"', rule)
        self.assertIn('RUN+="/usr/bin/chmod 0660 /sys%p/fan1_target"', rule)
        self.assertIn('RUN+="/usr/bin/chgrp root /sys%p/pwm1"', rule)
        self.assertIn('RUN+="/usr/bin/chmod 0644 /sys%p/pwm1"', rule)
        self.assertNotIn('RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/pwm1"', rule)
        self.assertNotIn('RUN+="/usr/bin/chmod 0660 /sys%p/pwm1"', rule)

        self.assertIn('usermod -aG "$GROUP" "$TARGET_USER"', PERMISSION_SETUP)
        self.assertIn('chgrp "$GROUP" "$control"', PERMISSION_SETUP)
        self.assertIn('chmod 0660 "$control"', PERMISSION_SETUP)
        self.assertIn("/sys/class/drm/card*/device/hwmon/hwmon*/power1_cap", PERMISSION_SETUP)
        self.assertIn("/sys/class/drm/card*/device/hwmon/hwmon*/pwm1_enable", PERMISSION_SETUP)
        self.assertIn("/sys/class/drm/card*/device/hwmon/hwmon*/fan1_target", PERMISSION_SETUP)
        self.assertIn("/sys/class/drm/card*/device/hwmon/hwmon*/pwm1", PERMISSION_SETUP)
        self.assertNotRegex(PERMISSION_SETUP, r"power1_cap_(?:min|max)")

    def test_fan_controller_is_a_separate_hardened_user_service_with_restore_hook(self):
        match = re.search(
            r'cat > "\$GPU_FAN_SERVICE" <<EOF\n(.*?)\nEOF',
            INSTALLER,
            re.DOTALL,
        )
        self.assertIsNotNone(match, "installer must generate the dedicated fan controller service")
        service = match.group(1)
        self.assertIn("Type=notify", service)
        self.assertIn("WatchdogSec=15", service)
        self.assertIn("ialocal-gpu-fan.service", INSTALLER)
        self.assertIn("gpu_fan.py\" --run", service)
        self.assertIn("gpu_fan.py\" --restore", service)
        self.assertIn("ProtectSystem=strict", service)
        self.assertIn("ProtectHome=read-only", service)
        self.assertIn("NoNewPrivileges=yes", service)
        self.assertIn("ProtectKernelTunables=no", service)
        self.assertNotRegex(service, r"(?m)^User=root$")
        rw_paths = next(line for line in service.splitlines() if line.startswith("ReadWritePaths="))
        self.assertNotRegex(rw_paths, r"(?:^|\s)-?/sys(?:/|\s|$)")
    def test_documentation_explains_the_systemd_and_dac_boundary(self):
        self.assertIn("ProtectKernelTunables=no", README)
        self.assertIn("NoNewPrivileges=yes", README)
        self.assertIn("kernel's ordinary DAC permissions", README)
        self.assertIn("power1_cap`, `pwm1_enable` e `fan1_target`", README)


if __name__ == "__main__":
    unittest.main()
