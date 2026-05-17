# Kodi with HEVC 10-bit + OSD/subtitles on NanoPC-T6

What this gives you: a working Kodi on a FriendlyElec NanoPC-T6 (RK3588,
Mali-G610) that plays 1080p HEVC 10-bit through the Rockchip MPP hardware
decoder, with subtitles and the transport OSD/Info overlay composited *on
top of* the video instead of blanking it.

The OSD-blanks-video bug on Kodi 20.2 / 21.3 is fixed because we build Kodi
master (which includes the dynamic multi-plane GBM/EGL work — xbmc/xbmc
PRs #27402 and #28030). Master requires FFmpeg ≥ 7, so we also build
ffmpeg-rockchip 7.1 from source (the PPA only ships 6.0.1) and a fresh
librockchip_mpp (the PPA's MPP from June 2023 is too old for ffmpeg-rockchip 7+).

## Target system

- **Board:** FriendlyElec NanoPC-T6 (RK3588), rev01 PCB.
- **OS:** Ubuntu 22.04 jammy ARM64 (Joshua-Riek `ubuntu-rockchip` flavor or equivalent).
- **Kernel:** Linux 6.1.x rockchip BSP (anything 6.1+ with vop2 + rk3588 DRM).
- **GPU userspace:** Mesa panfork from `ppa:liujianfeng1994/panfork-mesa`.
- **Display:** HDMI 1080p60.

## What we'll do

1. **One-time** — patch the Rockchip resource partition to remove
   `disable-win-move` from the rev01 device tree.
2. Build and install **librockchip_mpp** to `/usr/local`.
3. Build and install **ffmpeg-rockchip 7.1** to `/usr/local`.
4. Build and install **Kodi master** linked against the above.
5. Reboot, run Kodi, play a 10-bit HEVC file with subs.

## Prerequisites

Enable the rockchip-multimedia and panfork PPAs (if not already done) and
install build dependencies:

```bash
sudo add-apt-repository -y ppa:liujianfeng1994/rockchip-multimedia
sudo add-apt-repository -y ppa:liujianfeng1994/panfork-mesa
sudo apt update

sudo apt install -y \
    build-essential cmake meson ninja-build pkg-config \
    git curl wget gawk nasm autoconf automake autopoint libtool \
    python3 python3-pip swig \
    device-tree-compiler \
    libdrm-dev libdav1d-dev \
    libgbm-dev libgles2-mesa-dev libgl1-mesa-dev libglu1-mesa-dev libegl1-mesa-dev \
    libavcodec-dev libavformat-dev libavfilter-dev libavutil-dev \
    libswscale-dev libswresample-dev libpostproc-dev \
    librga-dev librockchip-mpp-dev \
    libass-dev libbluray-dev libcdio-dev libcec-dev libcurl4-openssl-dev \
    libflac-dev libfreetype6-dev libfribidi-dev libfstrcmp-dev \
    libinput-dev libjpeg-dev liblzo2-dev libmicrohttpd-dev libnfs-dev \
    libpcre2-dev libplist-dev libpng-dev libpulse-dev libsmbclient-dev \
    libspdlog-dev libsqlite3-dev libssh-dev libssl-dev libtag1-dev \
    libtinyxml-dev libtinyxml2-dev libudev-dev libudfread-dev libxkbcommon-dev \
    libxml2-dev libxslt1-dev libfmt-dev libfstrcmp-dev libiso9660-dev \
    rapidjson-dev nlohmann-json3-dev zlib1g-dev uuid-dev \
    default-jre flatbuffers-compiler
```

The PPA-installed `libavcodec-dev` (6.0.1) and `librockchip-mpp-dev` (2023-06)
are kept as fallback in `/usr` — our build will install newer versions to
`/usr/local` and Kodi will link against those. Don't `apt remove` them.

---

## Step 1 — Patch the device tree (one-time, requires reboot)

### Why

The vop2 node in the stock rev01 device tree has a `disable-win-move`
boolean property. With that present, the kernel DRM driver rejects atomic
commits that move/resize a plane during multi-plane scanout, so Kodi can't
put a GUI plane on top of the video plane — every commit returns EBUSY
with `Esmart0-win0 is invisible (dst 0x0)`. Removing the property fixes
this; nothing else does.

### How

The fix isn't deliverable as a DT overlay (Rockchip's u-boot doesn't reliably
apply `/delete-property/` overlays), so we patch the base DTB inside the
Rockchip "resource" partition that u-boot loads at boot.

The resource partition holds an **RSCE archive** of many board-revision
DTBs, each with a SHA1 in its entry header. After modifying a DTB you
*must* update its SHA1 in the entry header or the bootloader rejects it
and the board hangs at the boot ROM. The helper script in
[`dt-patch/patch_resource.py`](dt-patch/patch_resource.py) handles all of
this safely.

#### On the box: back up the partition, patch, write it back

```bash
# Identify which mmc device holds the resource partition. Default on NanoPC-T6: mmcblk2p4
sudo blkid | grep mmcblk2
sudo dd if=/dev/mmcblk2p4 of=$HOME/p4.partition.backup bs=4M
md5sum $HOME/p4.partition.backup  # keep this for safety
```

Copy `dt-patch/patch_resource.py` to the box and run it:

```bash
./patch_resource.py \
    --in  $HOME/p4.partition.backup \
    --out $HOME/p4.partition.patched.img
```

The script:
1. locates the `rk3588-nanopi6-rev01.dtb` entry inside the RSCE archive,
2. decompiles it with `dtc`,
3. removes the line `disable-win-move;`,
4. recompiles, pads, writes the blob back at the same sector offset,
5. updates the entry's size field and SHA1,
6. verifies SHA1 and that no other entry was disturbed.

Now flash it back to the partition (this rewrites a 16 MB partition — be
sure of your target device):

```bash
sudo dd if=$HOME/p4.partition.patched.img of=/dev/mmcblk2p4 bs=4M conv=fsync
sync
sudo reboot
```

After the box comes back up, confirm the property is gone from the live
device tree:

```bash
ls /proc/device-tree/vop2*/ | grep disable-win-move   # should print nothing
```

If `dmesg` is now free of `is invisible (dst 0x0)` errors during playback,
the patch took effect.

### If you brick the box

Rockchip SoCs fall back to Maskrom mode when the bootloader can't load a
valid DTB. With USB-C connected to your dev machine:

```bash
sudo apt install rkdeveloptool   # or build from source
rkdeveloptool ld   # should list a Maskrom device

# Restore the original (unpatched) backup
rkdeveloptool db <vendor MiniLoaderAll.bin>
rkdeveloptool wlx resource $HOME/p4.partition.backup
rkdeveloptool rd
```

`MiniLoaderAll.bin` and a clean `resource.img` come from FriendlyElec's
official Ubuntu image (e.g.
`ubuntu-jammy-minimal-arm64/MiniLoaderAll.bin`). If you don't have one
locally, grab the FriendlyElec stock image before you start patching.

The board has no MASK button, but `sudo reboot loader` from a running
system also drops it into the loader-Maskrom handoff if you can still
boot.

---

## Step 2-4 — Build everything

Run the all-in-one build script:

```bash
git clone https://github.com/dgoo2308/kodi-h265-nanopi-t6.git
cd kodi-h265-nanopi-t6
./scripts/build.sh
```

This installs **only** to `/usr/local`. The PPA's `/usr` copies are not
touched. ~30 min total on RK3588 with all 8 cores.

If you want to do each piece by hand, here are the individual recipes that
script runs:

### librockchip_mpp (jellyfin-mpp)

```bash
cd ~/kodi-build
git clone -b jellyfin-mpp --depth=1 https://github.com/nyanmisaka/mpp.git rkmpp
cd rkmpp && mkdir rkmpp_build && cd rkmpp_build
cmake -DCMAKE_INSTALL_PREFIX=/usr/local \
      -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_SHARED_LIBS=ON \
      -DBUILD_TEST=OFF ..
make -j$(nproc)
sudo make install
sudo ldconfig /usr/local/lib
```

> Why required: the PPA package `librockchip-mpp-dev` is pinned at
> `20230628-1`. ffmpeg-rockchip 7.x uses
> `mpp_buffer_sync_partial_end`, `MPP_CHROMA_UNSPECIFIED`,
> `MPP_CHROMA_444`, and `MppFrameChromaFormat`, none of which exist in
> that snapshot.

### ffmpeg-rockchip 7.1

```bash
cd ~/kodi-build
git clone -b 7.1 --depth 1 https://github.com/nyanmisaka/ffmpeg-rockchip.git
cd ffmpeg-rockchip
PKG_CONFIG_PATH=/usr/local/lib/pkgconfig:/usr/lib/aarch64-linux-gnu/pkgconfig \
./configure \
    --prefix=/usr/local \
    --enable-shared --disable-static \
    --enable-gpl --enable-version3 \
    --enable-libdrm \
    --enable-rkmpp --enable-rkrga \
    --enable-libdav1d
make -j$(nproc)
sudo make install
sudo ldconfig /usr/local/lib
```

Sanity:

```bash
LD_LIBRARY_PATH=/usr/local/lib /usr/local/bin/ffmpeg -hide_banner -decoders | grep _rkmpp
# should list av1_rkmpp, h264_rkmpp, hevc_rkmpp, vp9_rkmpp, mjpeg_rkmpp, ...
```

### Kodi master

```bash
cd ~/kodi-build
git clone --depth 200 https://github.com/xbmc/xbmc.git kodi-master
mkdir build-kodi && cd build-kodi
PKG_CONFIG_PATH=/usr/local/lib/pkgconfig:/usr/lib/aarch64-linux-gnu/pkgconfig \
cmake \
    -DCORE_PLATFORM_NAME=gbm \
    -DAPP_RENDER_SYSTEM=gles \
    -DCMAKE_INSTALL_PREFIX=/usr/local \
    -DENABLE_INTERNAL_FFMPEG=OFF \
    -DENABLE_INTERNAL_EXIV2=ON \
    -DENABLE_INTERNAL_NLOHMANNJSON=ON \
    -DENABLE_INTERNAL_FMT=ON \
    -DENABLE_INTERNAL_SPDLOG=ON \
    ../kodi-master
make -j$(nproc)
```

> Why those `ENABLE_INTERNAL_*` flags: Ubuntu jammy ships `libexiv2` 0.27
> and `nlohmann-json` 3.10, both below the floor Kodi master requires.
> `INTERNAL_EXIV2=ON` builds exiv2 0.28 as part of the Kodi build.
> The `FMT`/`SPDLOG` flags are defensive in case the jammy versions go
> out of sync later.

---

## Step 5 — Install & run

Back up the currently installed kodi binary (if any), then install:

```bash
sudo systemctl stop kodi 2>/dev/null
if [ -f /usr/local/lib/kodi/kodi-gbm ]; then
    sudo mv /usr/local/lib/kodi/kodi-gbm \
            /usr/local/lib/kodi/kodi-gbm.bak-$(date +%Y%m%d-%H%M).todelete
fi
sudo make install     # from inside ~/kodi-build/build-kodi
sudo ldconfig /usr/local/lib
sudo systemctl start kodi
```

`kodi-gbm` should now be ~44 MB and link against `/usr/local/lib/libavcodec.so.61`
plus `/usr/local/lib/librockchip_mpp.so.1`. Verify:

```bash
ldd /usr/local/lib/kodi/kodi-gbm | grep -E 'libavcodec|librockchip_mpp'
```

---

## Verification

Play any 1080p HEVC 10-bit content (the project test asset is *Succession*
S01E01, 1080p HEVC 10-bit Main10). With English subtitles enabled, the
video should stay visible underneath. Bring up the Info overlay (press `i`
or `M`) and the seek bar (left/right or pause) — both should compose over
the video without blanking.

Behind the scenes (as root):

```bash
sudo cat /sys/kernel/debug/dri/0/summary
```

In the working state with the OSD up you'll see **both** planes active:

```
Cluster0-win0: ACTIVE       <- GUI plane
    format: AR24 little-endian (0x34325241)[AFBC]   <-- 8-bit AR24, the fix
    zpos: 23
Esmart0-win0: ACTIVE        <- video plane
    format: NV15 little-endian (0x3531564e)         <-- HEVC 10-bit
    zpos: 0
```

The key signal is **AR24** (not AR30) on the GUI plane — that's PR #28030's
FBO-based GUI compositing. AR24 has working alpha through Panfrost's AFBC
encoder; AR30 doesn't, which is why Kodi 20.2 / 21.3 black-screen with the
GUI in front of video.

---

## Reference

- `dt-patch/patch_resource.py` — the DT-patch tool (run with `--help`).
- `dt-patch/patch_resource_img.py` — original, hardcoded-path variant used
  to patch the FriendlyElec vendor `resource.img`.
- `dt-patch/patch_p4_backup.py` — original, hardcoded-path variant used to
  patch an on-board partition backup.
- `dt-patch/rev01.patched.dtb` — pre-built patched rev01 DTB for diff
  reference (the in-place patcher will rebuild this from your own
  partition dump; this copy is just a known-good artifact).
- `scripts/build.sh` — single shot of steps 2-5.

### Source provenance

| Component        | Repository                                       | Branch / tag   |
|------------------|--------------------------------------------------|----------------|
| Kodi             | github.com/xbmc/xbmc                             | `master`       |
| ffmpeg-rockchip  | github.com/nyanmisaka/ffmpeg-rockchip            | `7.1`          |
| librockchip_mpp  | github.com/nyanmisaka/mpp                        | `jellyfin-mpp` |
| librga           | PPA `liujianfeng1994/rockchip-multimedia`        | 2.2.0          |
| Mesa             | PPA `liujianfeng1994/panfork-mesa`               | panfork        |

If a future Kodi commit breaks against ffmpeg 7.1, bump ffmpeg-rockchip to
`8.0` or `8.1` (Kodi master accepts both) — same build recipe, just change
the branch on `git clone`.

### Related upstream

- xbmc/xbmc#27402 — dynamic multi-plane GBM (the main fix)
- xbmc/xbmc#28030 — 10-bit GBM/EGL on top of #27402
- xbmc/xbmc commit `1d240bfaae` — GBM/GLES FBO-based GUI compositing for HDR passthrough
- github.com/armsurvivors/kodi-rockchip-deb — reference Debian packaging of essentially this same stack
- github.com/nyanmisaka/ffmpeg-rockchip/wiki — upstream build docs
