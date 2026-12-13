# kodi-h265-nanopi-t6

> **Archived (2026-12-13) — superseded by [nanopc-t6-kodi](https://github.com/dgoo2308/nanopc-t6-kodi).**
> This recipe (vendor BSP kernel 6.1 + ffmpeg-rockchip/rkmpp + a device-tree patch) is no longer used: the vendor
> rkvdec2 decoder hung on 10-bit HEVC roughly every 24 s. The box now runs a mainline 6.19 kernel with V4L2
> stateless decode (4K 10-bit HEVC HDR, no resets), VEPU580 + RGA3 hardware transcoding and a live hardware
> status page — rebuild guide, patches and configs in the new repo.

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
