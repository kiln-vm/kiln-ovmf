<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/banner-zh-light.svg">
  <img alt="kiln-ovmf — 面向 Kiln 与 QEMU 的通用动态 OEM UEFI 固件" src="docs/images/banner-zh-light.svg" width="100%">
</picture>

<p>
  <a href="https://github.com/kiln-vm/kiln-ovmf/releases"><img alt="Release" src="https://img.shields.io/github/v/release/kiln-vm/kiln-ovmf?style=flat-square&color=0f766e"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/kiln-vm/kiln-ovmf?style=flat-square"></a>
  <img alt="Upstream: edk2-stable202611" src="https://img.shields.io/badge/upstream-edk2--stable202611-0f766e?style=flat-square">
  <img alt="Platform: x86_64 q35" src="https://img.shields.io/badge/platform-x86__64%20q35-555?style=flat-square">
  <img alt="Flash: 4 MB + SMM + Secure Boot + TPM 2.0" src="https://img.shields.io/badge/flash-4MB%20%C2%B7%20SMM%20%C2%B7%20SB%20%C2%B7%20TPM2-555?style=flat-square">
</p>

<p><a href="README.md">English</a> · <b>简体中文</b></p>

<p>
  <a href="#概览">概览</a> ·
  <a href="#功能特性">功能特性</a> ·
  <a href="#架构">架构</a> ·
  <a href="#运行效果">运行效果</a> ·
  <a href="#安装">安装</a> ·
  <a href="#配置">配置</a> ·
  <a href="#生态">生态</a>
</p>

</div>

