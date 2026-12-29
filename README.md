<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/banner-light.svg">
  <img alt="kiln-ovmf — universal dynamic OEM UEFI firmware for Kiln and QEMU" src="docs/images/banner-light.svg" width="100%">
</picture>

<p>
  <a href="https://github.com/kiln-vm/kiln-ovmf/releases"><img alt="Release" src="https://img.shields.io/github/v/release/kiln-vm/kiln-ovmf?style=flat-square&color=0f766e"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/kiln-vm/kiln-ovmf?style=flat-square"></a>
  <img alt="Upstream: edk2-stable202611" src="https://img.shields.io/badge/upstream-edk2--stable202611-0f766e?style=flat-square">
  <img alt="Platform: x86_64 q35" src="https://img.shields.io/badge/platform-x86__64%20q35-555?style=flat-square">
  <img alt="Flash: 4 MB + SMM + Secure Boot + TPM 2.0" src="https://img.shields.io/badge/flash-4MB%20%C2%B7%20SMM%20%C2%B7%20SB%20%C2%B7%20TPM2-555?style=flat-square">
</p>

<p><b>English</b> · <a href="README.zh-CN.md">简体中文</a></p>

<p>
  <a href="#overview">Overview</a> ·
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#in-action">In action</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#ecosystem">Ecosystem</a>
</p>

</div>

