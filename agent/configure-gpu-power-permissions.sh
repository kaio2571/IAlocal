#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Execute com sudo: sudo bash $0"
  exit 1
fi

TARGET_USER="${SUDO_USER:-}"
if [[ -z "$TARGET_USER" || "$TARGET_USER" == "root" ]]; then
  echo "Não foi possível identificar o usuário que deve receber a permissão."
  exit 1
fi

GROUP="ialocal-gpu"
RULE="/etc/udev/rules.d/70-ialocal-amdgpu-power-cap.rules"

getent group "$GROUP" >/dev/null || groupadd --system "$GROUP"
usermod -aG "$GROUP" "$TARGET_USER"

install -d -m 0755 /etc/udev/rules.d
cat > "$RULE" <<'EOF'
SUBSYSTEM=="hwmon", ATTR{name}=="amdgpu", ATTRS{vendor}=="0x1002", RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/power1_cap", RUN+="/usr/bin/chmod 0660 /sys%p/power1_cap", RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/pwm1_enable", RUN+="/usr/bin/chmod 0660 /sys%p/pwm1_enable", RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/fan1_target", RUN+="/usr/bin/chmod 0660 /sys%p/fan1_target", RUN+="/usr/bin/chgrp root /sys%p/pwm1", RUN+="/usr/bin/chmod 0644 /sys%p/pwm1"
EOF
chmod 0644 "$RULE"

shopt -s nullglob
for control in /sys/class/drm/card*/device/hwmon/hwmon*/power1_cap /sys/class/drm/card*/device/hwmon/hwmon*/pwm1_enable /sys/class/drm/card*/device/hwmon/hwmon*/fan1_target; do
  [[ -f "$control" ]] || continue
  device="$(dirname "$(dirname "$(dirname "$control")")")"
  if [[ -r "$device/vendor" && "$(cat "$device/vendor")" == "0x1002" ]]; then
    chgrp "$GROUP" "$control"
    chmod 0660 "$control"
  fi
done

# Revoke the write access granted by older IAlocal releases. AMDGPU pwm1
# returns to the kernel's standard root-owned, read-only sysfs permissions.
for control in /sys/class/drm/card*/device/hwmon/hwmon*/pwm1; do
  [[ -f "$control" ]] || continue
  device="$(dirname "$(dirname "$(dirname "$control")")")"
  if [[ -r "$device/vendor" && "$(cat "$device/vendor")" == "0x1002" ]]; then
    chgrp root "$control"
    chmod 0644 "$control"
  fi
done

udevadm control --reload-rules
udevadm trigger --subsystem-match=hwmon
echo "Permissão configurada para AMDGPU: power cap, modo de ventoinha e alvo de rotação em RPM (sem escrita em pwm1). Encerre a sessão e entre novamente para ativar o grupo $GROUP."