kiln-ovmf 基于上游 EDK II `edk2-stable202611` 构建一份 OVMF（QEMU/KVM 客户机用的 UEFI 固件），并打上一个小补丁：固件厂商、固件版本以及 ACPI 表头里的 OEM 字段改为运行时取值，由 QEMU 通过 `-fw_cfg` 传入。它面向使用 [Kiln](https://github.com/kiln-vm/kiln) 或直接使用 QEMU、希望每台虚拟机呈现一致 OEM 固件身份的用户。不必为每个厂商各编一份固件：安装一份 4 MB 安全启动镜像，启动虚拟机时再决定它的身份。

> [!TIP]
> **推荐搭配：完整的 kiln-vm 组件。** 用 [Kiln](https://github.com/kiln-vm/kiln) 管理虚拟机，用 [kiln-qemu](https://github.com/kiln-vm/kiln-qemu) 作为 QEMU、[kiln-ovmf](https://github.com/kiln-vm/kiln-ovmf) 作为 UEFI 固件，加上 [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) 生成一致的 OEM 硬件身份，最后在 Windows 里用 [kiln-vm-check](https://github.com/kiln-vm/kiln-vm-check) 核对。各组件也能单独搭配原版 QEMU 和 OVMF 使用，但只有整套配合，同一份身份才能贯穿 SMBIOS、ACPI、PCI 和固件：kiln-qemu 的 0002–0004 补丁提供 kiln-hardware-profile 写入的 QEMU 参数，kiln-ovmf 把身份写进固件自己生成的表。

## 概览

仓库包含补丁、开机 Logo 和四个脚本：构建、安装、KVM 实机测试，以及离线 NVRAM 启动项清理。每个 Release 都附带编译好的镜像，构建不是必需步骤。

| | |
| :--- | :--- |
| **最新版本** | [`v1.1.1`](https://github.com/kiln-vm/kiln-ovmf/releases/tag/v1.1.1)（2026-12-23） |
| **上游基线** | `edk2-stable202611`（[tianocore/edk2](https://github.com/tianocore/edk2)） |
| **固件构建** | `OvmfPkgX64`、`RELEASE`、GCC：4 MB 闪存、SMM、安全启动、TPM 2.0 |
| **产物** | `OVMF_CODE.secboot.4m.fd`、`OVMF_VARS.4m.fd`、`OVMF_VARS.secboot.4m.fd`（已预置微软密钥） |
| **语言** | EDK II C（补丁），Bash 与 Python（脚本） |
| **平台** | 支持 KVM 的 x86_64 Linux 宿主机；QEMU `q35` 机型并开启 `smm=on` |
| **许可证** | 本仓库为 [Apache-2.0](LICENSE)；构建时拉取的 EDK II 源码仍为 `BSD-2-Clause-Patent` |
| **相关仓库** | [kiln](https://github.com/kiln-vm/kiln) · [kiln-qemu](https://github.com/kiln-vm/kiln-qemu) · [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) · [kiln-vm-check](https://github.com/kiln-vm/kiln-vm-check) |

## 功能特性

### 启动时决定固件身份

- **六个动态 PCD。** 补丁把 `PcdFirmwareVendor`、`PcdFirmwareRevision`、`PcdAcpiDefaultOemId`、`PcdAcpiDefaultOemTableId`、`PcdAcpiDefaultCreatorId`、`PcdAcpiDefaultOemRevision` 放进 `OvmfPkgX64.dsc`（以及 `OvmfPkgIa32X64.dsc`）的 `[PcdsDynamicDefault]`，默认值仍是原版 EDK II 的值。
- **在 PEI 阶段从 `fw_cfg` 赋值。** 新增的 `OvmfPkg/PlatformPei/OemIdentity.c` 在 `PlatformPei` 中读取 `opt/org.kiln/*` 键，用 `PcdSet*S()` 写入 PCD。之后的 DXE 驱动照常取值：`BdsDxe` 填写 `EFI_SYSTEM_TABLE`，`WsmtDxe` 与 `BootGraphicsResourceTableDxe` 生成 WSMT、BGRT 表头，`AcpiTableDxe` 把创建者 ID 用于 XSDT。
- **逐键生效，可任选子集。** 每个键都是可选的。给出的键始终优先；缺少的键尽量从 SMBIOS Type 0 取值，取不到就保留原版默认值。只设置三个 ACPI ID 中的任意一个而不给 `acpi-oem-revision` 时，OEM 修订号会设为 `1`。
- **SMBIOS Type 0 回退。** 一个键都不给时，只要有 `-smbios type=0,vendor=…,version=…,release=…`，且厂商不是通用名（以 `QEMU`、`SeaBIOS`、`Bochs`、`EDK`、`OVMF` 开头的会被忽略），就足够了：厂商成为固件厂商，BIOS release 的 `主.次` 版本成为 `0xMMMMmmmm` 形式的固件版本，OEM ID、表 ID、创建者 ID 从厂商和版本字符串推导（见[配置](#配置)）。
- **只用标准 QEMU。** 键就是普通的 `-fw_cfg name=…,string=…` 参数，不需要给 QEMU 打补丁。[运行效果](#运行效果)中的运行用的就是宿主机发行版自带的 QEMU 11.1.4。
- **默认不改变任何东西。** 不给键、也没有非通用的 Type 0 时，客户机看到的就是原版取值：`EDK II`、`0x00010000`、`INTEL `、`EDK2`。
- **OVMF 自建的 Type 0 同步跟随。** `SmbiosPlatformDxe` 改为动态读取 `PcdFirmwareVendor`，因此 QEMU 没有提供 Type 0 时，OVMF 自己补上的 SMBIOS Type 0 记录里的厂商与固件厂商一致。

### 固件构建

- **4 MB、SMM、安全启动、TPM 2.0。** `scripts/build.sh` 以 `FD_SIZE_4MB`、`SMM_REQUIRE`、`SECURE_BOOT_ENABLE`、`TPM2_ENABLE`、IPv6、HTTP 启动和 TLS 构建 `OvmfPkg/OvmfPkgX64.dsc`，不内置 UEFI Shell（`BUILD_SHELL=FALSE`）。
- **精确尺寸校验。** `OVMF_CODE` 不是 3,653,632 字节、`OVMF_VARS` 不是 540,672 字节时构建直接失败。这与发行版 `edk2` x64 `4m` 镜像的 4 MB 布局相同，因此已有的每虚拟机 4 MB 变量存储可以直接配合这份代码镜像使用。
- **预置微软密钥。** 安装了 `virt-fw-vars`（python-virt-firmware）时，构建还会用 `--enroll-microsoft --secure-boot` 生成 `OVMF_VARS.secboot.4m.fd`：微软 PK、KEK CA 2011 与 2K CA 2023，`db` 中是 2011/2023 的 Windows、UEFI 与 Option ROM CA（清单见[运行效果](#运行效果)）。
- **输入可复现。** 脚本把 `EDK2_TAG` 指定的标签浅克隆到 `.cache/edk2`，只同步构建所需的子模块，每次构建前重置源码树并应用 `patches/` 下的全部补丁。

### 开机 Logo

- **原创 240×64 Logo。** `assets/logo.bmp`（24 位无压缩 BMP）替换 `MdeModulePkg/Logo/Logo.bmp`，开机画面和 BGRT 图像都换成这个 Logo，不再是 TianoCore 图标；BGRT 表保持有效。
- **可替换。** `LOGO_BMP=/path/to/file.bmp` 使用另一张无压缩 Windows BMP（脚本会检查 `BM` 文件头）；`LOGO_BMP=none` 保留上游 Logo。

### 工具

- **安装脚本与 QEMU 固件描述文件。** `scripts/install.sh` 把镜像复制到 `/etc/qemu/`，并写入 `/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json`（特性含 `enrolled-keys`、`requires-smm`、`secure-boot` 等）。Kiln 按文件名顺序读取 `/usr/share/qemu/firmware` 和 `/etc/qemu/firmware` 下的描述文件，需要安全启动时选第一个同时具备 `secure-boot` 与 `enrolled-keys` 的；`40-` 排在发行版的 `50-…` 之前。
- **KVM 实机测试。** `scripts/test-qemu.py` 在 KVM 下启动固件五次，临时 ESP 上放一个 UEFI Shell，共检查 13 项：原版默认值、联想键组（含 BGRT 中 240×64 Logo 的偏移）、带转义逗号的华硕/AMI 键组、SMBIOS 回退，以及预置密钥的安全启动会拒绝未签名的 Shell。
- **离线 NVRAM 清理。** `scripts/clean-nvram.py` 列出已关机虚拟机变量存储中的 `Boot####` 项，把通用固件启动项（`UiApp`、`EFI Internal Shell`、`UEFI Misc Device`、`UEFI QEMU`、PXE、HTTP、`EFI Network`、`EFI Floppy`）标记为待删除。默认只读演练；`--apply` 先写 `.bak` 备份，如果删完一项都不剩则拒绝执行。

## 架构

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/architecture-zh-light.svg">
  <img alt="kiln-ovmf 架构：上方是从 edk2-stable202611 到 /etc/qemu 的构建流程，下方是 fw_cfg 键经 PlatformPei 与动态 PCD 到 DXE 驱动和客户机的启动流程" src="docs/images/architecture-zh-light.svg" width="100%">
</picture>

**构建（每台宿主机一次）。** `build.sh` 拉取上游标签，应用 `patches/0001-ovmf-dynamic-oem-identity.patch` 和 Logo，编译、校验尺寸并预置密钥。`install.sh` 把镜像和描述文件放到 `/etc/qemu/` 下，不触碰发行版的 `/usr/share/edk2/`。

**启动（每次开机）。** QEMU 把代码镜像映射为 pflash unit 0，把每台虚拟机自己的变量存储副本映射为 unit 1，并通过 `fw_cfg` 提供 `opt/org.kiln/*` 键和它的 SMBIOS 表。`OemIdentity.c` 在 `PlatformPei` 中逐个字段确定取值（键 → Type 0 → 默认值），写入动态 PCD 数据库。原本就读取这些 PCD 的 DXE 驱动据此生成系统表和固件自己的 ACPI 表，于是客户机看到的每个字段都只有一个一致的值。

闪存镜像对本身的布局，字节数读自发布镜像的固件卷头（v1.1.0 与 v1.1.1 相同）：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flash-layout-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/flash-layout-zh-light.svg">
  <img alt="4 MB 闪存布局：OVMF_CODE 3,653,632 字节（FVMAIN_COMPACT 与 SECFV），OVMF_VARS 540,672 字节（变量存储、FTW 工作块与备用区）" src="docs/images/flash-layout-zh-light.svg" width="100%">
</picture>

## 工作原理

### 在 PEI 中确定每个字段

```mermaid
flowchart LR
    A["QEMU 启动<br/>-fw_cfg opt/org.kiln/*<br/>-smbios type=0,…"] --> B["PlatformPei<br/>CompleteInitialization()<br/>OemIdentityInitialization()"]
    B --> C{"键存在<br/>且非空？"}
    C -- "是" --> D["使用键的值"]
    C -- "否" --> E{"etc/smbios/smbios-tables 中<br/>有非通用厂商的 Type 0？"}
    E -- "是" --> F["从 Type 0 的<br/>厂商 / 版本 / release 推导"]
    E -- "否" --> G["保留原版默认值"]
    D --> H["PcdSet*S()<br/>动态 PCD 数据库"]
    F --> H
    G --> H
    H --> I["DXE：BdsDxe · SmbiosPlatformDxe<br/>WsmtDxe · BGRT · AcpiTableDxe"]
    I --> J["客户机：EFI 系统表、<br/>WSMT 与 BGRT 表头"]
```

**为什么放在 PEI。** DXE 驱动在生成系统表和 ACPI 表时读取这些 PCD，所以取值必须在 DXE 开始前确定。`PlatformPei` 本来就读取 `fw_cfg`，在这里写入的动态 PCD 会经 PCD 数据库带入 DXE。`OemIdentity.c` 只读取自己的键和 `etc/smbios/smbios-tables` 的前 1,024 字节，从不读取 `etc/acpi/tables`：这些表由 QEMU 在固件第一次读取时生成，必须等到 PCI 资源分配完成之后。

**如何解析。** 键值用 `QemuFwCfgGetAsString` 读取，去掉末尾的 CR/LF；版本号接受 `0x` 十六进制或十进制，最大 `0xFFFFFFFF`。厂商字符串扩展为 UCS-2，最多保留 63 个字符。ACPI ID 按 6、8、4 字节截断或用空格补齐，不可打印的字节变为空格；表 ID 和创建者 ID 以小端序打包进 64 位和 32 位 PCD。

### 构建、验证与安装

```mermaid
flowchart LR
    A["scripts/build.sh"] --> B["克隆 edk2-stable202611<br/>到 .cache/edk2"]
    B --> C["应用 patches/*.patch<br/>复制 assets/logo.bmp"]
    C --> D["构建 OvmfPkgX64<br/>4MB · SMM · SB · TPM2"]
    D --> E{"CODE = 3,653,632 B<br/>VARS = 540,672 B？"}
    E -- "否" --> X["exit 1"]
    E -- "是" --> F["dist/ + virt-fw-vars<br/>--enroll-microsoft"]
    F --> G["python3 scripts/test-qemu.py"]
    G --> H["sudo ./scripts/install.sh"]
```

## 运行效果

以下输出均来自在 x86_64 KVM 宿主机上实际运行发布镜像（v1.1.0 与 v1.1.1 相同）的结果。

### 客户机看到什么

由固件直接引导的 Linux 内核会打印固件厂商和它找到的 ACPI 表头。下面这个辅助函数用宿主机自带的 `qemu-system-x86_64`（QEMU 11.1.4）启动 Release 镜像，只保留这几行；`snapshot=on` 保证变量存储不被改动：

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

同一份固件启动三次：不给任何输入、给五个 `opt/org.kiln/*` 键、只给一条 SMBIOS Type 0 记录：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/term-guest-view-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/term-guest-view-light.svg">
  <img alt="客户机内核日志：无输入时为 EDK II / INTEL EDK2；给 fw_cfg 键和 SMBIOS 回退时均为 LENOVO / LENOVO LPCN61WW LPCN">
</picture>

内核日志里没有固件版本号；`scripts/test-qemu.py` 用 UEFI Shell 的 `ver` 命令检查它，上面的键组和 `release=1.61` 回退都会打印 `UEFI v2.70 (LENOVO, 0x0001003D)`。

### 开机画面

自定义 Logo，在同类启动过程中、操作系统绘制任何内容之前，通过 QEMU 的 `screendump` 截取：

<p align="center"><img alt="kiln-ovmf 开机画面：黑底上的 240x64 Logo，两条横线中间一个小菱形" src="docs/images/boot-screen.png" width="640"></p>

### Release 镜像

校验和、`build.sh` 强制要求的精确尺寸，以及 `OVMF_VARS.secboot.4m.fd` 中预置的安全启动变量：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/term-release-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/term-release-light.svg">
  <img alt="sha256sum -c 对全部 Release 文件报告 OK；尺寸 3653632 与 540672；virt-fw-vars 列出微软 PK、KEK、db 证书以及 SecureBootEnable ON">
</picture>

### 清理启动项

一台带空白磁盘和 virtio 网卡的虚拟机首次启动后的变量存储，用清理脚本检查（只读演练，没有写入）：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/term-clean-nvram-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/term-clean-nvram-light.svg">
  <img alt="clean-nvram.py 保留 BootManagerMenuApp 与 EFI Firmware Setup，把 UEFI Misc Device、PXE、HTTP 项标记为待删除">
</picture>

## 环境要求

| 用途 | 需要 |
| :--- | :--- |
| 运行固件 | 支持 KVM 的 x86_64 宿主机；QEMU（推荐 [kiln-qemu](https://github.com/kiln-vm/kiln-qemu)）`q35` 机型、`smm=on` 以及 `-global driver=cfi.pflash01,property=secure,value=on`（镜像以 `SMM_REQUIRE` 构建） |
| 安装 | root 权限，用于写 `/etc/qemu/` |
| 构建 | `git`、`gcc`、`g++`、`make`、`python3`、`nasm`、`iasl`（由 `build.sh` 检查），libuuid 头文件，能访问 GitHub；生成预置微软密钥的变量存储需要 `virt-fw-vars` |
| 测试 | KVM、`mkfs.fat`（dosfstools）、`mmd`/`mcopy`（mtools）、`/usr/share/qemu` 中的 QEMU 数据文件，以及 `build.sh` 默认构建的、带 `acpiview` 的 UEFI Shell |
| 清理 NVRAM | `virt-fw-vars`；虚拟机必须已关机 |

## 安装

### 使用 Release（无需构建）

`.fd` 镜像与宿主机发行版无关。把 Release 附件下载到 `dist/` 后安装：

```bash
git clone https://github.com/kiln-vm/kiln-ovmf.git && cd kiln-ovmf
gh release download v1.1.1 -R kiln-vm/kiln-ovmf -D dist
(cd dist && sha256sum -c SHA256SUMS.txt)
sudo ./scripts/install.sh
```

没有 `gh` 时，从 [Release 页面](https://github.com/kiln-vm/kiln-ovmf/releases/tag/v1.1.1)下载 `OVMF_CODE.secboot.4m.fd`、`OVMF_VARS.secboot.4m.fd` 和 `SHA256SUMS.txt`。`install.sh` 也可以指定其他目录：`sudo ./scripts/install.sh /path/to/images`。

### 从源码构建

1. 安装构建工具：

   | 发行版 | 命令 |
   | :--- | :--- |
   | Arch / CachyOS | `sudo pacman -S --needed base-devel python nasm acpica git python-virt-firmware` |
   | Ubuntu / Debian | `sudo apt install -y build-essential python3 nasm iasl uuid-dev git` |
   | Fedora | `sudo dnf install -y gcc gcc-c++ make python3 nasm acpica-tools libuuid-devel git python3-virt-firmware` |

2. 构建。第一次运行会把 EDK II 克隆到 `.cache/edk2` 并编译 BaseTools：

   ```bash
   ./scripts/build.sh
   LOGO_BMP=/path/to/logo.bmp ./scripts/build.sh   # 换用另一张 24 位无压缩 BMP
   LOGO_BMP=none ./scripts/build.sh                # 保留上游 TianoCore Logo
   ```

3. 测试（可选，见[开发](#开发)），然后安装：

   ```bash
   sudo ./scripts/install.sh
   ```

`install.sh` 总会替换 `/etc/qemu/OVMF_CODE.secboot.4m.fd`，但变量存储模板 `/etc/qemu/OVMF_VARS.secboot.4m.fd` 只在不存在时安装；需要替换时设置 `FORCE_VARS=1`。已有的每虚拟机变量存储不会被改动。

## 快速开始

使用 Kiln 时无需其他操作：执行 `install.sh` 后，Kiln 会为安全启动虚拟机选中这个描述文件，[kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) 插件会为它的预设生成 `opt/org.kiln/*` 键。

直接使用 QEMU 时，给每台虚拟机复制一份变量存储，再加上需要的键：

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

## 使用

### 逗号转义

QEMU 用逗号分隔 `-fw_cfg` 的选项，值里的逗号要写两次：

```bash
-fw_cfg name=opt/org.kiln/firmware-vendor,string=American Megatrends International,, LLC.
```

固件随后报告 `American Megatrends International, LLC.`（由 `test-qemu.py` 检查）。

### 只用 SMBIOS

如果你的配置已经传入 BIOS Information 记录，可以不给键：

```bash
-smbios type=0,vendor=LENOVO,version=LPCN61WW,date=01/15/2025,release=1.61
```

得到的结果是厂商 `LENOVO`、版本 `0x0001003D`、OEM ID `LENOVO`、表 ID `LPCN61WW`、创建者 ID `LPCN`，与上面的键组相同。键和 Type 0 可以混用：逐字段以给出的键为准。

### 作用范围：哪些表跟随键

这些键改变的是固件自己生成的内容；QEMU 生成的表按 QEMU 写的原样安装。以下是在 QEMU 11.1.4（`q35`，带与不带 `tpm-crb`）下从客户机内核日志观察到的结果：

| 客户机可见项 | 由谁生成 | 是否跟随 `opt/org.kiln/*` |
| :--- | :--- | :--- |
| `EFI_SYSTEM_TABLE` 厂商与版本 | `BdsDxe` | 是 |
| WSMT、BGRT 表头（OEM ID、表 ID、OEM 修订号、创建者 ID） | `WsmtDxe`、`BootGraphicsResourceTableDxe` | 是 |
| XSDT 创建者 ID | `AcpiTableDxe` | 是 |
| RSDP 的 OEM ID；XSDT 的 OEM ID、表 ID、OEM 修订号 | `AcpiTableDxe`，从 QEMU 的 FADT 复制 | 否 |
| FACP、DSDT、APIC、HPET、MCFG、WAET、TPM2 | QEMU（`etc/acpi/tables`） | 否 |
| ACPI 创建者修订号 `01000013` | EDK II 固定值 | 否 |

QEMU 自己的表从 `q35` 机型属性 `x-oem-id` 和 `x-oem-table-id` 取 OEM ID 与表 ID，RSDP 和 XSDT 随之跟随。kiln-hardware-profile 会在生成 `fw_cfg` 键的同时设置这两个属性，所以两边带的是同一个身份。

## 配置

### `fw_cfg` 键

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/identity-map-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/identity-map-zh-light.svg">
  <img alt="每个 opt/org.kiln 键经 SMBIOS Type 0 回退和动态 PCD 到客户机可见字段的对应关系" src="docs/images/identity-map-zh-light.svg" width="100%">
</picture>

| 键 | PCD（原版默认值） | 设置的内容 | 格式 | Type 0 回退 |
| :--- | :--- | :--- | :--- | :--- |
| `opt/org.kiln/firmware-vendor` | `PcdFirmwareVendor`（`EDK II`） | `EFI_SYSTEM_TABLE.FirmwareVendor`；OVMF 自建 Type 0 的厂商 | ASCII，最多 63 个字符 | 厂商字符串 |
| `opt/org.kiln/firmware-revision` | `PcdFirmwareRevision`（`0x00010000`） | `EFI_SYSTEM_TABLE.FirmwareRevision` | `0x…` 十六进制或十进制，32 位 | BIOS release 主/次版本，按 `major << 16 \| minor`，两者都不是 `0xFF` 时 |
| `opt/org.kiln/acpi-oem-id` | `PcdAcpiDefaultOemId`（`INTEL `） | WSMT、BGRT 的 OEM ID | 6 字节，空格补齐 | 厂商的前 6 个字母或数字，转大写 |
| `opt/org.kiln/acpi-oem-table-id` | `PcdAcpiDefaultOemTableId`（`EDK2    `） | WSMT、BGRT 的 OEM 表 ID | 8 字节，空格补齐 | 版本字符串的前 8 个字符 |
| `opt/org.kiln/acpi-creator-id` | `PcdAcpiDefaultCreatorId`（4 个空格） | WSMT、BGRT、XSDT 的创建者 ID | 4 字节，空格补齐 | 版本（否则用厂商）的前 4 个字母或数字，转大写 |
| `opt/org.kiln/acpi-oem-revision` | `PcdAcpiDefaultOemRevision`（`0x00000002`） | WSMT、BGRT 的 OEM 修订号 | `0x…` 十六进制或十进制，32 位 | 无；设置了上面任一 ACPI ID 时为 `1` |

空值和无法解析的值会被忽略，等同于没有这个键。只有前五个键中至少缺一个时才会查看 SMBIOS 回退。

### 构建变量（`scripts/build.sh`）

| 变量 | 默认值 | 含义 |
| :--- | :--- | :--- |
| `EDK2_TAG` | `edk2-stable202611` | 要克隆的上游标签 |
| `EDK2_REPO` | `https://github.com/tianocore/edk2.git` | 上游仓库 |
| `EDK2_DIR` | `.cache/edk2` | 工作目录；打补丁前执行 `git reset --hard` 与 `git clean -fd OvmfPkg/` |
| `OUT_DIR` | `dist` | 镜像和 `SHA256SUMS.txt` 的输出目录 |
| `LOGO_BMP` | `assets/logo.bmp` | 开机 Logo；`none` 保留上游 Logo |
| `ENROLL_KEYS` | `1` | 为 `1` 且有 `virt-fw-vars` 时生成 `OVMF_VARS.secboot.4m.fd` |
| `BUILD_TEST_SHELL` | `1` | 为 `1` 时同时构建 `test-qemu.py` 启动用的 ShellPkg UEFI Shell（带 `acpiview`） |
| `JOBS` | `nproc` | 并行任务数 |

### 安装参数（`scripts/install.sh`）

| 输入 | 默认值 | 含义 |
| :--- | :--- | :--- |
| 第一个参数 | `dist` | 存放 `OVMF_CODE.secboot.4m.fd` 与 `OVMF_VARS.secboot.4m.fd` 的目录 |
| `FORCE_VARS` | `0` | 为 `1` 时覆盖已有的 `/etc/qemu/OVMF_VARS.secboot.4m.fd` |

安装的文件：`/etc/qemu/OVMF_CODE.secboot.4m.fd`、`/etc/qemu/OVMF_VARS.secboot.4m.fd`、`/etc/qemu/firmware/40-edk2-ovmf-x86_64-secure-enrolled-4m.json`（目标 `x86_64`，机型 `pc-q35-*`；特性 `acpi-s3`、`acpi-s4`、`amd-sev`、`enrolled-keys`、`requires-smm`、`secure-boot`、`verbose-dynamic`）。

## 命令参考

| 命令 | 作用 |
| :--- | :--- |
| `./scripts/build.sh` | 拉取、打补丁、构建、校验尺寸、预置密钥，输出到 `dist/` |
| `sudo ./scripts/install.sh [DIR]` | 把镜像和固件描述文件安装到 `/etc/qemu/` |
| `python3 scripts/test-qemu.py [CODE] [VARS] [SHELL]` | 五次 KVM 实机启动，13 项断言 |
| `./scripts/clean-nvram.py NVRAM` | 列出 `Boot####` 项和清理后的 `BootOrder`（只读演练） |
| `./scripts/clean-nvram.py --apply NVRAM` | 备份为 `NVRAM.bak`，删除标记项，重写 `BootOrder` |

`test-qemu.py` 的参数默认依次为 `.cache/edk2/Build/OvmfX64/RELEASE_GCC/FV/OVMF_CODE.fd`、`…/OVMF_VARS.fd`，以及 ShellPkg 的构建产物 `.cache/edk2/Build/Shell/RELEASE_GCC/X64/Shell_EA4BB293-2D7F-4456-A681-1F22F42CD0BC.efi`。除非设置 `BUILD_TEST_SHELL=0`，`build.sh` 会构建这个 Shell；也可以用第三个参数传入其他 Shell，但必须包含 `acpiview`。QEMU 依次取 `QEMU_BIN`、`/opt/kiln-qemu/bin/qemu-system-x86_64`、`PATH` 中的版本。只有 `/etc/qemu/OVMF_VARS.secboot.4m.fd` 存在时才运行安全启动用例。

`clean-nvram.py` 只在虚拟机关机时运行；`/var/lib/kiln/vms/<ID>/` 下的文件可能需要 `sudo`。

## 生态

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ecosystem-zh-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/images/ecosystem-zh-light.svg">
  <img alt="Kiln 生态：kiln-hardware-profile、kiln、kiln-qemu、kiln-ovmf、kiln-vm-check" src="docs/images/ecosystem-zh-light.svg" width="100%">
</picture>

| 仓库 | 角色 | 最新版本 | 语言 |
| :--- | :--- | :--- | :--- |
| [kiln](https://github.com/kiln-vm/kiln) | 编排器：`kilnd` 守护进程 + `kiln` 命令行 | v0.9.3 | Rust |
| [kiln-qemu](https://github.com/kiln-vm/kiln-qemu) | QEMU 11.1.4 + 按子系统划分的补丁 | v1.2.0 | C |
| [kiln-ovmf](https://github.com/kiln-vm/kiln-ovmf) | 动态 OEM UEFI 固件（edk2-stable202611） | v1.1.1 | EDK II / Python |
| [kiln-hardware-profile](https://github.com/kiln-vm/kiln-hardware-profile) | Plan v2 插件：一致的 OEM 硬件身份 | v1.4.0 | Python |
| [kiln-vm-check](https://github.com/kiln-vm/kiln-vm-check) | Windows 客户机身份与一致性检查工具 | v1.2.0 | Go |

kiln-ovmf 是其中的固件环节：Kiln 通过 QEMU 固件描述文件找到它，kiln-hardware-profile 提供 `opt/org.kiln/*` 键，kiln-vm-check 在 Windows 客户机内读取最终呈现的身份。

## 文档

- [CHANGELOG.md](CHANGELOG.md)：版本说明。
- [patches/0001-ovmf-dynamic-oem-identity.patch](patches/0001-ovmf-dynamic-oem-identity.patch)：完整的 EDK II 改动（7 个文件）。

## 开发

```bash
./scripts/build.sh                                  # 构建到 dist/
python3 scripts/test-qemu.py \
  dist/OVMF_CODE.secboot.4m.fd dist/OVMF_VARS.4m.fd /path/to/Shell.efi
```

`test-qemu.py` 使用未预置密钥的 `OVMF_VARS.4m.fd`，以便未签名的 Shell 能运行；安全启动用例使用 `/etc/qemu/OVMF_VARS.secboot.4m.fd`。每个用例在临时目录中启动，通过时打印 `[PASS] 名称`，遇到第一个 `[FAIL]` 即停止并输出串口记录。

README 中的图片由 Kiln 工作区的 `tools/readme-art/kiln-ovmf.py` 重新生成；终端截图重放的是[运行效果](#运行效果)中展示的真实输出。

## 目录结构

```text
kiln-ovmf/
├── assets/
│   └── logo.bmp                              # 240×64 24 位开机 Logo（构建输入）
├── docs/images/                              # README 图片（明暗两套 SVG、开机画面 PNG）
├── patches/
│   └── 0001-ovmf-dynamic-oem-identity.patch  # 动态 PCD + PlatformPei/OemIdentity.c
├── scripts/
│   ├── build.sh                              # 拉取、打补丁、构建、校验尺寸、预置密钥
│   ├── install.sh                            # 安装到 /etc/qemu 并写固件描述文件
│   ├── test-qemu.py                          # 5 个用例的 KVM 实机测试
│   └── clean-nvram.py                        # 离线 Boot#### 清理（virt-fw-vars）
├── CHANGELOG.md
├── LICENSE
├── README.md
└── README.zh-CN.md
```

`dist/` 和 `.cache/` 由脚本生成，已被 git 忽略。

## 许可证

本仓库中的脚本、补丁、Logo 与文档采用 [Apache License 2.0](LICENSE)。构建时拉取的 EDK II 源码仍遵循其 `BSD-2-Clause-Patent` 许可证。
