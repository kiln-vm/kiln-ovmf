#!/usr/bin/env bash
# Portable build script for kiln-ovmf universal dynamic OEM OVMF firmware.
# Works on Arch/CachyOS, Ubuntu/Debian, Fedora, and any x86_64 Linux host.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

EDK2_TAG="${EDK2_TAG:-edk2-stable202611}"
EDK2_REPO="${EDK2_REPO:-https://github.com/tianocore/edk2.git}"
EDK2_DIR="${EDK2_DIR:-$REPO_DIR/.cache/edk2}"
OUT_DIR="${OUT_DIR:-$REPO_DIR/dist}"
LOGO_BMP="${LOGO_BMP:-$REPO_DIR/assets/logo.bmp}"
ENROLL_KEYS="${ENROLL_KEYS:-1}"
BUILD_TEST_SHELL="${BUILD_TEST_SHELL:-1}"
JOBS="${JOBS:-$(nproc)}"

EXPECTED_CODE_SIZE=3653632
EXPECTED_VARS_SIZE=540672

for cmd in git gcc g++ make python3 nasm iasl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: missing required build tool: $cmd" >&2
    echo "  Arch/CachyOS:  sudo pacman -S --needed base-devel python nasm acpica git" >&2
    echo "  Ubuntu/Debian: sudo apt install -y build-essential python3 nasm iasl uuid-dev git" >&2
    echo "  Fedora:        sudo dnf install -y gcc gcc-c++ make python3 nasm acpica-tools libuuid-devel git" >&2
    exit 1
  fi
done

mkdir -p "$(dirname "$EDK2_DIR")" "$OUT_DIR"

if [ ! -d "$EDK2_DIR/.git" ]; then
  echo "==> Cloning EDK2 ($EDK2_TAG) into $EDK2_DIR"
  git clone --depth 1 --branch "$EDK2_TAG" "$EDK2_REPO" "$EDK2_DIR"
fi

cd "$EDK2_DIR"
echo "==> Syncing required EDK2 submodules"
git submodule update --init --depth 1 --jobs "$JOBS" \
  CryptoPkg/Library/OpensslLib/openssl \
  MdeModulePkg/Library/BrotliCustomDecompressLib/brotli \
  BaseTools/Source/C/BrotliCompress/brotli \
  MdeModulePkg/Universal/RegularExpressionDxe/oniguruma \
  CryptoPkg/Library/MbedTlsLib/mbedtls \
  SecurityPkg/DeviceSecurity/SpdmLib/libspdm \
  MdePkg/Library/BaseFdtLib/libfdt \
  MdePkg/Library/MipiSysTLib/mipisyst

