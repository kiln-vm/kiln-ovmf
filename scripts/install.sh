#!/usr/bin/env bash
# Install kiln-ovmf universal firmware into /etc/qemu/ and register a
# priority-40 QEMU firmware descriptor so Kiln picks it up automatically.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC_DIR="${1:-$REPO_DIR/dist}"
FORCE_VARS="${FORCE_VARS:-0}"

CODE_SRC="$SRC_DIR/OVMF_CODE.secboot.4m.fd"
VARS_SRC="$SRC_DIR/OVMF_VARS.secboot.4m.fd"

if [ ! -f "$CODE_SRC" ]; then
  echo "ERROR: $CODE_SRC not found. Run scripts/build.sh first or pass artifact directory." >&2
  exit 1
fi

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: run with sudo: sudo $0 [dist-dir]" >&2
  exit 1
fi

install -Dm644 "$CODE_SRC" /etc/qemu/OVMF_CODE.secboot.4m.fd

if [ -f "$VARS_SRC" ] && { [ ! -f /etc/qemu/OVMF_VARS.secboot.4m.fd ] || [ "$FORCE_VARS" = "1" ]; }; then
  install -Dm644 "$VARS_SRC" /etc/qemu/OVMF_VARS.secboot.4m.fd
fi

if [ ! -f /etc/qemu/OVMF_VARS.secboot.4m.fd ]; then
  echo "ERROR: /etc/qemu/OVMF_VARS.secboot.4m.fd does not exist and $VARS_SRC was not found." >&2
  exit 1
fi

mkdir -p /etc/qemu/firmware
cat > /etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json <<'EOF'
{
    "description": "x64 UEFI for x86_64 (kiln-ovmf dynamic OEM), with Secure Boot (enrolled Microsoft keys) and SMM, 4MB FD",
    "interface-types": ["uefi"],
    "mapping": {
        "device": "flash",
        "executable": {
            "filename": "/etc/qemu/OVMF_CODE.secboot.4m.fd",
            "format": "raw"
        },
        "nvram-template": {
            "filename": "/etc/qemu/OVMF_VARS.secboot.4m.fd",
            "format": "raw"
        }
    },
    "targets": [
        {
            "architecture": "x86_64",
            "machines": ["pc-q35-*"]
        }
    ],
    "features": [
        "acpi-s3",
        "acpi-s4",
        "amd-sev",
        "enrolled-keys",
        "requires-smm",
        "secure-boot",
        "verbose-dynamic"
    ],
    "tags": []
}
EOF
chmod 0644 /etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json

echo "Installed kiln-ovmf to /etc/qemu/OVMF_CODE.secboot.4m.fd"
echo "Descriptor written to /etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json"
