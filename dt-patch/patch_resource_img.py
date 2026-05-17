#!/usr/bin/env python3
"""
Simulate the full patch+SHA1-update flow on a copy of the new image's resource.img.
Steps:
  1. Extract rev01.dtb from resource.img
  2. Decompile, remove disable-win-move, recompile
  3. Compute new SHA1
  4. Pad to original size
  5. Write patched blob back into a COPY of resource.img
  6. Update ENTR record: file size + SHA1
  7. Re-extract from the patched image, verify SHA1 matches, verify DTB has no disable-win-move
"""
import os, subprocess, hashlib, struct, shutil

SRC = '/Users/dgoo2308/Downloads/ubuntu-jammy-minimal-arm64/resource.img'
WORK = '/tmp/recovery-work'
os.makedirs(WORK, exist_ok=True)

# Copy resource.img for safe modification
RES_PATCHED = os.path.join(WORK, 'resource.patched.img')
shutil.copy(SRC, RES_PATCHED)

data = bytearray(open(RES_PATCHED,'rb').read())

# locate rev01 ENTR
target = b'rk3588-nanopi6-rev01.dtb'
pos = data.find(target)
entr_pos = pos - 4
assert data[entr_pos:entr_pos+4] == b'ENTR'

sectors_off = struct.unpack('<I', data[entr_pos+0x104:entr_pos+0x108])[0]
size = struct.unpack('<I', data[entr_pos+0x108:entr_pos+0x10c])[0]
old_sha1 = data[entr_pos+0xe0:entr_pos+0xf4].hex()
blob_off = sectors_off * 512
print(f'Found rev01: ENTR@{hex(entr_pos)}  blob@{hex(blob_off)}  size={size}  old_sha1={old_sha1}')

# extract original blob, sanity-check SHA1
orig_blob = bytes(data[blob_off:blob_off+size])
assert hashlib.sha1(orig_blob).hexdigest() == old_sha1, 'pre-patch SHA1 mismatch (sanity)'
open(os.path.join(WORK,'rev01.orig.dtb'),'wb').write(orig_blob)

# decompile -> patch -> recompile
subprocess.run(['dtc','-I','dtb','-O','dts','-o', os.path.join(WORK,'rev01.dts'),
                os.path.join(WORK,'rev01.orig.dtb')],
               check=True, capture_output=True)

# patch: remove disable-win-move; line
dts = open(os.path.join(WORK,'rev01.dts')).read()
assert 'disable-win-move' in dts
# remove the exact line (with whitespace prefix, semicolon)
lines = dts.splitlines(keepends=True)
new_lines = [l for l in lines if l.strip() != 'disable-win-move;']
assert len(new_lines) == len(lines) - 1, f'expected 1 line removed, got {len(lines) - len(new_lines)}'
open(os.path.join(WORK,'rev01.patched.dts'),'w').write(''.join(new_lines))
print('  patched DTS: removed 1 disable-win-move line')

# recompile
subprocess.run(['dtc','-I','dts','-O','dtb','-o', os.path.join(WORK,'rev01.patched.dtb'),
                os.path.join(WORK,'rev01.patched.dts')],
               check=True, capture_output=True)

patched_blob = open(os.path.join(WORK,'rev01.patched.dtb'),'rb').read()
new_size = len(patched_blob)
new_sha1 = hashlib.sha1(patched_blob).hexdigest()
print(f'  patched: size={new_size} (delta {new_size-size})  new_sha1={new_sha1}')

# pad with zeros to original allocated space (keeps offsets of later entries valid)
assert new_size <= size, f'patched too big: {new_size} > {size}'
pad = size - new_size
padded = patched_blob + (b'\x00' * pad)

# write patched blob into resource image
data[blob_off:blob_off+size] = padded

# update ENTR record: size field at 0x108, sha1 at 0xe0
data[entr_pos+0x108:entr_pos+0x10c] = struct.pack('<I', new_size)
data[entr_pos+0xe0:entr_pos+0xf4] = bytes.fromhex(new_sha1)

# write out patched resource.img
open(RES_PATCHED,'wb').write(bytes(data))
print(f'  wrote patched resource image: {RES_PATCHED}')

# === VERIFY by re-reading the patched image ===
print()
print('=== verification on patched image ===')
v_data = open(RES_PATCHED,'rb').read()
v_pos = v_data.find(target)
v_entr_pos = v_pos - 4
v_sectors_off = struct.unpack('<I', v_data[v_entr_pos+0x104:v_entr_pos+0x108])[0]
v_size = struct.unpack('<I', v_data[v_entr_pos+0x108:v_entr_pos+0x10c])[0]
v_sha1 = v_data[v_entr_pos+0xe0:v_entr_pos+0xf4].hex()
v_blob_off = v_sectors_off * 512

print(f'  ENTR sectors_off={v_sectors_off} (unchanged: {v_sectors_off == sectors_off})')
print(f'  ENTR size: {v_size} (expected {new_size})')
print(f'  ENTR sha1: {v_sha1}')

v_blob = v_data[v_blob_off:v_blob_off+v_size]
v_actual_sha1 = hashlib.sha1(v_blob).hexdigest()
print(f'  blob SHA1 (computed): {v_actual_sha1}')
print(f'  ENTR/blob SHA1 match: {"✓" if v_sha1 == v_actual_sha1 else "✗ FAIL"}')

# decompile and check disable-win-move
open(os.path.join(WORK,'rev01.from-patched.dtb'),'wb').write(v_blob)
r = subprocess.run(['dtc','-I','dtb','-O','dts',os.path.join(WORK,'rev01.from-patched.dtb')],
                   capture_output=True, text=True)
print(f'  disable-win-move in patched DTB: {"YES (BAD)" if "disable-win-move" in r.stdout else "no (good)"}')

# also sanity-check that we did NOT disturb any OTHER ENTR entries
print()
print('=== other entries unchanged? sanity ===')
src_data = open(SRC,'rb').read()
import re
for m in re.finditer(rb'rk3588-nanopi6-rev[0-9a-f]+\.dtb', src_data):
    name = m.group().decode()
    if 'rev01' in name: continue  # the one we patched
    e_pos = m.start() - 4
    src_sha1 = src_data[e_pos+0xe0:e_pos+0xf4].hex()
    dst_sha1 = v_data[e_pos+0xe0:e_pos+0xf4].hex()
    src_sz = struct.unpack('<I', src_data[e_pos+0x108:e_pos+0x10c])[0]
    dst_sz = struct.unpack('<I', v_data[e_pos+0x108:e_pos+0x10c])[0]
    src_so = struct.unpack('<I', src_data[e_pos+0x104:e_pos+0x108])[0]
    dst_so = struct.unpack('<I', v_data[e_pos+0x104:e_pos+0x108])[0]
    # also verify blob bytes unchanged
    blob_src = src_data[src_so*512:src_so*512+src_sz]
    blob_dst = v_data[dst_so*512:dst_so*512+dst_sz]
    match = '✓' if (src_sha1==dst_sha1 and src_sz==dst_sz and blob_src==blob_dst) else '✗'
    print(f'  {name}: {match}  sha1_same={src_sha1==dst_sha1}  size_same={src_sz==dst_sz}  blob_same={blob_src==blob_dst}')

print()
print('=== final report ===')
print(f'  source image:  {SRC}')
print(f'  patched image: {RES_PATCHED}')
print(f'  size: {os.path.getsize(RES_PATCHED)} bytes (unchanged from source: {os.path.getsize(RES_PATCHED) == os.path.getsize(SRC)})')
