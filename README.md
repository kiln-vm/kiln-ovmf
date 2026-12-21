# kiln-ovmf

面向 [Kiln](https://github.com/Renolis-Lyle/kiln)、[kiln-qemu](https://github.com/Renolis-Lyle/kiln-qemu) 与 [kiln-hardware-profile](https://github.com/Renolis-Lyle/kiln-hardware-profile) 的**通用动态 OEM UEFI 固件构建仓库**，基于上游 **`edk2-stable202611`**（4 MB + SMM + Secure Boot + TPM 2.0）。

## 核心特点

- **一份固件通吃所有 OEM 配方**：不需要为每个品牌单独重编 `.fd`。编译安装一次 `/etc/qemu/OVMF_CODE.secboot.4m.fd`，以后在虚拟机配置中自由切换 `lenovo-legion` / `asus-rog` / `msi-mpg` / `gigabyte-aorus` / `dell-xps` / `custom`，重启即可自动生效。
- **零侵入 `kiln` 与 `kiln-qemu`**：完全通过标准上游 QEMU 原生 `-fw_cfg` 参数传递固件身份，并自动回退读取 QEMU `etc/smbios/smbios-tables` Type 0。
- **100% 兼容上游默认行为**：不传 `-fw_cfg` 且使用默认 SMBIOS 时，保持原版 EDK II 默认值（`EDK II` / `0x00010000` / `INTEL ` / `EDK2`）。
- **与系统 4MB NVRAM 逐字节尺寸兼容**：`OVMF_CODE.secboot.4m.fd`（`3,653,632` B）与 `OVMF_VARS.secboot.4m.fd`（`540,672` B）与 Arch/Fedora/Debian 标准 4MB 安全启动固件布局完全一致，**直接复用现有 Windows NVRAM（已预置 Microsoft Secure Boot 密钥与引导项），无需重装系统**。
- **跨发行版通用**：固件产物为裸机 x86_64 UEFI 镜像，不依赖宿主机 Linux 发行版或 glibc；仓库仅存构建脚本与单份精简补丁（不纳入庞大 EDK2 源码树）。

## 动态 `fw_cfg` 接口规范（`opt/org.kiln/*`）

[patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch) 在 `PlatformPei` 阶段（早于 DXE / BDS / ACPI / SMM 驱动）动态更新 EDK II 原生动态 PCD：

| `fw_cfg` 键名 | 对应 EDK II 动态 PCD | 作用位置 | 示例值 |
| :--- | :--- | :--- | :--- |
| `opt/org.kiln/firmware-vendor` | `PcdFirmwareVendor` | `EFI_SYSTEM_TABLE->FirmwareVendor`（Windows `SystemBiosVersion` 末段） | `LENOVO`、`American Megatrends International, LLC.` |
| `opt/org.kiln/firmware-revision` | `PcdFirmwareRevision` | `EFI_SYSTEM_TABLE->FirmwareRevision`（支持 `0x` 十六进制或十进制） | `0x0001003d` |
| `opt/org.kiln/acpi-oem-id` | `PcdAcpiDefaultOemId` | OVMF 创建的 `WSMT` / `BGRT` / `RSDP` / `XSDT` / `TPM2` 表头 `OemId`（6B 空格补齐） | `LENOVO`、`ALASKA`、`DELL` |
| `opt/org.kiln/acpi-oem-table-id` | `PcdAcpiDefaultOemTableId` | 同上表头 `OemTableId`（8B 空格补齐） | `LPCN61WW`、`A M I   ` |
| `opt/org.kiln/acpi-creator-id` | `PcdAcpiDefaultCreatorId` | 同上表头 `CreatorId`（4B 空格补齐） | `LPCN`、`AMI ` |
| `opt/org.kiln/acpi-oem-revision` | `PcdAcpiDefaultOemRevision` | 同上表头 `OemRevision`（可选；有 OEM 覆写时默认对齐为 `1`） | `1` |

> **零配置自动回退**：若未传上述 `-fw_cfg` 键，但 QEMU 传入了非泛用（非 `QEMU`/`SeaBIOS`/`Bochs`/`EDK`/`OVMF`）的 `-smbios type=0`，`OemIdentity` 会自动从 SMBIOS Type 0 提取 `Vendor`、`Version` 与 `Major.Minor` 填充对应 PCD。

## 快速构建与安装

### 1. 安装构建依赖
- **Arch / CachyOS**：`sudo pacman -S --needed base-devel python nasm acpica git python-virt-firmware`
- **Ubuntu / Debian**：`sudo apt install -y build-essential python3 nasm iasl uuid-dev git`
- **Fedora**：`sudo dnf install -y gcc gcc-c++ make python3 nasm acpica-tools libuuid-devel git python3-virt-firmware`

### 2. 编译（自动拉取 `edk2-stable202611` 并校验精确尺寸）
```bash
./scripts/build.sh
```
默认会把 [assets/logo.bmp](assets/logo.bmp)（240×64 极简 24-bit BMP）打包进 `LogoDxe` 替换 EDK II 默认 TianoCore 启动图（保持 `BGRT` 表完整有效）。你也可以用环境变量自定义任意 24-bit 无压缩 BMP，或传 `LOGO_BMP=none` 保留上游原图：
```bash
LOGO_BMP=/path/to/your-logo.bmp ./scripts/build.sh
```
产物输出在 `dist/`：
- `OVMF_CODE.secboot.4m.fd`（`3,653,632` B）
- `OVMF_VARS.4m.fd`（`540,672` B，空白变量模板）
- `OVMF_VARS.secboot.4m.fd`（`540,672` B，若安装 `virt-fw-vars` 则自动预置标准 Microsoft Secure Boot 密钥）
- `SHA256SUMS.txt`

### 3. 安装到宿主机 `/etc/qemu/`（不修改系统 `/usr/share/edk2/`）
```bash
sudo ./scripts/install.sh
```
安装脚本会把固件放入 `/etc/qemu/OVMF_CODE.secboot.4m.fd`，并写入高优先级描述文件 `/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json`，Kiln 无需修改配置即可自动优先选用。

### 4. 可选：清理虚拟机 NVRAM 中冗余的固件默认启动项
虚拟机关机后，可先只读审查再按需清理 `nvram.fd` 中残留的 `UiApp` / `UEFI Misc Device` / `UEFI PXE` / `EFI Internal Shell` 等无效启动项（自动保留 `Windows Boot Manager`、安全启动密钥，并生成 `.bak` 备份）：
```bash
sudo ./scripts/clean-nvram.py /path/to/nvram.fd           # 仅查看，不修改
sudo ./scripts/clean-nvram.py --apply /path/to/nvram.fd   # 备份并清理
```

### 5. 配套插件
配合 **`kiln-hardware-profile v1.2.0+`** 使用，插件会根据当前 `preset` 自动通过 `-fw_cfg name=opt/org.kiln/...,string=...` 同步 OEM 固件身份。
