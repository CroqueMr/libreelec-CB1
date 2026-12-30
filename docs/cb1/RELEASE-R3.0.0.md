<p align="center">
  <img src="images/r3/ink.svg" alt="LibreELEC × CB1" width="1200">
</p>

# R3.0.0 – Beyond the Picture

With R3.0.0, you can browse your library on a redesigned home screen, control playback from your phone and fine-tune both picture and sound in CB1 Studio.

- **CB1 Skins** – A complete visual redesign of LibreELEC and Kodi, from the boot screen to the library and playback controls. Choose from five colour palettes shared with CB1 Studio and CB1 Remote.
- **Omniphony** – Listen in binaural stereo on headphones or use 5.1 and 7.1 speakers with room correction. Follow moving sounds in a live 3D view.
- **CB1 Remote** – Control Kodi from your phone, switch audio tracks and subtitles, and open playback panels on the TV.
- **Dolby Vision LLDV Reference 2.0** – CB1 uses Dolby Vision metadata to adapt the tone mapping curve scene by scene. More precise handling of shadows, midtones and highlights brings both LLDV Reference outputs closer to the TV-led curve.

<p align="center">
  <img src="images/r3/ink-home.webp" alt="Kodi home screen in the Ink theme with 1917 selected in Continue watching" width="1200">
</p>

<p align="center">
  <a href="images/r3/kodi-tour-ink.mp4?raw=true"><img src="images/r3/tour-kodi-ink.svg" width="720" alt="Open the full Kodi tour — LibreELEC × CB1"></a>
  <br>
  <a href="images/r3/kodi-tour-ink.mp4?raw=true"><strong>▶ Take the Kodi tour</strong></a> · 1:12 · MP4 · 1080p60
</p>

<details>
<summary>Preview the Kodi tour · 23 seconds</summary>

<p align="center">
  <a href="images/r3/kodi-tour-ink.mp4?raw=true"><img src="images/r3/changelog/kodi.gif" alt="Kodi in Ink, from the film library to Player Info, Signal Analyzer, Omniphony and Quick Switch" width="1024"></a>
</p>

</details>