kiln-ovmf builds one OVMF (UEFI firmware for QEMU/KVM guests) from upstream EDK II `edk2-stable202611` with a small patch: the firmware vendor, firmware revision and the ACPI OEM header fields become runtime values that QEMU passes in through `-fw_cfg`. It is for people who run [Kiln](https://github.com/kiln-vm/kiln) or plain QEMU and want each VM to present a coherent OEM firmware identity. Instead of compiling one firmware per vendor, you install a single 4 MB Secure Boot image and choose the identity per VM at start-up.

> [!TIP]
> **Recommended setup: the full kiln-vm stack.** Run VMs with [Kiln](https://github.com/kiln-vm/kiln), use
> [kiln-qemu](https://github.com/kiln-vm/kiln-qemu) as the QEMU binary and [kiln-ovmf](https://github.com/kiln-vm/kiln-ovmf) as the UEFI
> firmware, add [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) for a coherent OEM hardware
> identity, and check the result inside Windows with [kiln-vm-check](https://github.com/kiln-vm/kiln-vm-check). Each
> part also works on its own with stock QEMU and OVMF, but only together does one identity reach
> SMBIOS, ACPI, PCI and the firmware: kiln-qemu patches 0002–0004 add the QEMU options
> kiln-hardware-profile writes, and kiln-ovmf applies the identity to the tables the firmware
> builds itself.

## Overview

The repository contains the patch, a boot logo, and four scripts: build, install, a live KVM test suite, and an offline NVRAM boot-entry cleaner. Prebuilt images are attached to every release, so building is optional.

| | |
| :--- | :--- |
| **Latest release** | [`v1.1.1`](https://github.com/kiln-vm/kiln-ovmf/releases/tag/v1.1.1) (2026-12-23) |
| **Upstream base** | `edk2-stable202611` ([tianocore/edk2](https://github.com/tianocore/edk2)) |
| **Firmware build** | `OvmfPkgX64`, `RELEASE`, GCC: 4 MB flash, SMM, Secure Boot, TPM 2.0 |
| **Artifacts** | `OVMF_CODE.secboot.4m.fd`, `OVMF_VARS.4m.fd`, `OVMF_VARS.secboot.4m.fd` (Microsoft keys enrolled) |
| **Languages** | EDK II C (patch), Bash and Python (scripts) |
| **Platform** | x86_64 Linux host with KVM; QEMU `q35` machine with `smm=on` |
| **Licence** | [Apache-2.0](LICENSE) for this repository; fetched EDK II sources stay `BSD-2-Clause-Patent` |
| **Related** | [kiln](https://github.com/kiln-vm/kiln) · [kiln-qemu](https://github.com/kiln-vm/kiln-qemu) · [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) · [kiln-vm-check](https://github.com/kiln-vm/kiln-vm-check) |

## Features

### Firmware identity at boot time

- **Six dynamic PCDs.** The patch moves `PcdFirmwareVendor`, `PcdFirmwareRevision`, `PcdAcpiDefaultOemId`, `PcdAcpiDefaultOemTableId`, `PcdAcpiDefaultCreatorId` and `PcdAcpiDefaultOemRevision` into `[PcdsDynamicDefault]` of `OvmfPkgX64.dsc` (and `OvmfPkgIa32X64.dsc`), keeping the stock EDK II values as defaults.
- **Set from `fw_cfg` in PEI.** A new `OvmfPkg/PlatformPei/OemIdentity.c` reads the `opt/org.kiln/*` keys during `PlatformPei` and writes the PCDs with `PcdSet*S()`. DXE drivers then pick the values up as usual: `BdsDxe` fills `EFI_SYSTEM_TABLE`, `WsmtDxe` and `BootGraphicsResourceTableDxe` build the WSMT and BGRT headers, `AcpiTableDxe` uses the creator ID for the XSDT.
- **Per-key, any subset.** Each key is optional. A key that is present always wins; a missing one is taken from SMBIOS Type 0 if possible, otherwise the stock default stays. Setting any of the three ACPI IDs without `acpi-oem-revision` sets the OEM revision to `1`.
- **SMBIOS Type 0 fallback.** With no keys at all, a `-smbios type=0,vendor=…,version=…,release=…` that does not name a generic vendor (`QEMU`, `SeaBIOS`, `Bochs`, `EDK`, `OVMF` prefixes are ignored) is enough: the vendor becomes the firmware vendor, the BIOS release `major.minor` becomes the revision `0xMMMMmmmm`, and the OEM ID, table ID and creator ID are derived from the vendor and version strings (see [Configuration](#configuration)).
- **Standard QEMU only.** Keys are ordinary `-fw_cfg name=…,string=…` arguments; no QEMU patch is needed. The runs in [In action](#in-action) use the stock QEMU 11.1.4 of the host distribution.
- **Unchanged by default.** Without keys and without a non-generic Type 0, the guest sees exactly the stock values: `EDK II`, `0x00010000`, `INTEL `, `EDK2`.
- **OVMF's own Type 0 follows too.** `SmbiosPlatformDxe` now reads `PcdFirmwareVendor` dynamically, so the vendor string of the SMBIOS Type 0 record that OVMF adds when QEMU supplies none matches the firmware vendor.

### Firmware build

- **4 MB, SMM, Secure Boot, TPM 2.0.** `scripts/build.sh` builds `OvmfPkg/OvmfPkgX64.dsc` with `FD_SIZE_4MB`, `SMM_REQUIRE`, `SECURE_BOOT_ENABLE`, `TPM2_ENABLE`, IPv6, HTTP boot and TLS, and without the built-in UEFI Shell (`BUILD_SHELL=FALSE`).
- **Exact sizes, checked.** The build fails unless `OVMF_CODE` is 3,653,632 bytes and `OVMF_VARS` 540,672 bytes, the same 4 MB layout as the distribution `edk2` x64 `4m` images, so an existing per-VM 4 MB variable store can be used with this code image.
- **Microsoft keys enrolled.** When `virt-fw-vars` (python-virt-firmware) is installed, the build also writes `OVMF_VARS.secboot.4m.fd` with `--enroll-microsoft --secure-boot`: Microsoft PK, KEK CA 2011 and 2K CA 2023, and the 2011/2023 Windows, UEFI and Option ROM CAs in `db` (listed in [In action](#in-action)).
- **Reproducible input.** The script shallow-clones the `EDK2_TAG` tag into `.cache/edk2`, syncs only the submodules the build needs, resets the tree and applies every file in `patches/` before each build.

### Boot logo

- **Original 240×64 logo.** `assets/logo.bmp` (24-bit uncompressed BMP) replaces `MdeModulePkg/Logo/Logo.bmp`, so the boot screen and the BGRT image are this logo instead of the TianoCore one. The BGRT table stays valid.
- **Replaceable.** `LOGO_BMP=/path/to/file.bmp` uses another uncompressed Windows BMP (the script checks for the `BM` header); `LOGO_BMP=none` keeps the upstream logo.

### Tools

- **Installer with a QEMU firmware descriptor.** `scripts/install.sh` copies the images to `/etc/qemu/` and writes `/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json` (features `enrolled-keys`, `requires-smm`, `secure-boot`, …). Kiln reads descriptors from `/usr/share/qemu/firmware` and `/etc/qemu/firmware` in file-name order and, for Secure Boot, picks the first one with `secure-boot` and `enrolled-keys`; `40-` sorts ahead of the distribution's `50-…` descriptors.
- **Live KVM test suite.** `scripts/test-qemu.py` boots the firmware five times under KVM with a UEFI Shell on a temporary ESP and checks 13 assertions: stock defaults, a Lenovo key set (including the 240×64 logo offset in BGRT), an ASUS/AMI key set with an escaped comma, the SMBIOS fallback, and that enrolled Secure Boot refuses the unsigned Shell.
- **Offline NVRAM cleaner.** `scripts/clean-nvram.py` lists the `Boot####` entries of a stopped VM's variable store and marks generic firmware entries (`UiApp`, `EFI Internal Shell`, `UEFI Misc Device`, `UEFI QEMU`, PXE, HTTP, `EFI Network`, `EFI Floppy`) for removal. It is a dry run by default; `--apply` writes a `.bak` copy first and refuses to run if no entry would remain.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/architecture-light.svg">
  <img alt="kiln-ovmf architecture: build lane from edk2-stable202611 to /etc/qemu, boot lane from fw_cfg keys through PlatformPei and dynamic PCDs to DXE consumers and the guest" src="docs/images/architecture-light.svg" width="100%">
</picture>

**Build lane (once per host).** `build.sh` fetches the upstream tag, applies `patches/0001-ovmf-dynamic-oem-identity.patch` and the logo, builds, checks sizes and enrolls keys. `install.sh` puts the images and the descriptor under `/etc/qemu/`. Nothing in the distribution's `/usr/share/edk2/` is touched.

**Boot lane (every VM start).** QEMU maps the code image as pflash unit 0 and a per-VM copy of the variable store as unit 1, and exposes any `opt/org.kiln/*` keys and its SMBIOS tables through `fw_cfg`. `OemIdentity.c` runs in `PlatformPei`, resolves each field (key, then Type 0, then default) and stores it in the dynamic PCD database. The DXE drivers that already consume these PCDs build the system table and the firmware's own ACPI tables from them, so the guest sees one consistent value per field.

The flash pair itself, with sizes read from the firmware-volume headers of the release images (identical in v1.1.0 and v1.1.1):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flash-layout-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/flash-layout-light.svg">
  <img alt="4 MB flash layout: OVMF_CODE 3,653,632 bytes (FVMAIN_COMPACT and SECFV) and OVMF_VARS 540,672 bytes (variable store, FTW working block and spare)" src="docs/images/flash-layout-light.svg" width="100%">
</picture>

## How it works

### Resolving each field in PEI

```mermaid
flowchart LR
    A["QEMU start<br/>-fw_cfg opt/org.kiln/*<br/>-smbios type=0,…"] --> B["PlatformPei<br/>CompleteInitialization()<br/>OemIdentityInitialization()"]
    B --> C{"key present<br/>and non-empty?"}
    C -- "yes" --> D["use the key"]
    C -- "no" --> E{"Type 0 in etc/smbios/smbios-tables<br/>with a non-generic vendor?"}
    E -- "yes" --> F["derive from Type 0<br/>vendor / version / release"]
    E -- "no" --> G["keep the stock default"]
    D --> H["PcdSet*S()<br/>dynamic PCD database"]
    F --> H
    G --> H
    H --> I["DXE: BdsDxe · SmbiosPlatformDxe<br/>WsmtDxe · BGRT · AcpiTableDxe"]
    I --> J["guest: EFI system table,<br/>WSMT and BGRT headers"]
```

**Why PEI.** The DXE drivers read these PCDs when they build the system table and the ACPI tables, so the values must be final before DXE starts. `PlatformPei` already reads `fw_cfg`, and a dynamic PCD written there is carried into DXE by the PCD database. `OemIdentity.c` reads only its own keys and the first 1,024 bytes of `etc/smbios/smbios-tables`; it never reads `etc/acpi/tables`, which QEMU generates when the firmware first reads it and which must wait until PCI resources are assigned.

**What it parses.** Key values are read with `QemuFwCfgGetAsString`, trailing CR/LF is stripped, and revisions accept `0x` hex or decimal up to `0xFFFFFFFF`. The vendor is widened to UCS-2 and kept up to 63 characters. ACPI IDs are space-padded or cut to 6, 8 and 4 bytes; bytes outside printable ASCII become spaces; the table ID and creator ID are packed little-endian into the 64-bit and 32-bit PCDs.

### Build, verify, install

```mermaid
flowchart LR
    A["scripts/build.sh"] --> B["clone edk2-stable202611<br/>into .cache/edk2"]
    B --> C["apply patches/*.patch<br/>copy assets/logo.bmp"]
    C --> D["build OvmfPkgX64<br/>4MB · SMM · SB · TPM2"]
    D --> E{"CODE = 3,653,632 B<br/>VARS = 540,672 B?"}
    E -- "no" --> X["exit 1"]
    E -- "yes" --> F["dist/ + virt-fw-vars<br/>--enroll-microsoft"]
    F --> G["python3 scripts/test-qemu.py"]
    G --> H["sudo ./scripts/install.sh"]
```

## In action

All output below was captured from real runs of the release images (identical in v1.1.0 and v1.1.1) on an x86_64 KVM host.

### What the guest sees

A Linux kernel booted directly by the firmware prints the firmware vendor and the ACPI table headers it finds. This helper boots the release images with the host's stock `qemu-system-x86_64` (QEMU 11.1.4) and keeps only those lines; `snapshot=on` leaves the variable store untouched:

```bash
boot() {
  qemu-system-x86_64 -machine q35,smm=on,accel=kvm -cpu host -m 1G \
    -nodefaults -device VGA -display none -no-reboot -serial stdio \
    -global driver=cfi.pflash01,property=secure,value=on \
    -drive if=pflash,format=raw,unit=0,readonly=on,file=dist/OVMF_CODE.secboot.4m.fd \
    -drive if=pflash,format=raw,unit=1,snapshot=on,file=dist/OVMF_VARS.4m.fd \
    -kernel vmlinuz -append 'console=ttyS0 loglevel=7 panic=-1' "$@" |
  grep -aE 'efi: EFI v|ACPI: (WSMT|BGRT) '
}
```

The same firmware, booted three times: with no input, with five `opt/org.kiln/*` keys, and with only an SMBIOS Type 0 record:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/term-guest-view-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/term-guest-view-light.svg">
  <img alt="Guest kernel log: EDK II / INTEL EDK2 with no input; LENOVO / LENOVO LPCN61WW LPCN with fw_cfg keys and with the SMBIOS fallback">
</picture>

The firmware revision is not in the kernel log; `scripts/test-qemu.py` checks it with the UEFI Shell `ver` command, which prints `UEFI v2.70 (LENOVO, 0x0001003D)` for both the key set and the `release=1.61` fallback above.

### Boot screen

The custom logo, captured from QEMU's display (`screendump`) during the same kind of boot, before the operating system draws anything:

<p align="center"><img alt="Boot screen of kiln-ovmf: the 240x64 logo, a small diamond between two lines, on black" src="docs/images/boot-screen.png" width="640"></p>

### Release images

Checksums, the exact sizes `build.sh` enforces, and the Secure Boot variables enrolled in `OVMF_VARS.secboot.4m.fd`:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/term-release-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/term-release-light.svg">
  <img alt="sha256sum -c reports OK for all release files; sizes 3653632 and 540672; virt-fw-vars lists Microsoft PK, KEK and db certificates and SecureBootEnable ON">
</picture>

### Cleaning boot entries

A variable store after a first boot of a VM with a blank disk and a virtio NIC, inspected with the cleaner (dry run, nothing written):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/term-clean-nvram-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/term-clean-nvram-light.svg">
  <img alt="clean-nvram.py keeps BootManagerMenuApp and EFI Firmware Setup and marks UEFI Misc Device, PXE and HTTP entries for removal">
</picture>

## Requirements

| Use | Needs |
| :--- | :--- |
| Run the firmware | x86_64 host with KVM; QEMU (recommended: [kiln-qemu](https://github.com/kiln-vm/kiln-qemu)) with the `q35` machine, `smm=on` and `-global driver=cfi.pflash01,property=secure,value=on` (the image is built with `SMM_REQUIRE`) |
| Install | root, for `/etc/qemu/` |
| Build | `git`, `gcc`, `g++`, `make`, `python3`, `nasm`, `iasl` (checked by `build.sh`), libuuid headers, network access to GitHub; `virt-fw-vars` for the Microsoft-enrolled variable store |
| Test | KVM, `mkfs.fat` (dosfstools), `mmd`/`mcopy` (mtools), QEMU data in `/usr/share/qemu`, and the UEFI Shell with `acpiview` that `build.sh` builds by default |
| Clean NVRAM | `virt-fw-vars`; the VM must be stopped |

## Installation

### From a release (no build)

The `.fd` images do not depend on the host distribution. Download the release assets into `dist/` and install:

```bash
git clone https://github.com/kiln-vm/kiln-ovmf.git && cd kiln-ovmf
gh release download v1.1.1 -R kiln-vm/kiln-ovmf -D dist
(cd dist && sha256sum -c SHA256SUMS.txt)
sudo ./scripts/install.sh
```

Without `gh`, download `OVMF_CODE.secboot.4m.fd`, `OVMF_VARS.secboot.4m.fd` and `SHA256SUMS.txt` from the [release page](https://github.com/kiln-vm/kiln-ovmf/releases/tag/v1.1.1). `install.sh` also accepts another directory: `sudo ./scripts/install.sh /path/to/images`.

### From source

1. Install the build tools:

   | Distribution | Command |
   | :--- | :--- |
   | Arch / CachyOS | `sudo pacman -S --needed base-devel python nasm acpica git python-virt-firmware` |
   | Ubuntu / Debian | `sudo apt install -y build-essential python3 nasm iasl uuid-dev git` |
   | Fedora | `sudo dnf install -y gcc gcc-c++ make python3 nasm acpica-tools libuuid-devel git python3-virt-firmware` |

2. Build. The first run clones EDK II into `.cache/edk2` and builds its BaseTools:

   ```bash
   ./scripts/build.sh
   LOGO_BMP=/path/to/logo.bmp ./scripts/build.sh   # another 24-bit uncompressed BMP
   LOGO_BMP=none ./scripts/build.sh                # upstream TianoCore logo
   ```

3. Test (optional, see [Development](#development)), then install:

   ```bash
   sudo ./scripts/install.sh
   ```

`install.sh` always replaces `/etc/qemu/OVMF_CODE.secboot.4m.fd`, but installs the variable-store template `/etc/qemu/OVMF_VARS.secboot.4m.fd` only if it does not exist yet; set `FORCE_VARS=1` to replace it. Existing per-VM variable stores are never touched.

## Quick start

With Kiln, nothing else is needed: after `install.sh`, Kiln selects the descriptor for Secure Boot VMs, and the [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) plugin emits the `opt/org.kiln/*` keys for its presets.

With plain QEMU, give each VM its own copy of the variable store and add the keys you want:

```bash
cp /etc/qemu/OVMF_VARS.secboot.4m.fd vm1-vars.fd

qemu-system-x86_64 -machine q35,smm=on,accel=kvm -cpu host -m 4G \
  -global driver=cfi.pflash01,property=secure,value=on \
  -drive if=pflash,format=raw,unit=0,readonly=on,file=/etc/qemu/OVMF_CODE.secboot.4m.fd \
  -drive if=pflash,format=raw,unit=1,file=vm1-vars.fd \
  -fw_cfg name=opt/org.kiln/firmware-vendor,string=LENOVO \
  -fw_cfg name=opt/org.kiln/firmware-revision,string=0x0001003d \
  -fw_cfg name=opt/org.kiln/acpi-oem-id,string=LENOVO \
  -fw_cfg name=opt/org.kiln/acpi-oem-table-id,string=LPCN61WW \
  -fw_cfg name=opt/org.kiln/acpi-creator-id,string=LPCN \
  …
```

## Usage

### Escaping commas

QEMU separates `-fw_cfg` options with commas, so a comma inside a value is written twice:

```bash
-fw_cfg name=opt/org.kiln/firmware-vendor,string=American Megatrends International,, LLC.
```

The firmware then reports `American Megatrends International, LLC.` (checked by `test-qemu.py`).

### Using only SMBIOS

If your setup already passes a BIOS Information record, the keys can be left out:

```bash
-smbios type=0,vendor=LENOVO,version=LPCN61WW,date=01/15/2025,release=1.61
```

This gives vendor `LENOVO`, revision `0x0001003D`, OEM ID `LENOVO`, table ID `LPCN61WW` and creator ID `LPCN`, the same as the key set above. Keys and Type 0 can be mixed: present keys win field by field.

### Scope: which tables follow the keys

The keys change what the firmware builds itself. Tables that QEMU generates are installed as QEMU wrote them. Observed in the guest kernel log with QEMU 11.1.4 (`q35`, with and without `tpm-crb`):

| Guest-visible item | Built by | Follows `opt/org.kiln/*` |
| :--- | :--- | :--- |
| `EFI_SYSTEM_TABLE` vendor and revision | `BdsDxe` | yes |
| WSMT, BGRT headers (OEM ID, table ID, OEM revision, creator ID) | `WsmtDxe`, `BootGraphicsResourceTableDxe` | yes |
| XSDT creator ID | `AcpiTableDxe` | yes |
| RSDP OEM ID; XSDT OEM ID, table ID, OEM revision | `AcpiTableDxe`, copied from QEMU's FADT | no |
| FACP, DSDT, APIC, HPET, MCFG, WAET, TPM2 | QEMU (`etc/acpi/tables`) | no |
| ACPI creator revision `01000013` | EDK II fixed value | no |

QEMU's own tables take their OEM ID and table ID from the `q35` machine properties `x-oem-id` and `x-oem-table-id`; the RSDP and XSDT then follow them. kiln-hardware-profile sets those properties together with the `fw_cfg` keys, so both sides carry the same identity.

## Configuration

### `fw_cfg` keys

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/identity-map-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/identity-map-light.svg">
  <img alt="Map from each opt/org.kiln key through its SMBIOS Type 0 fallback and dynamic PCD to the guest-visible field" src="docs/images/identity-map-light.svg" width="100%">
</picture>

| Key | PCD (stock default) | Sets | Format | Type 0 fallback |
| :--- | :--- | :--- | :--- | :--- |
| `opt/org.kiln/firmware-vendor` | `PcdFirmwareVendor` (`EDK II`) | `EFI_SYSTEM_TABLE.FirmwareVendor`; vendor of OVMF's own Type 0 | ASCII, up to 63 characters | Vendor string |
| `opt/org.kiln/firmware-revision` | `PcdFirmwareRevision` (`0x00010000`) | `EFI_SYSTEM_TABLE.FirmwareRevision` | `0x…` hex or decimal, 32-bit | BIOS release major/minor as `major << 16 \| minor`, if neither is `0xFF` |
| `opt/org.kiln/acpi-oem-id` | `PcdAcpiDefaultOemId` (`INTEL `) | OEM ID of WSMT and BGRT | 6 bytes, space-padded | first 6 letters/digits of the vendor, upper-case |
| `opt/org.kiln/acpi-oem-table-id` | `PcdAcpiDefaultOemTableId` (`EDK2    `) | OEM Table ID of WSMT and BGRT | 8 bytes, space-padded | first 8 characters of the version |
| `opt/org.kiln/acpi-creator-id` | `PcdAcpiDefaultCreatorId` (4 spaces) | Creator ID of WSMT, BGRT and XSDT | 4 bytes, space-padded | first 4 letters/digits of the version (else of the vendor), upper-case |
| `opt/org.kiln/acpi-oem-revision` | `PcdAcpiDefaultOemRevision` (`0x00000002`) | OEM Revision of WSMT and BGRT | `0x…` hex or decimal, 32-bit | none; `1` when any ACPI ID above is set |

Empty values and values that do not parse are ignored, as if the key were absent. The SMBIOS fallback is consulted only when at least one of the first five keys is missing.

### Build variables (`scripts/build.sh`)

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `EDK2_TAG` | `edk2-stable202611` | Upstream tag to clone |
| `EDK2_REPO` | `https://github.com/tianocore/edk2.git` | Upstream repository |
| `EDK2_DIR` | `.cache/edk2` | Work tree; reset with `git reset --hard` and `git clean -fd OvmfPkg/` before patching |
| `OUT_DIR` | `dist` | Where the images and `SHA256SUMS.txt` go |
| `LOGO_BMP` | `assets/logo.bmp` | Boot logo; `none` keeps the upstream one |
| `ENROLL_KEYS` | `1` | `1` writes `OVMF_VARS.secboot.4m.fd` when `virt-fw-vars` is available |
| `BUILD_TEST_SHELL` | `1` | `1` also builds the ShellPkg UEFI Shell (with `acpiview`) that `test-qemu.py` boots |
| `JOBS` | `nproc` | Parallel jobs |

### Install variables (`scripts/install.sh`)

| Input | Default | Meaning |
| :--- | :--- | :--- |
| first argument | `dist` | Directory holding `OVMF_CODE.secboot.4m.fd` and `OVMF_VARS.secboot.4m.fd` |
| `FORCE_VARS` | `0` | `1` overwrites an existing `/etc/qemu/OVMF_VARS.secboot.4m.fd` |

Installed files: `/etc/qemu/OVMF_CODE.secboot.4m.fd`, `/etc/qemu/OVMF_VARS.secboot.4m.fd`, `/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json` (target `x86_64`, machines `pc-q35-*`; features `acpi-s3`, `acpi-s4`, `amd-sev`, `enrolled-keys`, `requires-smm`, `secure-boot`, `verbose-dynamic`).

## Reference

| Command | Purpose |
| :--- | :--- |
| `./scripts/build.sh` | Fetch, patch, build, size-check and enroll keys into `dist/` |
| `sudo ./scripts/install.sh [DIR]` | Install images and the firmware descriptor under `/etc/qemu/` |
| `python3 scripts/test-qemu.py [CODE] [VARS] [SHELL]` | Five live KVM boots, 13 assertions |
| `./scripts/clean-nvram.py NVRAM` | List `Boot####` entries and the cleaned `BootOrder` (dry run) |
| `./scripts/clean-nvram.py --apply NVRAM` | Back up to `NVRAM.bak`, delete the marked entries, rewrite `BootOrder` |

`test-qemu.py` arguments default to `.cache/edk2/Build/OvmfX64/RELEASE_GCC/FV/OVMF_CODE.fd`, `…/OVMF_VARS.fd` and the ShellPkg build output `.cache/edk2/Build/Shell/RELEASE_GCC/X64/Shell_EA4BB293-2D7F-4456-A681-1F22F42CD0BC.efi`; `build.sh` builds that Shell unless `BUILD_TEST_SHELL=0`. Another Shell can be passed as the third argument, but it must include `acpiview`. QEMU comes from `QEMU_BIN`, else `/opt/kiln-qemu/bin/qemu-system-x86_64`, else `PATH`. The Secure Boot case runs only if `/etc/qemu/OVMF_VARS.secboot.4m.fd` exists.

Run `clean-nvram.py` only while the VM is stopped; files under `/var/lib/kiln/vms/<ID>/` may need `sudo`.

## Ecosystem

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ecosystem-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/ecosystem-light.svg">
  <img alt="The Kiln ecosystem: kiln-hardware-profile, kiln, kiln-qemu, kiln-ovmf, kiln-vm-check" src="docs/images/ecosystem-light.svg" width="100%">
</picture>

| Repository | Role | Latest | Language |
| :--- | :--- | :--- | :--- |
| [kiln](https://github.com/kiln-vm/kiln) | Orchestrator: `kilnd` daemon + `kiln` CLI | v0.9.3 | Rust |
| [kiln-qemu](https://github.com/kiln-vm/kiln-qemu) | QEMU 11.1.4 + patches by subsystem | v1.2.0 | C |
| [kiln-ovmf](https://github.com/kiln-vm/kiln-ovmf) | Dynamic OEM UEFI firmware (edk2-stable202611) | v1.1.1 | EDK II / Python |
| [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) | Plan v2 plugin: coherent OEM hardware identity | v1.4.0 | Python |
| [kiln-vm-check](https://github.com/kiln-vm/kiln-vm-check) | Windows guest identity & consistency inspector | v1.2.0 | Go |

kiln-ovmf is the firmware stage: Kiln finds it through the QEMU firmware descriptor, kiln-hardware-profile supplies the `opt/org.kiln/*` keys, and kiln-vm-check reads the resulting identity from inside a Windows guest.

## Documentation

- [CHANGELOG.md](CHANGELOG.md) — release notes (in Chinese).
- [patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch) — the complete EDK II change (7 files).

## Development

```bash
./scripts/build.sh                                  # build into dist/
python3 scripts/test-qemu.py \
  dist/OVMF_CODE.secboot.4m.fd dist/OVMF_VARS.4m.fd /path/to/Shell.efi
```

`test-qemu.py` uses the non-enrolled `OVMF_VARS.4m.fd` so the unsigned Shell can run, and `/etc/qemu/OVMF_VARS.secboot.4m.fd` for the Secure Boot case. Each case boots in a temporary directory and prints `[PASS] name` or stops at the first `[FAIL]` with the captured serial output.

To regenerate the README pictures, run `tools/readme-art/kiln-ovmf.py` from the Kiln workspace; the terminal pictures replay the output shown in [In action](#in-action).

## Project layout

```text
kiln-ovmf/
├── assets/
│   └── logo.bmp                              # 240×64 24-bit boot logo (build input)
├── docs/images/                              # README pictures (light/dark SVG, boot-screen PNG)
├── patches/
│   └── 0001-ovmf-dynamic-oem-identity.patch  # dynamic PCDs + PlatformPei/OemIdentity.c
├── scripts/
│   ├── build.sh                              # fetch, patch, build, size check, enroll keys
│   ├── install.sh                            # /etc/qemu images + firmware descriptor
│   ├── test-qemu.py                          # 5-case live KVM test suite
│   └── clean-nvram.py                        # offline Boot#### cleaner (virt-fw-vars)
├── CHANGELOG.md
├── LICENSE
├── README.md
└── README.zh-CN.md
```

`dist/` and `.cache/` are created by the scripts and ignored by git.

## License

The scripts, patch, logo and documentation in this repository are licensed under the [Apache License 2.0](LICENSE). EDK II sources fetched during the build keep their `BSD-2-Clause-Patent` licence.
