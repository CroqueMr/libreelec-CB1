<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/50a3637bec65f965f70a1b7bab84110ab91441f3/docs/cb1/images/libreelec-cb1-studio-header.png" alt="LibreELEC × CB1" width="1200">
</p>

# R2.2.1 - LLDV picture fidelity, HDMI levels and Blu-ray subtitle sync

## Changes since R2.2.0

### Dolby Vision LLDV Reference and HDR10 LLDV Reference

- **Better handling of Dolby Vision CMv4.0 trims.** Both player-led circuits now distinguish home viewing targets from cinema targets. When a title contains a 100-nit L8 reference, CB1 can use it alongside the other authored trims and the mastering peak to calculate the adjustment for your display. This also restores the response to the first CMv4.0 flash on Salty01’s V6 FEL test pattern.
- **More consistent scene brightness.** An extreme L3 midtone offset no longer discards valid minimum and maximum luminance values. CMv2.9 playback keeps its own trim selection.
- **More accurate colour near black on HDR10 LLDV Reference.** CB1 now aligns the base and enhancement layers on their original sampling grids before converting the reconstructed FEL picture to linear RGB. This reduces a red shift measured in dark scenes of *1917*.
- **Disable L2 trims** now applies to both LLDV Reference circuits. It remains off by default. Turning it on leaves authored L8 trims available and preserves the source metadata.
- **Player Info** now distinguishes metadata present in the file from adjustments used to render the picture. For example, Tone Detail appears under **Used by CB1** only when it was applied. A neutral L8 trim can take precedence over L2 without either appearing as an active adjustment.
- **LLDV fidelity remains a work in progress.** Some colours can still differ from TV-Led playback, particularly near dark edges in 4:2:2 output.

### HDMI output and playback stability

- **HDR10 Rendering and HDR10 LLDV Reference** now keep the RGB levels sent by Kodi in sync with the range signalled over HDMI. Previously, a Limited picture could be flagged as Full, making blacks look grey. Auto follows the driver’s HDMI range selection.
- **NVIDIA** drivers without a Broadcast RGB control retain the driver’s native range. Kodi avoids applying a software range reduction that the driver cannot signal. Your saved preference is preserved.
- **Dolby Vision TV-Led** can recover when a TV or AV receiver wakes up and temporarily stops reporting its capabilities during pause. Kodi checks the display again before resuming playback.
- Leaving **Video calibration** during playback or pause keeps the film’s resolution and refresh rate. This avoids an unnecessary switch through the Kodi menu mode that could interrupt HDR or Dolby Vision.
- **Radeon RX 540X and RX 550** now support 4K LLDV at 23.976, 24, 25, 29.97 and 30 Hz over compatible HDMI connections. Native 10-bit output remains preferred where available. Packed 12-bit 4:2:2 remains an explicit experimental option. Thanks to [Pihaar](https://github.com/CroqueMr/libreelec-CB1/pull/585) for the driver changes and RX 540X testing.

### Blu-ray playback and subtitles

- Fixed an issue where **external SRT subtitles** could drift out of sync when playing a Blu-ray ISO through its original menu. Kodi now follows the playlist time of the picture being displayed, even when the disc reader has already moved to the next clip. This also keeps subtitles aligned after seeking.
- Special thanks to **[MrPhenix007](https://github.com/MrPhenix007)** for reporting [#447](https://github.com/CroqueMr/libreelec-CB1/issues/447), retesting both discs on R2.2.0 and [proposing the patch](https://github.com/CroqueMr/libreelec-CB1/issues/447#issuecomment-7760560649) that uses video timestamps to keep subtitles in sync.

### Kodi and CB1 Studio languages

- Restored translations that had reverted to English after changes to the original Kodi wording. This affected default playback descriptions, Adaptive HDR Mapping, LLDV output help, diagnostics and upscaling.
- Updated Hungarian terminology and added translations for **Display target** and **Kodi menu output** in German, Hungarian, Italian, Spanish and Portuguese. Thanks to [frodo19](https://github.com/CroqueMr/libreelec-CB1/issues/576) for the report and Hungarian corrections.
- Updated the English fallback text in **CB1 Studio** to match Kodi, including fixed profile assignments and playback settings.

<details>
<summary>Interface language coverage</summary>

**Kodi and CB1 Studio** — English plus 74 regional language catalogues. Translation coverage varies by setting. Missing translations fall back to English.

af-ZA, am-ET, ar-SA, ast-ES, az-AZ, be-BY, bg-BG, bs-BA, ca-ES, cs-CZ, cy-GB, da-DK, de-DE, el-GR, en-AU, en-GB, en-NZ, en-US, eo, es-AR, es-ES, es-MX, et-EE, eu-ES, fa-AF, fa-IR, fi-FI, fo-FO, fr-CA, fr-FR, gl-ES, he-IL, hi-IN, hr-HR, hu-HU, hy-AM, id-ID, is-IS, it-IT, ja-JP, ko-KR, lt-LT, lv-LV, mi, mk-MK, ml-IN, mn-MN, ms-MY, mt-MT, my-MM, nb-NO, nl-NL, pl-PL, pt-BR, pt-PT, ro-RO, ru-RU, si-LK, sk-SK, sl-SI, sq-AL, sr-RS, sr-Latn-RS, sv-SE, szl, ta-IN, te-IN, tg-TJ, th-TH, tr-TR, uk-UA, uz-UZ, vi-VN, zh-CN, zh-TW

**Display target and Kodi menu output** — The full set of 29 related Kodi messages is translated in de-DE, es-AR, es-ES, es-MX, fr-CA, fr-FR, hu-HU, it-IT, pt-BR and pt-PT.

**LibreELEC update selector** — Dedicated update labels are available in de-DE, en-GB, es-ES, fr-FR, it-IT, ja-JP, ko-KR, nl-NL, pl-PL, pt-BR, pt-PT, ru-RU, tr-TR, zh-CN and zh-TW.

</details>

### Engine and build

- **CB1 engine 2.2** updates the LLDV circuit revisions. Dolby Vision LLDV Reference and HDR10 LLDV Reference report version **1.4**. The four Dolby Vision LLDV Rendering conversions from SDR, HDR10, HDR10+ and HLG report **1.2**. Existing circuit IDs and profile assignments are unchanged.
- Restored the desktop OpenGL build. The standard Generic image continues to use OpenGL ES. Thanks to [sunlollyking](https://github.com/CroqueMr/libreelec-CB1/pull/578).

### Install & Update

- **From LibreELEC × CB1 R1.4.1 or later** — In Kodi, open **Settings → LibreELEC → Updates → Check for updates**, then choose **R2.2.1** in **Available versions** once it appears in the signed catalogue. In CB1 Studio, open **System → Software updates**.
- **From another compatible LibreELEC Generic x86-64 build** — Copy the update `.tar` file to `/storage/.update/` and restart.
- **For a fresh install** — Write the Generic x86-64 image to a USB drive using [LibreELEC USB-SD Creator](https://libreelec.tv/downloads/) and boot from it.

[Full changelog](https://github.com/CroqueMr/libreelec-CB1/compare/R2.2.0...R2.2.1)