**Feedback welcome** – The Omniphony integration and the redesigned interface are new, so you may still encounter minor bugs. If something feels off, please [report it on GitHub](https://github.com/CroqueMr/libreelec-CB1/issues). Tell us which device you used, what you did and what happened. A screenshot or a Kodi log can help us reproduce the problem.

## Changes since R2.3.2

### A new home for films and TV shows

- **CB1 Skins** – Browse full-width artwork, switch between posters and lists, and move from a series to a season and its episodes. The home screen opens with a staggered animation. The navigation bar adapts to the artwork behind it.
- **Five themes** – Choose Ink, Slate, Altair, Frost or Boreal under **Settings → Player → CB1 Studio & Remote → CB1 theme**. The colours carry across Kodi’s playback panels, CB1 Studio and CB1 Remote.

<p align="center">
  <img src="images/r3/themes.gif" alt="Ink, Slate, Altair, Frost and Boreal on Kodi, CB1 Studio and CB1 Remote" width="1200">
</p>

<p align="center"><a href="https://croquemr.github.io/CB1-Gallery/"><strong>Compare themes and interfaces in 535 screenshots</strong></a><br><sub>Kodi · CB1 Studio · CB1 Remote</sub></p>

- **Playback controls** – Jump directly to Player Info, Quick Switch, Signal Analyzer or Omniphony. When you seek, a compact indicator shows how far you moved. Interface sounds are off by default on Generic x86-64.
- **Player Info** – Three columns show the source, the active circuit and profile, and the video and audio output.
- **Signal Analyzer** – Open Player Info with **O**, then press **OK**. Check the histogram, luminance history, waveform and colour gamut. Switch to Omniphony and press **Up** or **OK** to expand the 3D view. Press **Down** or **OK** to return.
- **Quick Switch** – Choose a circuit, upscaler or audio renderer during playback. The Profiles tab appears when processing profiles are enabled and a compatible profile is available.

<details>
<summary>View Kodi screenshots in Ink</summary>

<p align="center">
  <img src="images/r3/player-info.webp" alt="Player Info showing Dolby Vision Master Reference and Omniphony headphones" width="97%">
  <br>
  <img src="images/r3/kodi-signal-analyzer.webp" width="48%" alt="Signal Analyzer with live Omniphony object levels">
  <img src="images/r3/kodi-omniphony.webp" width="48%" alt="Omniphony headphones and moving objects in the expanded 3D scene">
  <br>
  <img src="images/r3/kodi-quick-switch.webp" width="48%" alt="Quick Switch with Omniphony headphone rendering selected">
  <img src="images/r3/kodi-power-options.webp" width="48%" alt="Power options in the Ink theme">
</p>

</details>

### CB1 Remote

Turn on **Activate CB1 Studio & Remote** under **Settings → Player → CB1 Studio & Remote**. Kodi shows two addresses. Open **CB1 Remote** on your phone for playback controls or **CB1 Studio** for picture and audio settings.

- **Library** – Resume a film or episode from **Continue watching**. Search movies, TV shows or episodes, browse seasons and choose whether to resume or start over.
- **Now playing** – View the poster, pause, seek, skip chapters and select audio tracks, subtitles or an audio renderer. The controls follow playback changes made with a keyboard or another remote.
- **On-screen panels** – Open Player Info, Signal Analyzer, Omniphony or Quick Switch on the TV from your phone.
- **LG TV control over IP** – Discover a compatible LG webOS TV on your local network or enter its IP address, then accept the pairing request on the TV. Control volume and mute, switch HDMI inputs and adjust picture settings such as OLED pixel brightness and contrast when available.
- **Optional power sync** – Wake the TV with Kodi via Wake-on-LAN and switch to Kodi’s HDMI input. You can also have Kodi turn off the TV when it shuts down, but only if that input is active.

**Network access** – Both interfaces are off by default. CB1 Studio requires a password. Anyone on the local network can use CB1 Remote, including paired TV controls, so enable it only on a trusted network.

<p align="center">
  <img src="images/r3/mobile-tour.webp" width="100%" alt="CB1 Remote playing 1917, library search with Continue watching, and the option to resume Blade Runner 2049. CB1 Studio shows a dynamic tone curve and room measurements.">
  <br>
  <sub>CB1 Remote · Playback, search and resume &nbsp; | &nbsp; CB1 Studio · Tone mapping and room measurements</sub>
</p>

### Omniphony · Spatial audio and room correction

[Omniphony](https://github.com/mgth/Omniphony), created by [Mathieu Grenet](https://github.com/mgth), is an **optional, experimental** audio renderer. It processes supported soundtracks on the PC and sends PCM to your audio device. Supported sources include Dolby TrueHD Atmos, Dolby Digital Plus Atmos and DTS:X.

Kodi remains the default audio renderer. If your receiver already handles the soundtrack, you can keep your existing passthrough settings.

Try **Quick Switch → Omniphony** while playing a seekable film. Choose **Headphones** or **Speakers** for this film only. Select **Use this audio renderer by default** to keep the choice for future playback. Choose **Kodi** to return to your usual decoder or passthrough.

- **Headphones** – Listen in binaural stereo using a virtual speaker layout. Advanced options include personal SOFA files and head tracking with compatible equipment.
- **Speakers** – Configure 5.1 and 7.1 PCM layouts independently. Adjust channel gain, delay and crossover. The output device must accept the selected channel count.
- **3D scene** – Follow audible objects, their paths and the output levels. In CB1 Studio, change the view, hide labels or adjust trail length. These controls affect the visualisation only.
- **Room correction** – Stop playback, connect a compatible measurement microphone and measure one listening position. Inspect each speaker’s frequency response and decay. Review the proposed gains, delays and filters before applying them. The corrected curve is a prediction. The subwoofer is measured separately and excluded from automatic alignment and filter design.
- **Diagnostics** – CB1 Studio shows the loaded Omniphony version alongside NScale in System. Audio diagnostics appear in the shared Kodi log.

<p align="center">
  <img src="images/r3/omniphony-scene-ink.jpg" width="48%" alt="CB1 Studio in the Ink theme showing ten active audio objects, their coloured trails around the listener and 5.1 speaker levels.">
  <img src="images/r3/omniphony-room-ink.jpg" width="48%" alt="Omniphony Room correction in CB1 Studio showing the 3D decay plot for the front left speaker from 20 to 300 Hz.">
  <br>
  <sub>Omniphony in CB1 Studio · 3D scene and speaker levels (left) · Room correction and 3D decay (right)</sub>
</p>

### CB1 Studio · Picture profiles and Live Edit

<p align="center">
  <a href="https://croquemr.github.io/CB1-Gallery/tours/studio.mp4"><img src="images/r3/tour-studio-ink.svg" width="720" alt="Play the CB1 Studio &amp; Omniphony tour — LibreELEC × CB1"></a>
  <br>
  <a href="https://croquemr.github.io/CB1-Gallery/tours/studio.mp4"><strong>▶ CB1 Studio tour</strong></a> · 1:14 · Picture profiles at 0:09 · Omniphony at 0:37
</p>

- **Desktop and mobile** – The editor opens on your profiles. Picture profiles and Omniphony have separate controls, so changing your headphones or speaker setup leaves the picture untouched.
- **Live Edit** – Sliders keep their position and focus as Kodi responds. The playback bar shows when Live Edit is active. Use **… → Stop Live Edit** to return to the saved profile.
- **Paused pictures** – The graph can retain the measured input peak when Kodi redraws the same paused frame. Changing the curve recalculates the output. Resuming playback brings back live measurements.
- **Dynamic tone mapping** – Both GPU rendering paths now use the same scene measurements for peak and average brightness. Adaptive HDR transitions follow video timing between measurements. SDR conversion preserves more detail just above black. [#763](https://github.com/CroqueMr/libreelec-CB1/pull/763) · [#764](https://github.com/CroqueMr/libreelec-CB1/pull/764)
- **Onscreen and Video Analyzer** – Previews and screenshots follow the frame Kodi actually presented. Detected black bars are excluded from input and output measurements when the L5 override is active.

### Dolby Vision and playback

**Dolby Vision LLDV Reference** and **HDR10 LLDV Reference** both move from **1.8 to 2.0**. The same rendering changes apply whether the display receives player-led Dolby Vision or HDR10.

- **Shadows, midtones and highlights** – Improved precision when applying Dolby Vision trims, including Mid Contrast. Both circuits now keep the fractional part of the scene average when mapping midtones. This version also preserves dark shades and respects the profile’s highlight limit more accurately. Results can still differ from TV-led Dolby Vision. [#749](https://github.com/CroqueMr/libreelec-CB1/pull/749) · [#755](https://github.com/CroqueMr/libreelec-CB1/pull/755) · [#760](https://github.com/CroqueMr/libreelec-CB1/pull/760)
<details>
<summary>Framing, FEL playback and chapter seeks</summary>

- **Encoded black bars** – When L5 active-area metadata is missing, both LLDV outputs check the reconstructed picture, including FEL detail, before protecting black bars. The player keeps the full frame if the boundaries are uncertain. [#752](https://github.com/CroqueMr/libreelec-CB1/pull/752) · [#753](https://github.com/CroqueMr/libreelec-CB1/pull/753)
- **Incorrect borders** – The new expert option **Disable L5 metadata** is available in Kodi and CB1 Studio. Leave it off to follow the film’s original framing. Player Info now reports the L5 metadata sent to a TV-led display. [#743](https://github.com/CroqueMr/libreelec-CB1/pull/743) · [#750](https://github.com/CroqueMr/libreelec-CB1/pull/750)
- **Dolby Vision playback** – TV-led playback now accepts valid L5 framing on P5 and P8 without L1. AV1 Profile 10 files that require a missing enhancement layer play their compatible HDR10 base using your HDR10 settings.
- **FEL and seeking** – Improved the first moving frames after a still image, playback restarts and chapter seeks when frames arrive out of order. [#756](https://github.com/CroqueMr/libreelec-CB1/pull/756) · [#762](https://github.com/CroqueMr/libreelec-CB1/pull/762) · [#766](https://github.com/CroqueMr/libreelec-CB1/pull/766)

</details>

### Blu-ray, menus and subtitles

- **Forced subtitles** – With foreign-language audio, Kodi can select a single forced default track in the interface language and retain it when the stream list changes. [#757](https://github.com/CroqueMr/libreelec-CB1/pull/757) · [#759](https://github.com/CroqueMr/libreelec-CB1/pull/759)
- **Playlist transitions** – Reduced unexpected jumps at seamless clip boundaries. Temporary clip defaults no longer replace the playlist’s audio and subtitle choices. [#756](https://github.com/CroqueMr/libreelec-CB1/pull/756) · [#758](https://github.com/CroqueMr/libreelec-CB1/pull/758)
- **Disc menus** – Improved menu transparency and layer order on both LLDV outputs. Selecting a disc subtitle during a BD-J menu transition now releases the previous external subtitle. [#755](https://github.com/CroqueMr/libreelec-CB1/pull/755) · [#769](https://github.com/CroqueMr/libreelec-CB1/pull/769)

### Known limitations

- **Omniphony** – Playback tests covered TrueHD Atmos and DTS:X. The DTS:X sample used fixed height channels. Moving DTS:X objects, physical 5.1 and 7.1 speaker routing, microphone calibration and head tracking still need hardware verification.
- **Network playback** – One high-bitrate FEL remux showed skipped frames over the test network with both Kodi and Omniphony. The same issue did not appear in the local SSD sample. The cause is still under investigation.
- **Video Analyzer** – During Live Edit in TV-led Master Reference, the luminance history can appear without the input and output samples needed by the other graphs.

### Install & update

Back up your Kodi settings before upgrading. For an existing CB1 installation, use the signed updater to keep a rollback snapshot.

- **CB1 R1.4.1 or later** – Once R3.0.0 is in the signed catalogue, open **Settings → LibreELEC → Updates → Check for updates** or **CB1 Studio → System → Software updates**.
- **Another compatible LibreELEC Generic x86-64 build** – Copy the update `.tar` to `/storage/.update/` and restart. Manual installation skips the automatic exchange of settings backups.
- **Fresh install** – Write the `.img.gz` image to a USB drive with [LibreELEC USB-SD Creator](https://libreelec.tv/downloads/).

<details>
<summary>Returning to R2.3.2 and restoring R3 settings</summary>

A signed upgrade from R2.3.2 saves a snapshot of that build. Returning to R2.3.2 requires its verified snapshot. A fresh R3 installation does not include one.

If you upgrade again, changes made in R2.3.2 stay active. To recover the earlier R3 setup, choose **CB1 Studio → System → Software updates → Restore saved settings**. This restores all Kodi data together, including picture profiles, skin settings, speaker layouts and room correction. The updater keeps your R2.3.2 changes in a separate backup.

</details>

**CB1 engine** 2.6 · **Omniphony** 0.8.0 · **Kodi** 22.0 RC2 · **Linux** 7.4 · **Generic x86-64**

Thanks to [Mathieu Grenet](https://github.com/mgth) for Omniphony, [Om Gupta](CREDITS.md) for the skin design inspiration, the Estuary team for the Kodi skin foundation and [Snuffpig](https://github.com/Snuffpig) for the Blu-ray playback work.
