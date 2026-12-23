# kiln-ovmf

[English](README.md) | 简体中文

**`kiln-ovmf`** 是面向 [Kiln](https://github.com/kiln-vm/kiln)、[kiln-qemu](https://github.com/kiln-vm/kiln-qemu) 与 [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) 的**通用动态 OEM UEFI 固件构建仓库**，基于上游 **`edk2-stable202611`**（`4 MB + SMM + Secure Boot + TPM 2.0`）。

编译安装**一次**即可通过标准 QEMU `-fw_cfg` 在联想、华硕、微星、技嘉、戴尔或自定义 OEM 配方之间自由切换，**无需为不同品牌反复重编固件**。

> **最新版本：** `v1.1.0` · **上游基线：** `edk2-stable202611` · **跨平台性：** 裸机 x86_64 UEFI 镜像（跨 Arch / Ubuntu / Debian / Fedora 完全通用免重编）

---

## 总体架构

![kiln-ovmf 架构图](assets/architecture.svg)

---

## 工作原理与流程

### 1. 启动期动态 PCD 注入原理（PEI → DXE → 客户机系统）

```mermaid
flowchart LR
    A["QEMU 启动参数<br/>-fw_cfg opt/org.kiln/* 或<br/>-smbios type=0"] --> B["SEC / PlatformPei<br/>OemIdentity.c"]
    B --> C{"是否存在<br/>opt/org.kiln/* ?"}
    C -- "是" --> D["从 fw_cfg 读取并写入<br/>6 个动态 PCD"]
    C -- "否" --> E{"存在非泛用<br/>SMBIOS Type 0 ?"}
    E -- "是" --> F["从 etc/smbios/smbios-tables<br/>提取厂商/版本自动填充"]
    E -- "否" --> G["100% 保持原版<br/>EDK II 默认值"]
    D --> H["DXE 阶段<br/>BdsDxe / AcpiTableDxe / WsmtDxe<br/>LogoDxe (BGRT) / Tcg2Acpi"]
    F --> H
    G --> H
    H --> I["客户机读取到完全对齐的<br/>EFI_SYSTEM_TABLE 与 ACPI 表头"]
```

`OemIdentity.c` 运行在 `PlatformPei` 早期阶段，早于 `AcpiTableDxe`、`WsmtDxe`、`LogoDxe`、`Tcg2Acpi` 与 `BdsDxe` 消费固件 PCD，且刻意不读取 `etc/acpi/tables`，避免过早触发 QEMU ACPI 补丁导致 PCI BAR 地址冻结。

### 2. 构建、实时验证与部署流程

```mermaid
flowchart LR
    A["scripts/build.sh"] --> B["拉取 edk2-stable202611<br/>应用 0001 补丁与 logo.bmp"]
    B --> C["GCC 编译（4MB + SMM +<br/>Secure Boot + TPM2）"]
    C --> D["校验精确字节尺寸<br/>CODE 3,653,632 B<br/>VARS 540,672 B"]
    D --> E["预置 MS 2011/2023<br/>Secure Boot 密钥<br/>(virt-fw-vars)"]
    E --> F["scripts/test-qemu.py<br/>5 组 KVM 实时验证（13 项断言）"]
    F --> G["sudo scripts/install.sh<br/>安装至 /etc/qemu/"]
```

---

## 核心特性

- **一份固件通吃所有 OEM 配方**：只需安装一次 `/etc/qemu/OVMF_CODE.secboot.4m.fd`，虚拟机切换 `lenovo-legion` / `asus-rog` / `msi-mpg` / `gigabyte-aorus` / `dell-xps` / `custom` 重启即自动生效。
- **零侵入 `kiln` 与 `kiln-qemu`**：完全使用上游原生 QEMU `-fw_cfg` 传递固件身份，并自动回退读取 `etc/smbios/smbios-tables` Type 0。
- **100% 兼容上游默认行为**：不传 `-fw_cfg` 且使用默认 SMBIOS 时，保持原版 EDK II 默认值（`EDK II` / `0x00010000` / `INTEL ` / `EDK2`）。
- **与系统 4MB NVRAM 逐字节尺寸兼容**：`OVMF_CODE.secboot.4m.fd`（`3,653,632` B）与 `OVMF_VARS.secboot.4m.fd`（`540,672` B）与标准 Linux `edk2-ovmf` 完全一致，**直接复用现有 Windows NVRAM 与安全启动密钥，无需重装系统**。
- **自定义极简开机 Logo（`assets/logo.bmp`）**：编译时默认用原创 240×64 24-bit 无压缩 BMP 替换默认 TianoCore 启动图（保持 `BGRT` 完整有效；可通过 `LOGO_BMP=/path/to/logo.bmp` 自定义，或 `LOGO_BMP=none` 恢复原图）。
- **离线 NVRAM 启动项清理脚本（`scripts/clean-nvram.py`）**：只读审查并按需清理 `nvram.fd` 中残留的 `UiApp` / `UEFI Misc Device` / `UEFI PXE` / `EFI Internal Shell` 等冗余项，自动生成 `.bak` 备份且保留系统引导与安全启动密钥。

---

## 动态 `fw_cfg` 接口规范（`opt/org.kiln/*`）

[patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch) 将 6 个 EDK II PCD 改为 `PcdsDynamicDefault` 并在 `PlatformPei` 中动态赋值：

| `fw_cfg` 键名 | 对应 EDK II 动态 PCD | 作用位置 | 示例值 |
| :--- | :--- | :--- | :--- |
| `opt/org.kiln/firmware-vendor` | `PcdFirmwareVendor` | `EFI_SYSTEM_TABLE->FirmwareVendor`（Windows `SystemBiosVersion`） | `LENOVO`、`American Megatrends International, LLC.` |
| `opt/org.kiln/firmware-revision` | `PcdFirmwareRevision` | `EFI_SYSTEM_TABLE->FirmwareRevision`（支持 `0x` 十六进制或十进制） | `0x0001003d` |
| `opt/org.kiln/acpi-oem-id` | `PcdAcpiDefaultOemId` | `WSMT` / `BGRT` / `RSDP` / `XSDT` / `TPM2` 表头 `OemId`（6B 空格补齐） | `LENOVO`、`ALASKA`、`DELL` |
| `opt/org.kiln/acpi-oem-table-id` | `PcdAcpiDefaultOemTableId` | 同上表头 `OemTableId`（8B 空格补齐） | `LPCN61WW`、`A M I   ` |
| `opt/org.kiln/acpi-creator-id` | `PcdAcpiDefaultCreatorId` | 同上表头 `CreatorId`（4B 空格补齐） | `LPCN`、`AMI ` |
| `opt/org.kiln/acpi-oem-revision` | `PcdAcpiDefaultOemRevision` | 同上表头 `OemRevision`（可选；有 OEM 覆写时默认对齐为 `1`） | `1` |

---

## 快速上手

### 方式一：直接使用 Release 成品（免编译）

固件产物不依赖宿主机 Linux 发行版，可直接从 [Releases](https://github.com/kiln-vm/kiln-ovmf/releases) 下载 `v1.1.0` 放到 `dist/` 后执行 `sudo ./scripts/install.sh`。

### 方式二：从源码编译

1. **安装构建依赖**
   - **Arch / CachyOS**：`sudo pacman -S --needed base-devel python nasm acpica git python-virt-firmware`
   - **Ubuntu / Debian**：`sudo apt install -y build-essential python3 nasm iasl uuid-dev git`
   - **Fedora**：`sudo dnf install -y gcc gcc-c++ make python3 nasm acpica-tools libuuid-devel git python3-virt-firmware`

2. **编译**（自动拉取 `edk2-stable202611`、打补丁并校验精确尺寸）：
   ```bash
   ./scripts/build.sh
   # 可选：使用自定义 24-bit 无压缩 BMP，或 LOGO_BMP=none 保留上游原图
   LOGO_BMP=/path/to/custom.bmp ./scripts/build.sh
   ```

3. **运行实时 KVM 自动化验证**（5 组场景、13 项断言：原版默认、联想 fw_cfg + BGRT 偏移、华硕逗号转义、零 fw_cfg SMBIOS 回退、Secure Boot 强制拦截）：
   ```bash
   python3 ./scripts/test-qemu.py
   ```

4. **安装到宿主机 `/etc/qemu/`**（不改动系统 `/usr/share/edk2/`）：
   ```bash
   sudo ./scripts/install.sh
   ```
   将固件安装至 `/etc/qemu/OVMF_CODE.secboot.4m.fd` 并写入高优先级描述文件 `/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json`，Kiln 会自动优先选用。

5. **可选：清理关机态虚拟机的冗余 NVRAM 启动项**：
   ```bash
   sudo ./scripts/clean-nvram.py /path/to/nvram.fd           # 只读查看
   sudo ./scripts/clean-nvram.py --apply /path/to/nvram.fd   # 自动 .bak 备份并清理
   ```

---

## 仓库目录结构

```text
kiln-ovmf/
├── assets/
│   ├── architecture.svg                    # 总体架构图
│   └── logo.bmp                            # 原创 240×64 24-bit 开机 Logo
├── patches/
│   └── 0001-ovmf-dynamic-oem-identity.patch # 精简 7 文件 EDK II PEI/PCD 补丁
├── scripts/
│   ├── build.sh                            # 跨发行版自动拉取、构建与 Secure Boot 密钥预置脚本
│   ├── install.sh                          # 安装至 /etc/qemu/ 的脚本
│   ├── test-qemu.py                        # 5 组实时 KVM UEFI 自动化验证脚本
│   └── clean-nvram.py                      # 基于 virt-fw-vars 的离线 NVRAM 清理工具
├── CHANGELOG.md
├── README.md                               # 英文主文档（默认）
└── README.zh-CN.md                         # 简体中文文档
```

---

## 许可证

本仓库中的构建脚本、补丁、资源文件与文档采用 [Apache License 2.0](LICENSE) 许可证；构建时拉取的上游 EDK II 源码仍遵循其原有 `BSD-2-Clause-Patent` 许可证。
