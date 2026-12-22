<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/50a3637bec65f965f70a1b7bab84110ab91441f3/docs/cb1/images/libreelec-cb1-studio-header.png" alt="LibreELEC × CB1" width="1200">
</p>

# R2.3.0 - Video Analyzer, Dolby Vision Profile 20 and HDMI improvements

## Changes since R2.2.1

### Video Analyzer in Kodi and CB1 Studio

Press **O** during playback to open **Player Info**, then **OK** to open **Video Analyzer**. Use **Left** and **Right** to switch views. Press **OK** again to return to Player Info.

- **Overview** shows brightness, detail and colour together. **Histogram** shows how much of the picture falls in each brightness range. On a 1,000-nit master, the three ranges split at 100 and 400 nits. Those thresholds follow the mastering peak when available.
- **Luminance** tracks peaks over the last five seconds. **Waveform** shows where brightness changes across the picture. **Colour** shows the RGB channels and a CIE 1931 xy chart with BT.709, P3-D65, BT.2020 and D65 references.
- **CB1 Studio** adds finer scales, clearer peak and mean readings, and a **Live / Freeze** switch. The analyzer excludes detected black borders and samples the video before the interface and subtitles are drawn.

The analyzer compares source and processed video where both are available. With **Dolby Vision TV-Led**, the display handles the final mapping, so the analyzer shows the input only.

![CB1 Studio showing Cinema SDR with Live Edit and Video Analyzer](images/r2.3.0/studio.png)

*Studio example with the Cinema SDR profile. The simulated peak changes from 108.34 to 44.86 nits.*

### Watch Dolby Vision Profile 20 films in 2D or 3D

- **2D** — Choose **Monoscopic / 2D** to play one view in **Dolby Vision TV-Led** or **LLDV** on compatible displays. LLDV supports up to **30 fps**.
- **3D** — Kodi plays both views using its native stereoscopic output on compatible hardware. Dolby Vision signalling is only available in 2D.

