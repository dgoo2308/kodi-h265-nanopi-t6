#!/usr/bin/env bash
# Build Kodi master + ffmpeg-rockchip 7.1 + librockchip_mpp on a NanoPC-T6
# running Ubuntu 22.04 jammy ARM64 with the panfork Mesa + rockchip-multimedia
# PPAs already enabled.
#
# This script is the canonical recipe. Run it on the NanoPC-T6 itself (build
# from source, install to /usr/local, leave the PPA's stale ffmpeg-rockchip
# 6.0.1 and librockchip-mpp 20230628 in /usr as fallback).
#
# Total build time on RK3588 with -j8: ~30 minutes.

set -euo pipefail

WORK="${WORK:-$HOME/kodi-build}"
JOBS="${JOBS:-$(nproc)}"
PREFIX="${PREFIX:-/usr/local}"
PKG_CONFIG_PATH="${PREFIX}/lib/pkgconfig:/usr/lib/aarch64-linux-gnu/pkgconfig"
export PKG_CONFIG_PATH

mkdir -p "$WORK"
cd "$WORK"

log() { printf '\n=== %s ===\n' "$*"; }

# --------------------------------------------------------------------------
# 1. librockchip_mpp (jellyfin-mpp) — needed by ffmpeg-rockchip 7+
# --------------------------------------------------------------------------
log "building librockchip_mpp"
if [[ ! -d rkmpp ]]; then
  git clone -b jellyfin-mpp --depth=1 https://github.com/nyanmisaka/mpp.git rkmpp
fi
mkdir -p rkmpp/rkmpp_build && cd rkmpp/rkmpp_build
cmake -DCMAKE_INSTALL_PREFIX="$PREFIX" \
      -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_SHARED_LIBS=ON \
      -DBUILD_TEST=OFF ..
make -j "$JOBS"
sudo make install
sudo ldconfig "$PREFIX/lib"
cd "$WORK"

# --------------------------------------------------------------------------
# 2. ffmpeg-rockchip 7.1
# --------------------------------------------------------------------------
log "building ffmpeg-rockchip 7.1"
if [[ ! -d ffmpeg-rockchip ]]; then
  git clone -b 7.1 --depth 1 https://github.com/nyanmisaka/ffmpeg-rockchip.git
fi
cd ffmpeg-rockchip
[[ -f ffbuild/config.mak ]] && make distclean
./configure \
    --prefix="$PREFIX" \
    --enable-shared --disable-static \
    --enable-gpl --enable-version3 \
    --enable-libdrm \
    --enable-rkmpp --enable-rkrga \
    --enable-libdav1d
make -j "$JOBS"
sudo make install
sudo ldconfig "$PREFIX/lib"
cd "$WORK"

# --------------------------------------------------------------------------
# 3. Kodi master
# --------------------------------------------------------------------------
log "building Kodi master"
if [[ ! -d kodi-master ]]; then
  git clone --depth 200 https://github.com/xbmc/xbmc.git kodi-master
fi
if [[ -d build-kodi ]]; then
  mv build-kodi "build-kodi.todelete-$(date +%Y%m%d-%H%M)"
fi
mkdir build-kodi && cd build-kodi
cmake -DCORE_PLATFORM_NAME=gbm \
      -DAPP_RENDER_SYSTEM=gles \
      -DCMAKE_INSTALL_PREFIX="$PREFIX" \
      -DENABLE_INTERNAL_FFMPEG=OFF \
      -DENABLE_INTERNAL_EXIV2=ON \
      -DENABLE_INTERNAL_NLOHMANNJSON=ON \
      -DENABLE_INTERNAL_FMT=ON \
      -DENABLE_INTERNAL_SPDLOG=ON \
      ../kodi-master
make -j "$JOBS"

# --------------------------------------------------------------------------
# 4. Install (backs up any existing kodi-gbm to .todelete-<ts>)
# --------------------------------------------------------------------------
log "installing Kodi"
if [[ -f $PREFIX/lib/kodi/kodi-gbm ]]; then
  sudo mv "$PREFIX/lib/kodi/kodi-gbm" \
          "$PREFIX/lib/kodi/kodi-gbm.bak-$(date +%Y%m%d-%H%M).todelete"
fi
sudo systemctl stop kodi 2>/dev/null || true
sudo make install
sudo ldconfig "$PREFIX/lib"
sudo systemctl start kodi || true

log "done"
echo "Kodi binary: $PREFIX/lib/kodi/kodi-gbm"
echo "ffmpeg:      $PREFIX/bin/ffmpeg ($($PREFIX/bin/ffmpeg -version 2>/dev/null | head -1 | awk '{print $3}'))"
