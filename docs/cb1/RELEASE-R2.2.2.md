<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/50a3637bec65f965f70a1b7bab84110ab91441f3/docs/cb1/images/libreelec-cb1-studio-header.png" alt="LibreELEC × CB1" width="1200">
</p>

# R2.2.2 - Full Dolby Vision Profile 20 support in 2D and 3D, improved LLDV and small fixes

## Changes since R2.2.1

### Watch Dolby Vision Profile 20 films in 2D or 3D

- **2D** — Choose **Monoscopic / 2D** to play one view in **Dolby Vision TV-Led** or **LLDV** on compatible displays. LLDV supports up to **30 fps**.
- **3D** — Kodi plays both views using its native stereoscopic output on compatible hardware. Dolby Vision signalling is only available in 2D.

**Player Info** and **CB1 Studio** show the source profile (20.0 or 20.4), the selected eye and the output format. [Playback guide](https://github.com/CroqueMr/libreelec-CB1/blob/556c708e49609948fb353b36a15af646738b5839/docs/cb1/3D.md#dolby-vision-profile-20)

### Picture quality and HDMI

- **Dolby Vision LLDV Reference and HDR10 LLDV Reference** now apply Dolby Vision CMv4.0 colour adjustments more accurately in shadows and highly saturated areas. Dark greys stay neutral. The tone mapping curve is unchanged. [#638](https://github.com/CroqueMr/libreelec-CB1/pull/638) [#640](https://github.com/CroqueMr/libreelec-CB1/pull/640)
- **HDR10 Native and HDR10 LLDV Reference** now offer experimental **12-bit YCbCr 4:4:4**. Stop playback to select it in **Video output formats**. Your GPU, display and any receiver in between must support it at the selected resolution and refresh rate. [GPU compatibility](https://github.com/CroqueMr/libreelec-CB1/pull/637)
- **SDR and HDR10** have cleaner greys in YCbCr and corrected black and white levels in Limited RGB, especially on NVIDIA.
- **More reliable HDR10 negotiation over HDMI.** **HDR10 Native → Auto** prefers 10 bits or more, with an **8-bit fallback** on older Intel HDMI outputs if the driver rejects 10-bit output. Manually selected 10-bit and 12-bit modes remain strict. [#648](https://github.com/CroqueMr/libreelec-CB1/pull/648)

### Check your HDMI signal

Press **O** during playback and look under **Output**. **Active** shows the format reported by the driver. **Requested** appears only if it differs or the active format is unknown. **Useful bits** tells you when a 12-bit LLDV signal carries 10 bits of picture data.

**RGB 8-bit is normal for Dolby Vision TV-Led.** Kodi marks a confirmed HDR10 fallback as **8-bit Fallback**. For more detail, open **Display & output settings → Active signal** in CB1 Studio. [#653](https://github.com/CroqueMr/libreelec-CB1/pull/653)

If the picture goes black or the display loses the signal, Kodi logs now record HDMI mode changes and the driver’s response. [#655](https://github.com/CroqueMr/libreelec-CB1/pull/655)

### Playback and audio fixes

- Improved frame timing for **24 fps films at 60 Hz**, including NScale and NScale Fast. Zooming a 4K film on a 4K display no longer triggers automatic upscaling.
- Fixed black or frozen pictures on some **HEVC and AV1 HDR streams**. On Intel N100, use native HLG if 4K60 conversion to Dolby Vision fails.
- Improved HDMI recovery after standby, reduced HDR10 startup delays and corrected audio sync after display mode changes.
- Fixed **Dolby Digital Plus 5.1 and 7.1** passthrough errors with dialogue normalisation disabled. The setting now covers all channels on supported 7.1 tracks. Atmos passes through unchanged.
- Player Info retains mastering and MaxCLL values when reopened. Logs now pinpoint decoding failures on **Dolby Vision Profile 7 FEL** titles.
- Kodi keeps your place in **SMB folders** during brief server interruptions. Added **USB4** support to address high standby power on some AMD systems.

### Acknowledgements

Special thanks to [DMDreview](https://www.youtube.com/@dmdreview) for measuring how closely CB1’s video output matches the reference signal and for the practical advice that helped improve output accuracy.

Thanks to [CorentinB](https://github.com/CroqueMr/xbmc/pull/172) for identifying the Intel HDMI timing issue, and to [Snuffpig](https://github.com/CroqueMr/libreelec-CB1/pull/340) for the [Player Info proposal](https://github.com/CroqueMr/xbmc/pull/117), the frame timing traces and the fixes for [HDR10 startup](https://github.com/CroqueMr/xbmc/pull/196) and [audio sync](https://github.com/CroqueMr/xbmc/pull/199).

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

- **From LibreELEC × CB1 R1.4.1 or later** — In Kodi, open **Settings → LibreELEC → Updates → Check for updates**, then choose **R2.2.2** in **Available versions** once it appears in the signed catalogue. In CB1 Studio, open **System → Software updates**.
- **From another compatible LibreELEC Generic x86-64 build** — Copy the update `.tar` file to `/storage/.update/` and restart.
- **For a fresh install** — Write the Generic x86-64 image to a USB drive using [LibreELEC USB-SD Creator](https://libreelec.tv/downloads/) and boot from it.

**Docker users** — Updates keep Docker data in place. Back up your volumes separately. Kodi blocks a rollback or restore if it would replace the entire profile while Docker data is present. If an older build stops at the backup step, use the manual `.tar` method above. [#645](https://github.com/CroqueMr/libreelec-CB1/pull/645)

[Full changelog](https://github.com/CroqueMr/libreelec-CB1/compare/R2.2.1...R2.2.2)