echo "==> Applying kiln-ovmf patches cleanly onto $EDK2_TAG"
git reset --hard HEAD >/dev/null
git clean -fd OvmfPkg/ >/dev/null
for p in "$REPO_DIR"/patches/*.patch; do
  echo "    applying $(basename "$p")"
  git apply --whitespace=nowarn "$p"
done

if [ "$LOGO_BMP" != "none" ]; then
  if [ ! -f "$LOGO_BMP" ]; then
    echo "ERROR: custom LOGO_BMP not found: $LOGO_BMP" >&2
    exit 1
  fi
  if [ "$(head -c 2 "$LOGO_BMP")" != "BM" ]; then
    echo "ERROR: LOGO_BMP must be an uncompressed Windows BMP file: $LOGO_BMP" >&2
    exit 1
  fi
  echo "==> Installing custom boot logo: $LOGO_BMP"
  cp -f "$LOGO_BMP" "$EDK2_DIR/MdeModulePkg/Logo/Logo.bmp"
  rm -rf "$EDK2_DIR/Build/OvmfX64/RELEASE_GCC/X64/MdeModulePkg/Logo"
fi

export WORKSPACE="$EDK2_DIR"
export EDK_TOOLS_PATH="$EDK2_DIR/BaseTools"
export CONF_PATH="$EDK2_DIR/Conf"
export PYTHON_COMMAND=python3

if [ ! -x "$EDK_TOOLS_PATH/Source/C/bin/GenFv" ]; then
  echo "==> Building EDK2 BaseTools"
  make -C BaseTools -j"$JOBS"
fi

set +u
# shellcheck disable=SC1091
source edksetup.sh --reconfig
set -u

echo "==> Building OvmfPkgX64 (4MB + SMM + Secure Boot + TPM2)"
build -n "$JOBS" \
  -a X64 \
  -t GCC \
  -b RELEASE \
  -p OvmfPkg/OvmfPkgX64.dsc \
  -D FD_SIZE_4MB \
  -D SMM_REQUIRE=TRUE \
  -D SECURE_BOOT_ENABLE=TRUE \
  -D TPM2_ENABLE=TRUE \
  -D NETWORK_IP6_ENABLE=TRUE \
  -D NETWORK_HTTP_BOOT_ENABLE=TRUE \
  -D NETWORK_TLS_ENABLE=TRUE \
  -D BUILD_SHELL=FALSE

if [ "$BUILD_TEST_SHELL" = "1" ]; then
  # The ShellPkg instance with FILE_GUID EA4BB293-... links every shell
  # command library, acpiview included; scripts/test-qemu.py boots it from
  # Build/Shell/RELEASE_GCC/X64/Shell_EA4BB293-2D7F-4456-A681-1F22F42CD0BC.efi.
  echo "==> Building the UEFI Shell used by scripts/test-qemu.py"
  build -n "$JOBS" \
    -a X64 \
    -t GCC \
    -b RELEASE \
    -p ShellPkg/ShellPkg.dsc \
    -m ShellPkg/Application/Shell/Shell.inf
fi

CODE_SRC="$EDK2_DIR/Build/OvmfX64/RELEASE_GCC/FV/OVMF_CODE.fd"
VARS_SRC="$EDK2_DIR/Build/OvmfX64/RELEASE_GCC/FV/OVMF_VARS.fd"

CODE_SIZE="$(stat -c '%s' "$CODE_SRC")"
VARS_SIZE="$(stat -c '%s' "$VARS_SRC")"

if [ "$CODE_SIZE" -ne "$EXPECTED_CODE_SIZE" ]; then
  echo "ERROR: OVMF_CODE.fd size $CODE_SIZE != expected $EXPECTED_CODE_SIZE" >&2
  exit 1
fi
if [ "$VARS_SIZE" -ne "$EXPECTED_VARS_SIZE" ]; then
  echo "ERROR: OVMF_VARS.fd size $VARS_SIZE != expected $EXPECTED_VARS_SIZE" >&2
  exit 1
fi

install -m 0644 "$CODE_SRC" "$OUT_DIR/OVMF_CODE.secboot.4m.fd"
install -m 0644 "$VARS_SRC" "$OUT_DIR/OVMF_VARS.4m.fd"

if [ "$ENROLL_KEYS" = "1" ] && command -v virt-fw-vars >/dev/null 2>&1; then
  echo "==> Generating OVMF_VARS.secboot.4m.fd with standard Microsoft Secure Boot keys"
  virt-fw-vars \
    --input "$OUT_DIR/OVMF_VARS.4m.fd" \
    --output "$OUT_DIR/OVMF_VARS.secboot.4m.fd" \
    --enroll-microsoft \
    --secure-boot
  ENROLLED_SIZE="$(stat -c '%s' "$OUT_DIR/OVMF_VARS.secboot.4m.fd")"
  if [ "$ENROLLED_SIZE" -ne "$EXPECTED_VARS_SIZE" ]; then
    echo "ERROR: OVMF_VARS.secboot.4m.fd size $ENROLLED_SIZE != expected $EXPECTED_VARS_SIZE" >&2
    exit 1
  fi
elif [ "$ENROLL_KEYS" = "1" ]; then
  echo "NOTE: virt-fw-vars not found; skipped OVMF_VARS.secboot.4m.fd generation (install python-virt-firmware to enroll Microsoft keys)."
fi

cd "$OUT_DIR"
sha256sum OVMF_*.fd > SHA256SUMS.txt
echo "==> Done! Artifacts in $OUT_DIR:"
ls -lh "$OUT_DIR"/OVMF_*.fd "$OUT_DIR/SHA256SUMS.txt"
cat "$OUT_DIR/SHA256SUMS.txt"
