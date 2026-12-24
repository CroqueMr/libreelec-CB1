<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/50a3637bec65f965f70a1b7bab84110ab91441f3/docs/cb1/images/libreelec-cb1-studio-header.png" alt="LibreELEC × CB1" width="1200">
</p>

# R2.3.1 – Playback and HDMI reliability

## Changes since R2.3.0

- **Dolby Vision LLDV Reference / HDR10 LLDV Reference** – Corrected L3 midtone mapping under highlight compression. [#679](https://github.com/CroqueMr/libreelec-CB1/pull/679)
- **Dolby Vision Profile 7** – Improved MEL/FEL decoding and seeking. An eligible damaged FEL file can be retried in HDR10 with user confirmation. [#670](https://github.com/CroqueMr/libreelec-CB1/pull/670) [#681](https://github.com/CroqueMr/libreelec-CB1/pull/681)
- **HDMI** – Improved EDID and receiver reconnection recovery, extended manual HDR10 4:2:2 to more Intel and AMD GPUs, fixed Dolby Vision signal reporting and NVIDIA's return to SDR. [#670](https://github.com/CroqueMr/libreelec-CB1/pull/670) [#671](https://github.com/CroqueMr/libreelec-CB1/pull/671) [#674](https://github.com/CroqueMr/libreelec-CB1/pull/674) [#675](https://github.com/CroqueMr/libreelec-CB1/pull/675) [#676](https://github.com/CroqueMr/libreelec-CB1/pull/676) [#684](https://github.com/CroqueMr/libreelec-CB1/pull/684)
- **Playback and upscaling** – Fixed black flashes after fullscreen seeks and preserved shadow and highlight detail in limited-range SDR with shader upscalers. [#673](https://github.com/CroqueMr/libreelec-CB1/pull/673) [#680](https://github.com/CroqueMr/libreelec-CB1/pull/680)
- **Screenshots** – Full-resolution Dolby Vision reconstruction now runs in the background. HDR screenshots use a brighter, title-aware SDR tone curve based on Kodi's Hable mapping. [#688](https://github.com/CroqueMr/libreelec-CB1/pull/688)
- **Audio** – Improved HDMI audio continuity across HDR transitions and added optional experimental Dolby Digital Plus Atmos dialogue normalization defeat. [#678](https://github.com/CroqueMr/libreelec-CB1/pull/678) [#682](https://github.com/CroqueMr/libreelec-CB1/pull/682)
- **Settings** – One shared HDR TV profile in Kodi and CB1 Studio, with EDID-based Dolby Vision LLDV by default and optional manual override. Improved CB1 Studio activation. [#677](https://github.com/CroqueMr/libreelec-CB1/pull/677) [#683](https://github.com/CroqueMr/libreelec-CB1/pull/683)

**Engine:** CB1 2.5 · Dolby Vision LLDV Reference 1.7 · HDR10 LLDV Reference 1.7.

Thanks to [CorentinB](https://github.com/CorentinB) and [Snuffpig](https://github.com/Snuffpig) for their HDMI and playback contributions, [Pannal](https://github.com/Pannal) for the DD+ Atmos approach, and everyone who provided logs and test files.

### Install & update

- CB1 R1.4.1 or later – check for updates in Kodi's LibreELEC settings or CB1 Studio once the signed catalogue is updated.
- Another compatible LibreELEC Generic x86-64 build – copy the update `.tar` to `/storage/.update/` and restart.
- Fresh install – write the image to a USB drive using [LibreELEC USB-SD Creator](https://libreelec.tv/downloads/).

[Full changelog](https://github.com/CroqueMr/libreelec-CB1/compare/R2.3.0...R2.3.1)
