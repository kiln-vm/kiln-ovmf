# Changelog

## v1.0.0 — 2026-12-21

- 基于上游 `edk2-stable202611` 建立通用 4MB + SMM + Secure Boot + TPM 2.0 OVMF 构建仓库。
- 新增 [patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch)：
  - 将 `PcdFirmwareVendor`、`PcdFirmwareRevision`、`PcdAcpiDefaultOemId`、`PcdAcpiDefaultOemTableId`、`PcdAcpiDefaultCreatorId`、`PcdAcpiDefaultOemRevision` 转为动态 PCD；
  - 在 `OvmfPkg/PlatformPei/OemIdentity.c` 支持优先读取 `opt/org.kiln/*` `fw_cfg` 键，并自动回退解析 `etc/smbios/smbios-tables` Type 0；
  - 完整覆盖 `EFI_SYSTEM_TABLE`（`BdsDxe`）、`WSMT`（`WsmtDxe`）、`BGRT`（`BootGraphicsResourceTableDxe`）、`RSDP/RSDT/XSDT`（`AcpiTableDxe`）及 `TPM2`（`Tcg2Acpi`）。
- 提供跨发行版可复现脚本 [scripts/build.sh](scripts/build.sh)、[scripts/install.sh](scripts/install.sh) 及 5 场景实时 KVM 自动化验证脚本 [scripts/test-qemu.py](scripts/test-qemu.py)。
