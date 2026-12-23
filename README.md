# kiln-ovmf

English | [简体中文](README.zh-CN.md)

**`kiln-ovmf`** is a portable, universal dynamic OEM UEFI firmware build repository for [Kiln](https://github.com/kiln-vm/kiln), [kiln-qemu](https://github.com/kiln-vm/kiln-qemu), and [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile), built on upstream **`edk2-stable202611`** (`4 MB + SMM + Secure Boot + TPM 2.0`).

Build or install **once**, then switch freely between Lenovo, ASUS, MSI, Gigabyte, Dell, or custom OEM identities at VM startup via standard QEMU `-fw_cfg` — **no firmware recompilation required**.

> **Latest Release:** `v1.1.0` · **Upstream Baseline:** `edk2-stable202611` · **Portability:** Bare-metal x86_64 UEFI binary (works identically across Arch, Ubuntu, Debian, Fedora, etc.)

---

## Architecture

![kiln-ovmf Architecture](assets/architecture.svg)

---

## Working Principles

### 1. Boot-Time Dynamic PCD Flow (PEI → DXE → Guest OS)

```mermaid
flowchart LR
    A["QEMU Launch<br/>-fw_cfg opt/org.kiln/* or<br/>-smbios type=0"] --> B["SEC / PlatformPei<br/>OemIdentity.c"]
    B --> C{"opt/org.kiln/*<br/>present?"}
    C -- "Yes" --> D["Load 6 Dynamic PCDs<br/>from fw_cfg"]
    C -- "No" --> E{"Non-generic<br/>SMBIOS Type 0?"}
    E -- "Yes" --> F["Extract Vendor / Ver / Rev<br/>from etc/smbios/smbios-tables"]
    E -- "No" --> G["Keep 100% Stock<br/>EDK II Defaults"]
    D --> H["DXE Phase<br/>BdsDxe / AcpiTableDxe / WsmtDxe<br/>LogoDxe (BGRT) / Tcg2Acpi"]
    F --> H
    G --> H
    H --> I["Guest OS Sees Aligned<br/>EFI_SYSTEM_TABLE &amp; ACPI"]
```

Why `PlatformPei`? `OemIdentity.c` executes strictly in PEI before `AcpiTableDxe`, `WsmtDxe`, `LogoDxe`, `Tcg2Acpi`, and `BdsDxe` consume firmware PCDs, and intentionally avoids reading `etc/acpi/tables` so QEMU PCI BAR allocation is never frozen prematurely.

### 2. Reproducible Build, Verification & Deployment Flow

```mermaid
flowchart LR
    A["scripts/build.sh"] --> B["Fetch edk2-stable202611<br/>Apply 0001 Patch + logo.bmp"]
    B --> C["GCC Build (4MB + SMM +<br/>Secure Boot + TPM2)"]
    C --> D["Verify Exact Sizes<br/>CODE 3,653,632 B<br/>VARS 540,672 B"]
    D --> E["Enroll MS 2011/2023<br/>Secure Boot Keys<br/>(virt-fw-vars)"]
    E --> F["scripts/test-qemu.py<br/>5 Live KVM Tests (13 Checks)"]
    F --> G["sudo scripts/install.sh<br/>Install to /etc/qemu/"]
```

---

## Key Features

- **One Universal Firmware for Every OEM Preset**: Install `/etc/qemu/OVMF_CODE.secboot.4m.fd` once and switch `lenovo-legion`, `asus-rog`, `msi-mpg`, `gigabyte-aorus`, `dell-xps`, or `custom` dynamically per VM.
- **Zero Modifications Required in `kiln` or `kiln-qemu`**: Uses standard upstream QEMU `-fw_cfg` with automatic fallback to `etc/smbios/smbios-tables` Type 0.
- **100% Upstream-Compatible Default**: Without `-fw_cfg` or custom SMBIOS Type 0, retains stock EDK II defaults (`EDK II` / `0x00010000` / `INTEL ` / `EDK2`).
- **Drop-In 4MB NVRAM Layout**: Exact byte sizes matching standard Linux `edk2-ovmf` (`OVMF_CODE.secboot.4m.fd` = `3,653,632` B, `OVMF_VARS.secboot.4m.fd` = `540,672` B), preserving existing Windows NVRAM and Secure Boot keys without reinstalling Windows.
- **Custom Minimal Boot Logo (`assets/logo.bmp`)**: Replaces default TianoCore `Logo.bmp` with an original 240×64 24-bit uncompressed BMP while keeping a valid `BGRT` table (override via `LOGO_BMP=/path/to/custom.bmp` or `LOGO_BMP=none`).
- **Offline NVRAM Boot-Entry Cleaner (`scripts/clean-nvram.py`)**: Inspects and prunes stale firmware entries (`UiApp`, `UEFI Misc Device`, `UEFI PXE`, `EFI Internal Shell`) while keeping OS loaders, Secure Boot keys, and an automatic `.bak` backup.

---

## Dynamic `fw_cfg` Interface (`opt/org.kiln/*`)

[patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch) promotes 6 EDK II PCDs to `PcdsDynamicDefault` and populates them in `PlatformPei`:

| `fw_cfg` Key | EDK II Dynamic PCD | Target Surface | Example Value |
| :--- | :--- | :--- | :--- |
| `opt/org.kiln/firmware-vendor` | `PcdFirmwareVendor` | `EFI_SYSTEM_TABLE->FirmwareVendor` (Windows `SystemBiosVersion`) | `LENOVO`, `American Megatrends International, LLC.` |
| `opt/org.kiln/firmware-revision` | `PcdFirmwareRevision` | `EFI_SYSTEM_TABLE->FirmwareRevision` (`0x` hex or decimal) | `0x0001003d` |
| `opt/org.kiln/acpi-oem-id` | `PcdAcpiDefaultOemId` | `WSMT` / `BGRT` / `RSDP` / `XSDT` / `TPM2` header `OemId` (6B space-padded) | `LENOVO`, `ALASKA`, `DELL` |
| `opt/org.kiln/acpi-oem-table-id` | `PcdAcpiDefaultOemTableId` | Same table header `OemTableId` (8B space-padded) | `LPCN61WW`, `A M I   ` |
| `opt/org.kiln/acpi-creator-id` | `PcdAcpiDefaultCreatorId` | Same table header `CreatorId` (4B space-padded) | `LPCN`, `AMI ` |
| `opt/org.kiln/acpi-oem-revision` | `PcdAcpiDefaultOemRevision` | Same table header `OemRevision` (optional; defaults to `1` on OEM override) | `1` |

---

## Quick Start

### Option A: Use Prebuilt Release Binaries (Zero Compilation)

Because UEFI `.fd` images are host-distro-independent, you can download `v1.1.0` directly from [Releases](https://github.com/kiln-vm/kiln-ovmf/releases) into `dist/` and run `sudo ./scripts/install.sh`.

### Option B: Build from Source

1. **Install Build Dependencies**
   - **Arch / CachyOS**: `sudo pacman -S --needed base-devel python nasm acpica git python-virt-firmware`
   - **Ubuntu / Debian**: `sudo apt install -y build-essential python3 nasm iasl uuid-dev git`
   - **Fedora**: `sudo dnf install -y gcc gcc-c++ make python3 nasm acpica-tools libuuid-devel git python3-virt-firmware`

2. **Build** (automatically clones `edk2-stable202611`, patches, builds, and verifies byte sizes):
   ```bash
   ./scripts/build.sh
   # Optional custom 24-bit uncompressed BMP logo (or LOGO_BMP=none for stock):
   LOGO_BMP=/path/to/custom.bmp ./scripts/build.sh
   ```

3. **Run Live KVM Verification Suite** (5 scenarios, 13 assertions: stock default, Lenovo fw_cfg + BGRT logo offset, ASUS fw_cfg with comma escaping, zero-fw_cfg SMBIOS fallback, Secure Boot enforcement):
   ```bash
   python3 ./scripts/test-qemu.py
   ```

4. **Install to `/etc/qemu/`** (leaves distro `/usr/share/edk2/` untouched):
   ```bash
   sudo ./scripts/install.sh
   ```
   Installs `/etc/qemu/OVMF_CODE.secboot.4m.fd` and a high-priority firmware descriptor `/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json`, automatically selected by Kiln.

5. **Optional: Clean Stale NVRAM Boot Entries** (while VM is stopped):
   ```bash
   sudo ./scripts/clean-nvram.py /path/to/nvram.fd           # Dry-run inspection
   sudo ./scripts/clean-nvram.py --apply /path/to/nvram.fd   # Backup (.bak) & prune
   ```

---

## Repository Structure

```text
kiln-ovmf/
├── assets/
│   ├── architecture.svg                    # Architecture diagram
│   └── logo.bmp                            # Original 240x64 24-bit boot logo
├── patches/
│   └── 0001-ovmf-dynamic-oem-identity.patch # Clean 7-file EDK II PEI/PCD patch
├── scripts/
│   ├── build.sh                            # Portable EDK II fetch + build + Secure Boot key enroll
│   ├── install.sh                          # System installer to /etc/qemu/
│   ├── test-qemu.py                        # 5-scenario live KVM UEFI verification suite
│   └── clean-nvram.py                      # Offline virt-fw-vars boot-entry cleaner
├── CHANGELOG.md
├── README.md                               # English documentation (default)
└── README.zh-CN.md                         # Simplified Chinese documentation
```

---

## License

The build scripts, patches, assets, and documentation in this repository are licensed under the [Apache License, Version 2.0](LICENSE). Upstream EDK II sources fetched during build remain governed by their original `BSD-2-Clause-Patent` license.
