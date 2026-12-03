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
SUBSYSTEM=="hwmon", ATTR{name}=="amdgpu", ATTRS{vendor}=="0x1002", RUN+="/usr/bin/chgrp ialocal-gpu /sys%p/power1_cap", RUN+="/usr/bin/chmod 0660 /sys%p/power1_cap"
EOF
chmod 0644 "$RULE"

shopt -s nullglob
for cap in /sys/class/drm/card*/device/hwmon/hwmon*/power1_cap; do
  device="$(dirname "$(dirname "$(dirname "$cap")")")"
  if [[ -r "$device/vendor" && "$(cat "$device/vendor")" == "0x1002" ]]; then
    chgrp "$GROUP" "$cap"
    chmod 0660 "$cap"
  fi
done

udevadm control --reload-rules
udevadm trigger --subsystem-match=hwmon
echo "Permissão configurada para AMDGPU. Encerre a sessão e entre novamente para ativar o grupo $GROUP."
