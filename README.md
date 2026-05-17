# kodi-h265-nanopi-t6

Reproducible recipe for running Kodi with hardware HEVC 10-bit decode and
working OSD/subtitles on a **FriendlyElec NanoPC-T6** (RK3588).

See **[kodi-h265-decoding-nanopc-t6.md](kodi-h265-decoding-nanopc-t6.md)**
for the full step-by-step guide.

Layout:

- `kodi-h265-decoding-nanopc-t6.md` — the guide.
- `dt-patch/` — the one-time device-tree patch (removes `disable-win-move`
  from rev01.dtb so the vop2 driver accepts multi-plane atomic commits).
- `scripts/build.sh` — single-command build of librockchip_mpp +
  ffmpeg-rockchip 7.1 + Kodi master.
