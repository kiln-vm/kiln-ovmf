# Changelog

## v1.1.1 — 2026-12-23

固件镜像与补丁不变（与 v1.1.0 逐字节相同），修正脚本与文档：

- `scripts/build.sh` 默认同时构建 ShellPkg 的 UEFI Shell（`FILE_GUID` `EA4BB293-…`，含 `acpiview`），即 `scripts/test-qemu.py` 默认启动的那个文件；此前 `build.sh` 不产出它，验证脚本无法直接运行。设置 `BUILD_TEST_SHELL=0` 可跳过。
- `scripts/clean-nvram.py` 删除从未生效的 `--keep-all-non-qemu` 选项：它描述的就是默认行为。
- 更正 v1.0.0 记录中动态 OEM 值的作用范围：`RSDP`/`RSDT`/`XSDT` 的 OEM 字段和 `TPM2` 表不由本补丁修改（见上条与 README「Scope」一节）。
- README 改为中英双语规范文档并配图。

## v1.1.0 — 2026-12-21

- 新增自定义极简 240×64 24-bit 开机位图 [assets/logo.bmp](assets/logo.bmp)，编译时默认替换 `MdeModulePkg/Logo/Logo.bmp`（支持 `LOGO_BMP=/path/to/logo.bmp` 自定义或 `LOGO_BMP=none` 恢复原图），消除默认 TianoCore `BGRT` 位图特征的同时保持标准 `BGRT` 完整有效。
- 新增离线 NVRAM 冗余启动项审查与清理脚本 [scripts/clean-nvram.py](scripts/clean-nvram.py)（基于 `virt-fw-vars`，默认只读 `--dry-run`，`--apply` 自动先做 `.bak` 备份且保护 OS 引导项与安全启动密钥）。
- 增强 [scripts/test-qemu.py](scripts/test-qemu.py)，实时验证 `BGRT` 已加载自定义 240×64 位图而非默认 TianoCore 193×58 位图。

## v1.0.0 — 2026-12-21

- 基于上游 `edk2-stable202611` 建立通用 4MB + SMM + Secure Boot + TPM 2.0 OVMF 构建仓库。
- 新增 [patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch)：
  - 将 `PcdFirmwareVendor`、`PcdFirmwareRevision`、`PcdAcpiDefaultOemId`、`PcdAcpiDefaultOemTableId`、`PcdAcpiDefaultCreatorId`、`PcdAcpiDefaultOemRevision` 转为动态 PCD；
  - 在 `OvmfPkg/PlatformPei/OemIdentity.c` 支持优先读取 `opt/org.kiln/*` `fw_cfg` 键，并自动回退解析 `etc/smbios/smbios-tables` Type 0；
  - 动态值作用于固件自己生成的部分：`EFI_SYSTEM_TABLE` 的厂商与版本（`BdsDxe`）、`WSMT`（`WsmtDxe`）与 `BGRT`（`BootGraphicsResourceTableDxe`）表头，以及 `XSDT` 的 Creator ID（`AcpiTableDxe`）。QEMU 生成的表（`FACP`、`DSDT`、`TPM2` 等）原样安装，`RSDP`/`XSDT` 的 OEM 字段沿用 QEMU 的值，由机器属性 `x-oem-id`、`x-oem-table-id` 设置（v1.1.1 更正此条）。
- 提供跨发行版可复现脚本 [scripts/build.sh](scripts/build.sh)、[scripts/install.sh](scripts/install.sh) 及 5 场景实时 KVM 自动化验证脚本 [scripts/test-qemu.py](scripts/test-qemu.py)。
