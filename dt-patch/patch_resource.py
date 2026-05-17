#!/usr/bin/env python3
"""
Patch a Rockchip resource.img (or a raw resource-partition backup) by removing
the `disable-win-move` property from the active rev01 DTB and updating its
SHA1 in the RSCE entry header.

The vop2 driver rejects atomic commits that resize/move a plane while
`disable-win-move` is set, which prevents Kodi from compositing the OSD GUI
plane on top of the video plane. Removing this property is the one-time
device-tree change required by this project.

Usage:
    ./patch_resource.py --in resource.img --out resource.patched.img
    ./patch_resource.py --in p4.partition.backup --out p4.partition.patched.img \\
        --target rk3588-nanopi6-rev01.dtb

Requires: `dtc` (apt: device-tree-compiler) and python 3.8+.
"""
import argparse, hashlib, os, re, shutil, struct, subprocess, sys, tempfile


def patch(src, dst, target_name):
    if not os.path.exists(src):
        sys.exit(f"input not found: {src}")
    shutil.copy(src, dst)
    data = bytearray(open(dst, "rb").read())

    target = target_name.encode()
    pos = data.find(target)
    if pos < 0:
        sys.exit(f"target DTB '{target_name}' not found in {src}")
    entr_pos = pos - 4
    if bytes(data[entr_pos:entr_pos + 4]) != b"ENTR":
        sys.exit(f"no ENTR header at expected offset {hex(entr_pos)}")

    sectors_off = struct.unpack("<I", data[entr_pos + 0x104:entr_pos + 0x108])[0]
    size = struct.unpack("<I", data[entr_pos + 0x108:entr_pos + 0x10c])[0]
    old_sha1 = data[entr_pos + 0xe0:entr_pos + 0xf4].hex()
    blob_off = sectors_off * 512
    print(f"  {target_name}: ENTR@{hex(entr_pos)} blob@{hex(blob_off)} size={size}")
    print(f"    old SHA1: {old_sha1}")

    orig_blob = bytes(data[blob_off:blob_off + size])
    actual = hashlib.sha1(orig_blob).hexdigest()
    if actual != old_sha1:
        sys.exit(f"pre-patch SHA1 mismatch: ENTR={old_sha1} computed={actual}")

    with tempfile.TemporaryDirectory() as work:
        orig_dtb = os.path.join(work, "orig.dtb")
        orig_dts = os.path.join(work, "orig.dts")
        new_dts = os.path.join(work, "patched.dts")
        new_dtb = os.path.join(work, "patched.dtb")

        open(orig_dtb, "wb").write(orig_blob)
        subprocess.run(["dtc", "-I", "dtb", "-O", "dts", "-o", orig_dts, orig_dtb],
                       check=True, capture_output=True)

        dts = open(orig_dts).read()
        n = dts.count("disable-win-move")
        if n == 0:
            print("    disable-win-move not present — already patched? aborting.")
            sys.exit(2)
        if n != 1:
            sys.exit(f"expected exactly 1 'disable-win-move', found {n}")

        new = [l for l in dts.splitlines(keepends=True) if l.strip() != "disable-win-move;"]
        open(new_dts, "w").write("".join(new))
        subprocess.run(["dtc", "-I", "dts", "-O", "dtb", "-o", new_dtb, new_dts],
                       check=True, capture_output=True)
        patched_blob = open(new_dtb, "rb").read()

    new_size = len(patched_blob)
    new_sha1 = hashlib.sha1(patched_blob).hexdigest()
    if new_size > size:
        sys.exit(f"patched blob {new_size} > original {size}; would clobber next entry")
    print(f"    new size: {new_size} (delta {new_size - size:+d})")
    print(f"    new SHA1: {new_sha1}")

    # write padded blob, update ENTR size + SHA1
    data[blob_off:blob_off + size] = patched_blob + b"\x00" * (size - new_size)
    data[entr_pos + 0x108:entr_pos + 0x10c] = struct.pack("<I", new_size)
    data[entr_pos + 0xe0:entr_pos + 0xf4] = bytes.fromhex(new_sha1)
    open(dst, "wb").write(bytes(data))

    # verify
    v = open(dst, "rb").read()
    v_size = struct.unpack("<I", v[entr_pos + 0x108:entr_pos + 0x10c])[0]
    v_sha1 = v[entr_pos + 0xe0:entr_pos + 0xf4].hex()
    v_blob = v[blob_off:blob_off + v_size]
    if v_sha1 != hashlib.sha1(v_blob).hexdigest():
        sys.exit("verify failed: SHA1 mismatch after write")
    print(f"    verified OK")

    # confirm other entries untouched
    src_bytes = open(src, "rb").read()
    for m in re.finditer(rb"rk3588-nanopi6-rev[0-9a-f]+\.dtb", src_bytes):
        name = m.group().decode()
        if name == target_name:
            continue
        e_pos = m.start() - 4
        if src_bytes[e_pos + 0xe0:e_pos + 0xf4] != v[e_pos + 0xe0:e_pos + 0xf4]:
            sys.exit(f"OTHER entry {name} got modified — aborting")

    print(f"\n  output: {dst}  ({os.path.getsize(dst):,} bytes)")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--in", dest="src", required=True,
                   help="input resource.img or partition backup")
    p.add_argument("--out", dest="dst", required=True,
                   help="output path for patched image")
    p.add_argument("--target", default="rk3588-nanopi6-rev01.dtb",
                   help="DTB filename to patch (default: rk3588-nanopi6-rev01.dtb)")
    args = p.parse_args()
    patch(args.src, args.dst, args.target)


if __name__ == "__main__":
    main()
