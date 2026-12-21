#!/usr/bin/env python3
"""Inspect and safely clean redundant OVMF BootXXXX entries in an offline nvram.fd.

Preserves Windows Boot Manager, real OS loaders, and all Secure Boot key
variables (PK/KEK/db/dbx). Creates an automatic .bak backup before modifying.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

BOOT_VAR_RE = re.compile(r"^Boot([0-9A-Fa-f]{4})$")

# Redundant generic firmware / virtual boot entries safe to prune when an OS loader exists
PRUNE_PATTERNS = (
    "UiApp",
    "EFI Internal Shell",
    "UEFI Misc Device",
    "UEFI QEMU",
    "UEFI PXEv4",
    "UEFI PXEv6",
    "UEFI HTTPv4",
    "UEFI HTTPv6",
    "EFI Network",
    "EFI Floppy",
)


def decode_load_option_desc(hex_data: str) -> str:
    raw = bytes.fromhex(hex_data)
    if len(raw) < 8:
        return ""
    # EFI_LOAD_OPTION: Attributes (u32), FilePathListLength (u16), Description (CHAR16 NUL-terminated)
    desc_bytes = raw[6:]
    end = -1
    for i in range(0, len(desc_bytes) - 1, 2):
        if desc_bytes[i] == 0 and desc_bytes[i + 1] == 0:
            end = i
            break
    if end < 0:
        return ""
    return desc_bytes[:end].decode("utf-16-le", errors="replace")


def should_prune(desc: str) -> bool:
    for pat in PRUNE_PATTERNS:
        if desc.startswith(pat) or pat in desc:
            return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser(description="Inspect and clean redundant UEFI BootXXXX entries in nvram.fd")
    ap.add_argument("nvram", type=Path, help="Path to offline nvram.fd (VM must be stopped!)")
    ap.add_argument("--apply", action="store_true", help="Actually write cleaned nvram.fd (creates .bak backup)")
    ap.add_argument("--keep-all-non-qemu", action="store_true", help="Only prune entries containing QEMU/UiApp/Shell/Misc/PXE/HTTP")
    args = ap.parse_args()

    if not args.nvram.is_file():
        print(f"ERROR: file not found: {args.nvram}", file=sys.stderr)
        sys.exit(1)

    res = subprocess.run(
        ["virt-fw-vars", "--input", str(args.nvram), "--output-json", "-"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    store = json.loads(res.stdout.decode("utf-8"))
    variables = store.get("variables", [])

    boot_entries: dict[int, tuple[str, str]] = {}
    boot_order: list[int] = []

    for v in variables:
        name = v.get("name", "")
        m = BOOT_VAR_RE.match(name)
        if m:
            num = int(m.group(1), 16)
            desc = decode_load_option_desc(v.get("data", ""))
            boot_entries[num] = (name, desc)
        elif name == "BootOrder":
            raw = bytes.fromhex(v.get("data", ""))
            boot_order = [struct.unpack_from("<H", raw, i)[0] for i in range(0, len(raw) - 1, 2)]

    to_delete: list[str] = []
    to_keep_nums: set[int] = set()

    print(f"Inspecting {args.nvram} ({len(variables)} EFI variables):")
    for num in sorted(boot_entries):
        name, desc = boot_entries[num]
        prune = should_prune(desc)
        tag = "PRUNE" if prune else "KEEP "
        print(f"  [{tag}] {name}: {desc!r}")
        if prune:
            to_delete.append(name)
        else:
            to_keep_nums.add(num)

    if not to_keep_nums:
        print("ABORT: refusing to prune because no OS boot entry would remain.", file=sys.stderr)
        sys.exit(2)

    new_order = [n for n in boot_order if n in to_keep_nums]
    for n in sorted(to_keep_nums):
        if n not in new_order:
            new_order.append(n)

    print(f"Current BootOrder: {[f'{n:04X}' for n in boot_order]}")
    print(f"Cleaned BootOrder: {[f'{n:04X}' for n in new_order]}")

    if not to_delete and new_order == boot_order:
        print("Already clean; nothing to do.")
        return

    if not args.apply:
        print("Dry-run only. Re-run with --apply (while VM is stopped) to apply changes.")
        return

    backup = args.nvram.with_suffix(args.nvram.suffix + ".bak")
    shutil.copy2(args.nvram, backup)
    print(f"Backup saved to {backup}")

    # Filter variables and rewrite BootOrder in JSON store, then load via virt-fw-vars
    new_vars = []
    del_set = set(to_delete)
    for v in variables:
        name = v.get("name", "")
        if name in del_set:
            continue
        if name == "BootOrder":
            v = dict(v)
            v["data"] = b"".join(struct.pack("<H", n) for n in new_order).hex()
        new_vars.append(v)

    store["variables"] = new_vars
    tmp_json = args.nvram.with_suffix(".clean.json")
    tmp_out = args.nvram.with_suffix(".clean.fd")
    try:
        tmp_json.write_text(json.dumps(store), encoding="utf-8")
        # Rebuild clean varstore on top of blank template matching same size if possible,
        # or delete pruned BootXXXX + update BootOrder directly in-place via virt-fw-vars.
        cmd = ["virt-fw-vars", "--input", str(args.nvram), "--output", str(tmp_out)]
        for name in to_delete:
            cmd.extend(["--delete", name])
        # Update BootOrder by passing a minimal JSON with only BootOrder
        order_var = [v for v in new_vars if v.get("name") == "BootOrder"]
        if order_var:
            order_json = args.nvram.with_suffix(".order.json")
            order_json.write_text(json.dumps({"version": store.get("version", 2), "variables": order_var}), encoding="utf-8")
            cmd.extend(["--set-json", str(order_json)])
        else:
            order_json = None
        subprocess.run(cmd, check=True)
        if order_json and order_json.exists():
            order_json.unlink()
        if tmp_out.stat().st_size != args.nvram.stat().st_size:
            raise RuntimeError(f"Output size mismatch: {tmp_out.stat().st_size} != {args.nvram.stat().st_size}")
        shutil.move(str(tmp_out), str(args.nvram))
        print(f"Cleaned {len(to_delete)} redundant boot entries in {args.nvram}")
    finally:
        for p in (tmp_json, tmp_out):
            if p.exists():
                p.unlink()


if __name__ == "__main__":
    main()