**Player Info** and **CB1 Studio** show the source profile (20.0 or 20.4), the selected eye and the output format. [Playback guide](https://github.com/CroqueMr/libreelec-CB1/blob/556c708e49609948fb353b36a15af646738b5839/docs/cb1/3D.md#dolby-vision-profile-20)

### Picture quality and HDMI

- **Dolby Vision LLDV Reference and HDR10 LLDV Reference** now apply Dolby Vision CMv4.0 colour adjustments more accurately in shadows and highly saturated areas. Dark greys stay neutral. The tone mapping curve is unchanged. [#638](https://github.com/CroqueMr/libreelec-CB1/pull/638) [#640](https://github.com/CroqueMr/libreelec-CB1/pull/640)

*The improvements to LLDV accuracy increase GPU load. Further performance work is planned.*

- **HDR10 LLDV Reference** adds **10-bit YCbCr 4:2:2**, alongside the existing 12-bit option. Kodi and CB1 Studio show the formats available for your HDMI connection.
- **HDR10 Native and HDR10 LLDV Reference** now offer experimental **12-bit YCbCr 4:4:4**. Stop playback to select it in **HDMI formats by circuit**. Your GPU, display and any receiver in between must support it at the selected resolution and refresh rate. [GPU compatibility](https://github.com/CroqueMr/libreelec-CB1/pull/637)
- **SDR and HDR10** have cleaner greys in YCbCr and corrected black and white levels in Limited RGB, especially on NVIDIA.
- **HDR10 Native → Auto** requests at least 10 bits over HDMI on Intel, AMD and NVIDIA. If the driver rejects that request, Kodi tries again with a lower minimum. Player Info shows **8-bit Fallback** only when the driver confirms 8-bit output. Manually selected 10-bit and 12-bit modes remain strict. [#648](https://github.com/CroqueMr/libreelec-CB1/pull/648) [#658](https://github.com/CroqueMr/libreelec-CB1/pull/658)
- **HDR10 Native in YCbCr 4:2:2** now prefers the matching TV timing advertised by the display. This helps keep 4:2:2 available at 4K 59.94 and 60 Hz. On supported GPUs, unscaled progressive video needs one fewer rendering pass at the same output precision. [#658](https://github.com/CroqueMr/libreelec-CB1/pull/658)
- **Intel HDMI** now rechecks the active link when a receiver changes its reported capabilities while staying connected. This helps the picture return if the receiver loses HDMI synchronisation after a mode change. [#659](https://github.com/CroqueMr/libreelec-CB1/pull/659)

### Check your HDMI signal

Press **O** during playback and look under **Output**. **Active** shows the format reported by the driver. **Requested** appears only if it differs or the active format is unknown. **Useful bits** tells you when a 12-bit LLDV signal carries 10 bits of picture data.

**RGB 8-bit is normal for Dolby Vision TV-Led.** For more detail, open **Display & output settings → Active signal** in CB1 Studio. [#653](https://github.com/CroqueMr/libreelec-CB1/pull/653)

If the picture goes black or the display loses the signal, Kodi logs now record HDMI mode changes and the driver’s response. [#655](https://github.com/CroqueMr/libreelec-CB1/pull/655)

### Playback and audio fixes

- **CB1 NScale and NScale Fast** now use the same colours as Kodi on SD videos without a colour matrix tag. Switching from Lanczos no longer shifts the colours. [#663](https://github.com/CroqueMr/libreelec-CB1/issues/663)
- Improved frame timing for **24 fps films at 60 Hz**, including NScale and NScale Fast. Zooming a 4K film on a 4K display no longer triggers automatic upscaling.
- Fixed black or frozen pictures on some **HEVC and AV1 HDR streams**. On Intel N100, use native HLG if 4K60 conversion to Dolby Vision fails.
- Improved HDMI recovery after standby, reduced HDR10 startup delays and corrected audio sync after display mode changes.
- Fixed **Dolby Digital Plus 5.1 and 7.1** passthrough errors with dialogue normalisation disabled. The setting now covers all channels on supported 7.1 tracks. Atmos passes through unchanged.
- Player Info retains mastering and MaxCLL values when reopened. Logs now pinpoint decoding failures on **Dolby Vision Profile 7 FEL** titles.
- Kodi keeps your place in **SMB folders** during brief server interruptions. Added **USB4** support to address high standby power on some AMD systems.

### Acknowledgements

Special thanks to [DMDreview](https://www.youtube.com/@dmdreview) for measuring how closely CB1’s video output matches the reference signal and for the practical advice that helped improve output accuracy.

Thanks to [CorentinB](https://github.com/CroqueMr/xbmc/pull/172) for identifying the Intel HDMI timing issue, and to [Snuffpig](https://github.com/CroqueMr/libreelec-CB1/pull/340) for the [Player Info proposal](https://github.com/CroqueMr/xbmc/pull/117), the frame timing traces and the fixes for [HDR10 startup](https://github.com/CroqueMr/xbmc/pull/196), [audio sync](https://github.com/CroqueMr/xbmc/pull/199) and [SD colour matching in NScale](https://github.com/CroqueMr/xbmc/pull/232).

Thanks to [DaMacFunkin](https://github.com/CroqueMr/libreelec-CB1/issues/399), [okvcos](https://github.com/CroqueMr/libreelec-CB1/issues/452), [pinyuszka](https://github.com/CroqueMr/libreelec-CB1/issues/339), [sat4all1-dev](https://github.com/CroqueMr/libreelec-CB1/issues/325), [rohit-purandare](https://github.com/CroqueMr/libreelec-CB1/issues/579), [TheGed](https://github.com/CroqueMr/libreelec-CB1/issues/588), [bokkoman](https://github.com/CroqueMr/libreelec-CB1/issues/630), [rkosov](https://github.com/CroqueMr/libreelec-CB1/issues/621), [qw1188](https://github.com/CroqueMr/libreelec-CB1/issues/619), [MrPhenix007](https://github.com/CroqueMr/libreelec-CB1/issues/624) and [TimeZone2359H](https://github.com/CroqueMr/libreelec-CB1/issues/641) for the reports and test cases.

<details>
<summary>Included language catalogues</summary>

**Kodi and CB1 Studio** — English and 74 regional catalogues. Missing strings use English.

af-ZA, am-ET, ar-SA, ast-ES, az-AZ, be-BY, bg-BG, bs-BA, ca-ES, cs-CZ, cy-GB, da-DK, de-DE, el-GR, en-AU, en-NZ, en-US, eo, es-AR, es-ES, es-MX, et-EE, eu-ES, fa-AF, fa-IR, fi-FI, fo-FO, fr-CA, fr-FR, gl-ES, he-IL, hi-IN, hr-HR, hu-HU, hy-AM, id-ID, is-IS, it-IT, ja-JP, ko-KR, lt-LT, lv-LV, mi, mk-MK, ml-IN, mn-MN, ms-MY, mt-MT, my-MM, nb-NO, nl-NL, pl-PL, pt-BR, pt-PT, ro-RO, ru-RU, si-LK, sk-SK, sl-SI, sq-AL, sr-RS, sr-Latn-RS, sv-SE, szl, ta-IN, te-IN, tg-TJ, th-TH, tr-TR, uk-UA, uz-UZ, vi-VN, zh-CN, zh-TW

**LibreELEC update selector** — de-DE, en-GB, es-ES, fr-FR, it-IT, ja-JP, ko-KR, nl-NL, pl-PL, pt-BR, pt-PT, ru-RU, tr-TR, zh-CN, zh-TW.

</details>

### Engine and circuit versions

**CB1 2.4** reports **Reference 1.2**, **Master Reference YCbCr 1.2**, **Master Reference IPT 1.3** and **LLDV Reference 1.6** for both Dolby Vision and HDR10 output. The four LLDV Rendering conversions now report **1.3**. [Circuit versions](https://github.com/CroqueMr/CB1/pull/154)

### Install & OTA Update

- **From LibreELEC × CB1 R1.4.1 or later** — In Kodi, open **Settings → LibreELEC → Updates → Check for updates**, then choose **R2.3.0** in **Available versions** once it appears in the signed catalogue. In CB1 Studio, open **System → Software updates**.
- **From another compatible LibreELEC Generic x86-64 build** — Copy the update `.tar` file to `/storage/.update/` and restart.
- **For a fresh install** — Write the Generic x86-64 image to a USB drive using [LibreELEC USB-SD Creator](https://libreelec.tv/downloads/) and boot from it.

**Docker users** — Updates keep Docker data in place. Back up your volumes separately. Kodi blocks a rollback or restore if it would replace the entire profile while Docker data is present. If an older build stops at the backup step, use the manual `.tar` method above. [#645](https://github.com/CroqueMr/libreelec-CB1/pull/645)

[Full changelog](https://github.com/CroqueMr/libreelec-CB1/compare/R2.2.1...R2.3.0)

### Video Analyzer in Kodi

*1917* on a Ryzen 5 7430U in SDR Conversion. Select any view to open it at full size.

<p align="center">
  <a href="images/r2.3.0/overview.jpg"><img src="images/r2.3.0/overview.jpg" width="48%" alt="Overview showing the histogram, five-second luminance history, waveform and chromaticity" title="Overview"></a>
</p>

<p align="center">
  <a href="images/r2.3.0/histogram.jpg"><img src="images/r2.3.0/histogram.jpg" width="48%" alt="Histogram comparing input and output peaks and the three luminance ranges" title="Histogram"></a>
  <a href="images/r2.3.0/luminance.jpg"><img src="images/r2.3.0/luminance.jpg" width="48%" alt="Five seconds of changing input and output brightness" title="Luminance"></a>
</p>

<p align="center">
  <a href="images/r2.3.0/waveform.jpg"><img src="images/r2.3.0/waveform.jpg" width="48%" alt="Luma waveform across the active picture" title="Waveform"></a>
  <a href="images/r2.3.0/colour.jpg"><img src="images/r2.3.0/colour.jpg" width="48%" alt="CIE chromaticity diagram and separate red, green and blue waveforms" title="Colour"></a>
</p>

*The five-second history in Overview and Luminance uses a simulated scene change to illustrate both curves.*
