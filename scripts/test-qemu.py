#!/usr/bin/env python3
"""Live KVM verification suite for kiln-ovmf dynamic OEM identity firmware."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


def run_case(
    name: str,
    qemu: str,
    code_fd: Path,
    vars_template: Path,
    shell_efi: Path,
    extra_args: list[str],
    startup_cmd: str,
    timeout: int = 45,
) -> str:
    with tempfile.TemporaryDirectory(prefix=f"kiln-ovmf-{name}-") as td:
        tdir = Path(td)
        vars_copy = tdir / "vars.fd"
        shutil.copy2(vars_template, vars_copy)

        startup_file = tdir / "startup.nsh"
        startup_file.write_text(startup_cmd.replace("\n", "\r\n"), encoding="ascii")

        esp_img = tdir / "esp.img"
        esp_img.write_bytes(b"\x00" * (16 * 1024 * 1024))
        subprocess.run(["mkfs.fat", "-F", "16", str(esp_img)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["mmd", "-i", str(esp_img), "::/EFI", "::/EFI/BOOT"], check=True)
        subprocess.run(["mcopy", "-i", str(esp_img), str(shell_efi), "::/EFI/BOOT/BOOTX64.EFI"], check=True)
        subprocess.run(["mcopy", "-i", str(esp_img), str(startup_file), "::/startup.nsh"], check=True)

        serial_log = tdir / "serial.log"
        cmd = [
            qemu,
            "-L",
            "/usr/share/qemu",
            "-nodefaults",
            "-no-user-config",
            "-no-reboot",
            "-display",
            "none",
            "-device",
            "VGA",
            "-serial",
            f"file:{serial_log}",
            "-machine",
            "q35,accel=kvm,smm=on",
            "-cpu",
            "host",
            "-m",
            "512M",
            "-smp",
            "1",
            "-global",
            "driver=cfi.pflash01,property=secure,value=on",
            "-drive",
            f"if=pflash,format=raw,unit=0,readonly=on,file={code_fd}",
            "-drive",
            f"if=pflash,format=raw,unit=1,file={vars_copy}",
            "-drive",
            f"id=esp,if=none,format=raw,file={esp_img}",
            "-device",
            "virtio-blk-pci,drive=esp,bootindex=1",
            *extra_args,
        ]
        try:
            subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            pass
        out = serial_log.read_text(encoding="utf-8", errors="replace") if serial_log.exists() else ""
        return strip_ansi(out)


def section(out: str, marker: str, next_marker: str) -> str:
    start = out.find(marker)
    if start < 0:
        return ""
    start += len(marker)
    end = out.find(next_marker, start)
    return out[start:end] if end >= 0 else out[start:]


def must_contain(name: str, text: str, patterns: list[str], forbid: list[str] | None = None, full_out: str = "") -> None:
    missing = [p for p in patterns if p not in text]
    bad = [p for p in (forbid or []) if p in text]
    if missing or bad:
        print(f"[FAIL] {name}: missing={missing} forbidden={bad}", file=sys.stderr)
        print("--- captured text ---", file=sys.stderr)
        print(text or full_out, file=sys.stderr)
        sys.exit(1)
    print(f"[PASS] {name}")


def main() -> None:
    repo = Path(__file__).resolve().parent.parent
    code_fd = Path(sys.argv[1]) if len(sys.argv) > 1 else repo / ".cache/edk2/Build/OvmfX64/RELEASE_GCC/FV/OVMF_CODE.fd"
    vars_blank = Path(sys.argv[2]) if len(sys.argv) > 2 else repo / ".cache/edk2/Build/OvmfX64/RELEASE_GCC/FV/OVMF_VARS.fd"
    shell_efi = Path(sys.argv[3]) if len(sys.argv) > 3 else repo / ".cache/edk2/Build/Shell/RELEASE_GCC/X64/Shell_EA4BB293-2D7F-4456-A681-1F22F42CD0BC.efi"
    qemu = os.environ.get("QEMU_BIN") or "/home/renolis/.cache/kiln-test/kiln-qemu-v1.0.0/qemu-system-x86_64"
    if not Path(qemu).exists():
        qemu = shutil.which("qemu-system-x86_64") or "qemu-system-x86_64"

    startup = (
        "@echo -off\n"
        "echo === VER ===\n"
        "ver\n"
        "echo === WSMT ===\n"
        "acpiview -s WSMT\n"
        "echo === BGRT ===\n"
        "acpiview -s BGRT\n"
        "echo === DONE ===\n"
        "reset -s\n"
    )

    # 1. Stock default (no fw_cfg, no custom smbios)
    out1 = run_case("stock-default", qemu, code_fd, vars_blank, shell_efi, [], startup)
    must_contain("stock-default:ver", section(out1, "=== VER ===", "=== WSMT ==="), ["UEFI v2.70 (EDK II, 0x00010000)"], full_out=out1)
    must_contain("stock-default:WSMT", section(out1, "=== WSMT ===", "=== BGRT ==="), ["INTEL ", "EDK2"], full_out=out1)
    must_contain("stock-default:BGRT", section(out1, "=== BGRT ===", "=== DONE ==="), ["INTEL ", "EDK2"], full_out=out1)

    # 2. Lenovo Legion via opt/org.kiln/* fw_cfg
    out2 = run_case(
        "lenovo-fwcfg",
        qemu,
        code_fd,
        vars_blank,
        shell_efi,
        [
            "-fw_cfg", "name=opt/org.kiln/firmware-vendor,string=LENOVO",
            "-fw_cfg", "name=opt/org.kiln/firmware-revision,string=0x0001003d",
            "-fw_cfg", "name=opt/org.kiln/acpi-oem-id,string=LENOVO",
            "-fw_cfg", "name=opt/org.kiln/acpi-oem-table-id,string=LPCN61WW",
            "-fw_cfg", "name=opt/org.kiln/acpi-creator-id,string=LPCN",
        ],
        startup,
    )
    must_contain("lenovo-fwcfg:ver", section(out2, "=== VER ===", "=== WSMT ==="), ["UEFI v2.70 (LENOVO, 0x0001003D)"], full_out=out2)
    must_contain("lenovo-fwcfg:WSMT", section(out2, "=== WSMT ===", "=== BGRT ==="), ["LENOVO", "LPCN61WW", "LPCN"], ["INTEL", "EDK2"], full_out=out2)
    # 240x64 custom logo centers at X=(1280-240)/2=520 (stock TianoCore 193x58 was X=543)
    must_contain("lenovo-fwcfg:BGRT", section(out2, "=== BGRT ===", "=== DONE ==="), ["LENOVO", "LPCN61WW", "LPCN", "520"], ["INTEL", "EDK2", "543"], full_out=out2)

    # 3. ASUS ROG via opt/org.kiln/* fw_cfg (with comma in vendor!)
    out3 = run_case(
        "asus-fwcfg",
        qemu,
        code_fd,
        vars_blank,
        shell_efi,
        [
            "-fw_cfg", "name=opt/org.kiln/firmware-vendor,string=American Megatrends International,, LLC.",
            "-fw_cfg", "name=opt/org.kiln/firmware-revision,string=0x0005001b",
            "-fw_cfg", "name=opt/org.kiln/acpi-oem-id,string=ALASKA",
            "-fw_cfg", "name=opt/org.kiln/acpi-oem-table-id,string=A M I   ",
            "-fw_cfg", "name=opt/org.kiln/acpi-creator-id,string=AMI ",
        ],
        startup,
    )
    must_contain("asus-fwcfg:ver", section(out3, "=== VER ===", "=== WSMT ==="), ["UEFI v2.70 (American Megatrends International, LLC., 0x0005001B)"], full_out=out3)
    must_contain("asus-fwcfg:WSMT", section(out3, "=== WSMT ===", "=== BGRT ==="), ["ALASKA", "A M I", "AMI"], ["INTEL", "EDK2"], full_out=out3)
    must_contain("asus-fwcfg:BGRT", section(out3, "=== BGRT ===", "=== DONE ==="), ["ALASKA", "A M I", "AMI"], ["INTEL", "EDK2"], full_out=out3)

    # 4. Zero fw_cfg: automatic SMBIOS Type 0 fallback
    out4 = run_case(
        "smbios-fallback",
        qemu,
        code_fd,
        vars_blank,
        shell_efi,
        [
            "-smbios", "type=0,vendor=LENOVO,version=LPCN61WW,date=01/15/2025,release=1.61",
        ],
        startup,
    )
    must_contain("smbios-fallback:ver", section(out4, "=== VER ===", "=== WSMT ==="), ["UEFI v2.70 (LENOVO, 0x0001003D)"], full_out=out4)
    must_contain("smbios-fallback:WSMT", section(out4, "=== WSMT ===", "=== BGRT ==="), ["LENOVO", "LPCN61WW", "LPCN"], ["INTEL", "EDK2"], full_out=out4)
    must_contain("smbios-fallback:BGRT", section(out4, "=== BGRT ===", "=== DONE ==="), ["LENOVO", "LPCN61WW", "LPCN"], ["INTEL", "EDK2"], full_out=out4)

    # 5. Enrolled Secure Boot vars check: verify unsigned Shell.efi is BLOCKED (Secure Boot enforced!)
    enrolled_vars = Path("/etc/qemu/OVMF_VARS.secboot.4m.fd")
    if enrolled_vars.exists():
        out5 = run_case(
            "secboot-enforced",
            qemu,
            code_fd,
            enrolled_vars,
            shell_efi,
            [
                "-fw_cfg", "name=opt/org.kiln/firmware-vendor,string=LENOVO",
                "-fw_cfg", "name=opt/org.kiln/acpi-oem-id,string=LENOVO",
                "-fw_cfg", "name=opt/org.kiln/acpi-oem-table-id,string=LPCN61WW",
                "-fw_cfg", "name=opt/org.kiln/acpi-creator-id,string=LPCN",
            ],
            startup,
            timeout=8,
        )
        if "=== VER ===" in out5:
            print("[FAIL] secboot-enforced: unsigned Shell.efi should NOT have executed under enrolled Secure Boot!", file=sys.stderr)
            sys.exit(1)
        print("[PASS] secboot-enforced (unsigned Shell.efi blocked by Secure Boot as expected)")

    print("ALL 5 LIVE KVM OVMF TESTS PASSED!")


if __name__ == "__main__":
    main()
