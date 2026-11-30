# CB1-R1.3.0 - Live Upscaling and Playback Stability

## Changes since R1.2.0

### Upscaling and playback controls

- Added support for **CB1 NScale** and **CB1 NScale Fast**, available through an optional, separately licensed runtime bundle. The open-source CB1 repository remains independent of that bundle.
- Switch upscalers directly during playback through Quick Switch: **Left** for upscalers, **Right** for rendering circuits. The selected upscaler applies to the current video without changing your default settings.
- Added a **Reset CB1 settings to defaults** action that preserves your TV profile and calibration.
- Upscalers work independently of the selected playback circuit, including SDR, HDR, HLG and Dolby Vision conversions. NScale and NScale Fast appear immediately after Kodi default; Fast is the default when the optional bundle is installed. Existing explicit settings are preserved.
- Added native BT.601 and 8-bit HLG support for shader upscalers. Kodi's native scaling algorithms are unchanged, and no upscaler is applied at native output resolution.

### Dolby Vision and playback

- Improved seeking in Dolby Vision Profile 7 MEL files, avoiding unnecessary preroll from the start of the video.
- Improved Adaptive HDR Mapping startup, including Profile 5 and FEL files with authored black frames.
- Improved FEL playback continuity at verified HEVC access points, including files with packed base and enhancement layers.
- Improved native SDR and SDR conversion support for recordings and IPTV streams that mix interlaced and progressive pictures.
- Stabilized SDR to Dolby Vision brightness metadata to reduce luminance pumping, without changing the video rendering curve or native Dolby Vision metadata.
- Added memory-aware admission for HDR-to-Dolby Vision conversion with a native output fallback if the analysis buffer cannot fit.
- Fixed black video in the screensaver when playback is paused.

### HDMI and external applications

- Improved HDMI bit-depth and VRR restoration when returning from external applications. The official externalhelper add-on can be used without a CB1-specific ZIP.
- Improved HDR10+ output-depth detection on NVIDIA R620 and Pascal drivers to address the reported playback failure.
- Added support for SDR BT.2020 output using YCbCr 4:2:2 at 10 bits on compatible AMD HDMI setups.
- Added clearer information when a TV-led Dolby Vision HDMI mode is rejected, and improved AMD HDMI diagnostics.

## Compatibility notes

- Validated on Intel N100 and AMD Ryzen 5 7430U, including live circuit and upscaler changes, SDR/HDR/HLG and Dolby Vision P5, P8.1 and FEL playback. NScale Fast is the recommended starting point on low-power GPUs; the full NScale model is more demanding.
- NVIDIA HDR10+ fixes passed source regressions and driver-package compilation; confirmation on the affected hardware is still required. The reported JVC BT.2020 tint and AMD/TCL HDR10+ colour fringing also need confirmation.
- The final spatial update passed 38 focused hardware checks on Intel N100 and AMD Ryzen 5 7430U, including live selection, BT.601, 8-bit HLG and native-resolution bypass. Repeated live switching may briefly skip frames.
- Upscaler throughput depends on source resolution and frame rate; no universal 60 fps claim is made for full NScale. [NScale comparison](https://croquemr.github.io/CB1-NScale-Comparison/).

**Thanks** to [nissel](https://github.com/nissel), [andywu920](https://github.com/andywu920), [Snuffpig](https://github.com/Snuffpig), [hgmeier](https://github.com/hgmeier), [louyeh](https://github.com/louyeh), [zablo](https://github.com/zablo), [goodsonr](https://github.com/goodsonr), [frodo19](https://github.com/frodo19), [ryu40001](https://github.com/ryu40001), and everyone who reports issues, shares logs and samples, and tests fixes. Your feedback helps improve CB1, LibreELEC and Kodi for everyone.

CB1 builds on [LibreELEC](https://github.com/LibreELEC/LibreELEC.tv) and [Kodi](https://github.com/xbmc/xbmc). Applicable fixes will be submitted upstream so everyone can benefit.
