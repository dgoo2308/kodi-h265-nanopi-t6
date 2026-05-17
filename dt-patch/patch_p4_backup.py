#!/usr/bin/env python3
"""
Patch the on-board p4 backup the SAME way we patched the new vendor image
(extract rev01.dtb, remove disable-win-move, recompile, UPDATE SHA1, repack).
Output: ~/git/kodi-build-test/dt-recovery/p4.partition.patched-v2.img
"""
import os, subprocess, hashlib, struct, shutil

SRC = '/Users/dgoo2308/Downloads/p4.partition.backup'
OUT_DIR = '/Users/dgoo2308/git/kodi-build-test/dt-recovery'
WORK = '/tmp/recovery-work-v2'
os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

OUT_IMG = os.path.join(OUT_DIR, 'p4.partition.patched-v2.img')
shutil.copy(SRC, OUT_IMG)
data = bytearray(open(OUT_IMG,'rb').read())
print(f'source: {SRC}  size: {len(data):,}')

# locate rev01 ENTR
target = b'rk3588-nanopi6-rev01.dtb'
pos = data.find(target)
assert pos > 0, 'rev01 not found'
entr_pos = pos - 4
assert data[entr_pos:entr_pos+4] == b'ENTR'

sectors_off = struct.unpack('<I', data[entr_pos+0x104:entr_pos+0x108])[0]
size = struct.unpack('<I', data[entr_pos+0x108:entr_pos+0x10c])[0]
old_sha1 = data[entr_pos+0xe0:entr_pos+0xf4].hex()
blob_off = sectors_off * 512
print(f'rev01 ENTR @ {hex(entr_pos)}  blob @ {hex(blob_off)}  size={size}  old_sha1={old_sha1}')

orig_blob = bytes(data[blob_off:blob_off+size])
actual = hashlib.sha1(orig_blob).hexdigest()
print(f'pre-patch SHA1 check: ENTR={old_sha1}  computed={actual}  match={actual==old_sha1}')
assert actual == old_sha1, 'pre-patch SHA1 mismatch'

# write orig blob, decompile, patch, recompile
open(os.path.join(WORK,'rev01.orig.dtb'),'wb').write(orig_blob)
subprocess.run(['dtc','-I','dtb','-O','dts','-o', os.path.join(WORK,'rev01.dts'),
                os.path.join(WORK,'rev01.orig.dtb')],
               check=True, capture_output=True)
dts = open(os.path.join(WORK,'rev01.dts')).read()
n_orig = dts.count('disable-win-move')
print(f'disable-win-move occurrences in DTS: {n_orig}')
assert n_orig == 1, f'expected exactly 1 occurrence, got {n_orig}'

lines = dts.splitlines(keepends=True)
new_lines = [l for l in lines if l.strip() != 'disable-win-move;']
assert len(new_lines) == len(lines) - 1
open(os.path.join(WORK,'rev01.patched.dts'),'w').write(''.join(new_lines))

subprocess.run(['dtc','-I','dts','-O','dtb','-o', os.path.join(WORK,'rev01.patched.dtb'),
                os.path.join(WORK,'rev01.patched.dts')],
               check=True, capture_output=True)
patched_blob = open(os.path.join(WORK,'rev01.patched.dtb'),'rb').read()
new_size = len(patched_blob)
new_sha1 = hashlib.sha1(patched_blob).hexdigest()
print(f'patched: size={new_size} (delta {new_size-size})  new_sha1={new_sha1}')

assert new_size <= size, f'patched too big: {new_size} > {size}'
pad = size - new_size
padded = patched_blob + (b'\x00' * pad)
data[blob_off:blob_off+size] = padded

# update ENTR size + SHA1
data[entr_pos+0x108:entr_pos+0x10c] = struct.pack('<I', new_size)
data[entr_pos+0xe0:entr_pos+0xf4] = bytes.fromhex(new_sha1)

open(OUT_IMG,'wb').write(bytes(data))
print(f'wrote: {OUT_IMG}  size: {os.path.getsize(OUT_IMG):,}')

# === VERIFY ===
print()
print('=== verify the written image ===')
v_data = open(OUT_IMG,'rb').read()
v_entr_pos = v_data.find(target) - 4
v_size = struct.unpack('<I', v_data[v_entr_pos+0x108:v_entr_pos+0x10c])[0]
v_sha1 = v_data[v_entr_pos+0xe0:v_entr_pos+0xf4].hex()
v_blob = v_data[blob_off:blob_off+v_size]
v_computed = hashlib.sha1(v_blob).hexdigest()
print(f'  ENTR size: {v_size} (expected {new_size}): {"OK" if v_size==new_size else "BAD"}')
print(f'  ENTR sha1: {v_sha1}')
print(f'  blob sha1: {v_computed}')
print(f'  SHA1 match: {"OK" if v_sha1==v_computed else "BAD"}')

# decompile and check disable-win-move
open(os.path.join(WORK,'rev01.verify.dtb'),'wb').write(v_blob)
r = subprocess.run(['dtc','-I','dtb','-O','dts',os.path.join(WORK,'rev01.verify.dtb')],
                   capture_output=True, text=True)
n = r.stdout.count('disable-win-move')
print(f'  disable-win-move count: {n} ({"OK" if n==0 else "BAD"})')

# sanity: every OTHER ENTR unchanged
import re
print()
print('=== other entries unchanged ===')
src_data = open(SRC,'rb').read()
for m in re.finditer(rb'rk3588-nanopi6-rev[0-9a-f]+\.dtb', src_data):
    name = m.group().decode()
    if 'rev01' in name: continue
    e_pos = m.start() - 4
    a = src_data[e_pos+0xe0:e_pos+0xf4].hex()
    b = v_data[e_pos+0xe0:e_pos+0xf4].hex()
    print(f'  {name}: sha1_unchanged={a==b}')

print()
print(f'READY: {OUT_IMG}')
