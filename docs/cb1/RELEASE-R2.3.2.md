<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/af0389efd7a44385a3bfc3fc78eeb3e491972c38/docs/cb1/images/libreelec-cb1-studio-header.png" alt="LibreELEC × CB1" width="1200">
</p>

# R2.3.2 – Dolby Vision, playback and display fixes

## Changes since R2.3.1

R2.3.2 keeps the Kodi panels and CB1 Studio interface from R2.3.1. It brings the latest playback fixes to Linux 7.4.

### Dolby Vision and playback

- **Dolby Vision LLDV Reference and HDR10 LLDV Reference** – More precise CMv4.0 trims across shadows, midtones and highlights. Both outputs preserve colour better near the limits of the display gamut and handle low peak brightness more consistently.
- **Switching from the Dolby Vision menu to a film** – Kodi now checks the display’s original colour depth when starting HDR10 LLDV playback. This prevents a temporary 8-bit menu setting from blocking a supported 10- or 12-bit mode.
- **LLDV zoom** – Both LLDV outputs now resize the picture in display light before PQ encoding and apply the active area and profile limit at the final resolution.
- **Switching audio tracks** – Fixed a case where video could freeze while the sound continued after a track change or seek during Dolby Vision playback.
- **Playback and seeking** – Improved synchronisation at startup, after a seek and when switching profiles. Compatible HDR10+ source changes can keep the active Dolby Vision output. [#738](https://github.com/CroqueMr/libreelec-CB1/pull/738) [#739](https://github.com/CroqueMr/libreelec-CB1/pull/739) [#744](https://github.com/CroqueMr/libreelec-CB1/pull/744) [Kodi #270](https://github.com/CroqueMr/xbmc/pull/270)
- **Black bars** – The new expert setting **Disable L5 metadata** helps with incorrect borders. It is off by default. When enabled, Kodi ignores the file’s L5 offsets and sends zero offsets where applicable. Profiles protect detected black bars and Video Analyzer excludes them from its measurements. [#743](https://github.com/CroqueMr/libreelec-CB1/pull/743)
- **AV1 and interlaced video** – Updated the AV1 software decoder to dav1d 1.6.0 and improved upscaler selection when interlaced playback starts. [#710](https://github.com/CroqueMr/libreelec-CB1/pull/710)

<details>
<summary>Dolby Vision metadata and rendering details</summary>

- Preserved L3 midtone adjustments in scenes without L8 targets. Refined the L3 pivot, L8 precision, scene limits and highlight roll-off. [#703](https://github.com/CroqueMr/libreelec-CB1/pull/703) [#704](https://github.com/CroqueMr/libreelec-CB1/pull/704) [#710](https://github.com/CroqueMr/libreelec-CB1/pull/710) [#711](https://github.com/CroqueMr/libreelec-CB1/pull/711) [#715](https://github.com/CroqueMr/libreelec-CB1/pull/715) [#719](https://github.com/CroqueMr/libreelec-CB1/pull/719)
- Improved trim handling at low display peaks and in dark scenes. Corrected L11 white point and reference mode handling. [#721](https://github.com/CroqueMr/libreelec-CB1/pull/721) [#726](https://github.com/CroqueMr/libreelec-CB1/pull/726) [#730](https://github.com/CroqueMr/libreelec-CB1/pull/730)
- Improved the handling of home display targets, colour volume and transitions between display trims. [#734](https://github.com/CroqueMr/libreelec-CB1/pull/734) [#737](https://github.com/CroqueMr/libreelec-CB1/pull/737) [#742](https://github.com/CroqueMr/libreelec-CB1/pull/742)
- Retained matching L10 targets across display identifiers and respected profile peak limits on both outputs. [CB1 #179](https://github.com/CroqueMr/CB1/pull/179) [CB1 #180](https://github.com/CroqueMr/CB1/pull/180)

</details>

### Audio and diagnostics

- **Dolby Digital Plus 7.1 on Blu-ray** – The regular DD/DD+ Dialnorm setting now handles the AC-3 core and E-AC-3 surround extension together during passthrough. DD+ Atmos retains its separate experimental switch. Player Info shows the original and applied values when Dialnorm changes. [#717](https://github.com/CroqueMr/libreelec-CB1/pull/717) [#741](https://github.com/CroqueMr/libreelec-CB1/pull/741)
- **Player Info and Video Analyzer** – Smoother opening during Dolby Vision playback, outgoing L1 values in PQ and nits, and more reliable measurements during SDR and HDR conversions. [#695](https://github.com/CroqueMr/libreelec-CB1/pull/695) [#705](https://github.com/CroqueMr/libreelec-CB1/pull/705) [#706](https://github.com/CroqueMr/libreelec-CB1/pull/706)
- **CB1 Studio** – Profile list refreshes now wait for pending playback commands. This reduces conflicts when Studio reads settings during playback.
- **Screenshots** – Improved midtone brightness in full-resolution HDR and Dolby Vision captures. [#707](https://github.com/CroqueMr/libreelec-CB1/pull/707)

### Display and system

- **Display output** – Preserved HDR signalling during Intel HDMI audio setup, corrected limited-range SDR on NVIDIA and improved output reporting on AMD and DisplayPort. HDR10 playback can start on SDR-only displays and use SDR conversion. [#694](https://github.com/CroqueMr/libreelec-CB1/pull/694) [#700](https://github.com/CroqueMr/libreelec-CB1/pull/700) [#701](https://github.com/CroqueMr/libreelec-CB1/pull/701) [#708](https://github.com/CroqueMr/libreelec-CB1/pull/708) [#731](https://github.com/CroqueMr/libreelec-CB1/pull/731)
- **System** – Moved to Linux 7.4 final, fixed update backups for Flatpak cursor themes and added Hungarian to the update menu. [#697](https://github.com/CroqueMr/libreelec-CB1/pull/697) [#699](https://github.com/CroqueMr/libreelec-CB1/pull/699) [#710](https://github.com/CroqueMr/libreelec-CB1/pull/710)
- **External applications** – The Generic externalhelper recipe now enables Vulkan in wlroots where supported. Existing externalhelper installations require a separate add-on update. [#736](https://github.com/CroqueMr/libreelec-CB1/pull/736)

**CB1 2.6** · Dolby Vision LLDV Reference 1.8 · HDR10 LLDV Reference 1.8

Thanks to [Snuffpig](https://github.com/Snuffpig) for the interlaced playback fix and DisplayPort feedback, [frodo19](https://github.com/frodo19) for the Hungarian translation, and everyone who shared logs and samples.

### Install & update

- CB1 R1.4.1 or later – check for updates in Kodi’s LibreELEC settings or CB1 Studio once the signed catalogue is updated.
- Another compatible LibreELEC Generic x86-64 build – copy the `.tar` file to `/storage/.update/` and restart.
- Fresh install – write the `.img.gz` image to a USB drive using [LibreELEC USB-SD Creator](https://libreelec.tv/downloads/).

### Known issues

[AMD resume after standby](https://github.com/CroqueMr/libreelec-CB1/issues/690) and [4K60 artefacts on Intel Lunar Lake](https://github.com/CroqueMr/libreelec-CB1/issues/698) remain under investigation.

<details>
<summary>Language coverage</summary>

**Kodi CB1 settings** – English plus 74 translation catalogues. Coverage varies by language.

`af_za` `am_et` `ar_sa` `ast_es` `az_az` `be_by` `bg_bg` `bs_ba` `ca_es` `cs_cz` `cy_gb` `da_dk` `de_de` `el_gr` `en_au` `en_nz` `en_us` `eo` `es_ar` `es_es` `es_mx` `et_ee` `eu_es` `fa_af` `fa_ir` `fi_fi` `fo_fo` `fr_ca` `fr_fr` `gl_es` `he_il` `hi_in` `hr_hr` `hu_hu` `hy_am` `id_id` `is_is` `it_it` `ja_jp` `ko_kr` `lt_lt` `lv_lv` `mi` `mk_mk` `ml_in` `mn_mn` `ms_my` `mt_mt` `my_mm` `nb_no` `nl_nl` `pl_pl` `pt_br` `pt_pt` `ro_ro` `ru_ru` `si_lk` `sk_sk` `sl_si` `sq_al` `sr_rs` `sr_rs@latin` `sv_se` `szl` `ta_in` `te_in` `tg_tj` `th_th` `tr_tr` `uk_ua` `uz_uz` `vi_vn` `zh_cn` `zh_tw`

**LibreELEC update menu** – Chinese (Simplified and Traditional), Dutch, English, French, German, Hungarian, Italian, Japanese, Korean, Polish, Portuguese (Brazil and Portugal), Russian, Spanish and Turkish.

</details>

[Full changelog](https://github.com/CroqueMr/libreelec-CB1/compare/R2.3.1...R2.3.2)