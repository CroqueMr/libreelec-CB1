<img src="docs/cb1/images/r31/ink.svg" width="100%" alt="LibreELEC × CB1">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/cb1/images/cb1-preview-version-dark.svg">
  <img src="docs/cb1/images/cb1-preview-version-light.svg" alt="CB1-R3.1.0 · CB1 2.6 · Kodi 22.0 RC2 · Omniphony 0.8.0" width="100%">
</picture>

**LibreELEC × CB1** is a Linux-based operating system that turns an x86-64 PC into a dedicated home cinema player. It boots straight into Kodi, so you can browse your library, open the original Blu-ray menus and resume a film right where you left off.

Our goal is **the most faithful video output possible**. We modified the graphics drivers to preserve the original colours, black levels and highlight detail on your TV or projector.

On compatible hardware, CB1 supports **HDR10+** and **Dolby Vision** out of the box, including **Profile 7 FEL** playback and both **TV-led** and **player-led (LLDV)** output.

With [CB1 Remote](#cb1-remote), you can browse your library and control both Kodi and a compatible LG webOS TV from your phone.

For more control, open [CB1 Studio](#cb1-studio) in a browser while the film plays. Fine-tune dynamic tone mapping for your TV or projector. [Omniphony](https://github.com/mgth/Omniphony), created by [Mathieu Grenet](https://github.com/mgth), brings binaural audio to headphones and room correction to speakers.

<p align="center">
  <img src="docs/cb1/images/r31/home.webp" alt="Kodi home screen in the Ink theme with 1917 selected in Continue watching" width="1200">
</p>

<p align="center">
  <a href="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/7a9dcb82dfe2151029eeb1050bd2dfc0be0bbb5b/docs/cb1/images/r31/tour.mp4"><strong>▶ Watch the R3.1.0 tour</strong></a> · 2:17 · 1080p ·
  <a href="docs/cb1/RELEASE-R3.1.0.md">What changed since R3.0.0</a>
</p>

## Keep watching on Home

<p align="center">
  <img src="https://raw.githubusercontent.com/CroqueMr/libreelec-CB1/7a9dcb82dfe2151029eeb1050bd2dfc0be0bbb5b/docs/cb1/images/r31/now-playing.gif" width="768" alt="1917 keeps playing in the Now playing pill on Home. Press Up and choose Stop to close it.">
</p>

With background playback enabled, leave full screen and the film keeps playing in the **Now playing** pill. Select the pill to return to the film, or press **Up** to pause or stop. When you stop, the tabs slide back to the centre.

Video pauses by default. To keep it playing, turn on **Configure skin → Advanced features → Continue playback in background**. This can increase the load on slower devices.

Choose five or six landscape tiles or seven portrait posters on Home, in Carousel or Scroller.

## Your library and your music

Choose your starting tab, arrange your shelves and preview the layout before you apply it. Open an album and put on a track. The **Now playing** pill stays beside your tabs while you browse. Press **Up** on it for playback controls.

<p>
  <img src="docs/cb1/images/r31/tabs.webp" width="49%" alt="Customise tabs with a live preview">
  <img src="docs/cb1/images/r31/player.webp" width="49%" alt="Music player and queue">
</p>

**Omniphony Monitor** shows the audio scene without changing Kodi's playback path. With passthrough enabled, your receiver still handles the bitstream. [How Monitor works](docs/cb1/OMNIPHONY.md#omniphony-monitor)

<p align="center">
  <a href="docs/cb1/images/r31/scene-perspective.webp"><img src="docs/cb1/images/r31/scene-perspective.webp" width="54%" alt="CB1 Studio showing Omniphony Monitor in perspective with passthrough enabled"></a>
  <a href="docs/cb1/images/r31/scene-drag.gif"><img src="docs/cb1/images/r31/scene-drag.gif" width="44.6%" alt="Dragging the 3D scene to view the speakers and moving audio objects from another angle"></a>
  <br>
  <sub>Drag the 3D scene in CB1 Studio to look around the room. <a href="docs/cb1/RELEASE-R3.1.0.md#omniphony-monitor-with-passthrough">Monitor demo</a> with simulated audio objects.</sub>
</p>

This branch contains the R3.1.0 source candidate. For standard Kodi, download the [standalone Abyss skin 1.0.1](https://github.com/CroqueMr/CB1-Abyss-Skin/releases/tag/v1.0.1).

## From the file to your screen

A **circuit** determines how CB1 plays a film on your display. Here are three ways to watch the same Dolby Vision Profile 7 FEL title.

![Dolby Vision Master Reference for TV-led Dolby Vision, HDR LLDV Reference for HDR10 and SDR Conversion for SDR](docs/cb1/images/r3/circuits.svg)

- **Dolby Vision Master Reference** reconstructs the full picture and sends the Dolby Vision metadata to your TV for the final tone mapping.
- **[HDR LLDV Reference](docs/cb1/LLDV.md#hdr10-lldv-reference)** lets you watch Dolby Vision films on an HDR10 TV or projector that doesn’t support Dolby Vision. CB1 renders the picture for your display’s brightness and colour gamut, then sends a standard HDR10 signal.
- **SDR Conversion** compresses bright highlights to fit the range of an SDR display.

**Dolby Vision** supports both TV-led playback and player-led LLDV. With **HDR10+**, compatible displays can use the original scene metadata. **HDR10, HLG and SDR** can play in their native formats.

**Blu-ray and UHD Blu-ray** playback includes original HDMV and BD-J menus, chapters, extras, audio tracks and subtitles. [Blu-ray 3D](docs/cb1/3D.md) is available on supported setups.

[R3.1.0 changelog](docs/cb1/RELEASE-R3.1.0.md) · [Downloads and release notes](https://github.com/CroqueMr/libreelec-CB1/releases) · [Check your hardware](#recommended-hardware) · [Get started](#getting-started) · [CB1 Remote](#cb1-remote) · [CB1 Studio](#cb1-studio)

<details>
<summary>Explore video formats, conversions and upscaling</summary>

- [Dolby Vision Reference and Master Reference](docs/cb1/PROCESSING.md#reference-and-master-reference) · [Player-led LLDV](docs/cb1/LLDV.md) · [Dolby Vision to HDR10](docs/cb1/PROCESSING.md#dolby-vision-to-hdr10-rendering)
- [Native playback](docs/cb1/NATIVE-PLAYBACK.md) · [SDR output and conversion](docs/cb1/PLAYBACK.md#sdr-default-playback) · [HDMI format support](docs/cb1/DRIVER-COVERAGE.md)
- [Dolby Vision Profile 20 in 2D](docs/cb1/3D.md#dolby-vision-profile-20) · [Blu-ray menus and subtitles](docs/cb1/PLAYBACK.md#bitmap-subtitles-and-blu-ray-menus)
- [CB1 NScale](#cb1-nscale) can upscale lower-resolution sources independently of the playback circuit.

</details>

## Dolby Vision output accuracy

How closely does the player reproduce the reference signal? DMDreview compared **Dolby Vision Master Reference** on LibreELEC × CB1 with the AM6B+ and Dune using the same greyscale test pattern. The results show how often the output differed from the reference and by how many 12-bit code values.

[![DMDreview’s greyscale comparison of Dolby Vision output in 12-bit code values](docs/cb1/images/r3/accuracy-ink.svg)](https://www.youtube.com/watch?v=-9wbVaEgMX8)

[View the measurements](docs/cb1/images/r3/accuracy-ink.svg) · [Watch the independent test](https://www.youtube.com/watch?v=-9wbVaEgMX8)

*DMDreview tested R1.0.0 Beta5. The comparison covers this pattern and playback mode.*

## Kodi during playback

Open **Player Info** from the playback controls or press **O**. Read across the panel to see the file format, the active circuit and profile, and the signal sent to your display and audio system.

<p align="center">
  <img src="docs/cb1/images/r3/player-info.webp" alt="Player Info showing Dolby Vision Profile 7 FEL, Master Reference, TV-led output and binaural PCM." width="100%">
  <br>
  <sub>Dolby Vision Master Reference with a Profile 7 FEL source and Omniphony headphones.</sub>
</p>

- **Signal Analyzer** opens with **OK** from Player Info. Check the histogram, brightness over time, waveform and colour gamut. On the Omniphony tab, press **Up** or **OK** to expand the 3D scene and **Down** or **OK** to return.
- **Quick Switch** lets you try another circuit, upscaler or audio renderer while the film plays. The Profiles tab appears when processing profiles are enabled and a compatible profile is available.

<details>
<summary>View Kodi screenshots in Ink</summary>

<p align="center">
  <img src="docs/cb1/images/r3/kodi-signal-analyzer.webp" width="48%" alt="Signal Analyzer with live Omniphony object levels">
  <img src="docs/cb1/images/r3/kodi-omniphony.webp" width="48%" alt="Omniphony headphones and moving objects in the expanded 3D scene">
  <br>
  <img src="docs/cb1/images/r3/kodi-quick-switch.webp" width="48%" alt="Quick Switch with Omniphony headphone rendering selected">
  <img src="docs/cb1/images/r3/kodi-power-options.webp" width="48%" alt="Power options in the Ink theme">
</p>

</details>

### One theme across your screens

Choose **Ink**, **Slate**, **Altair**, **Frost** or **Boreal** in Kodi under **Settings → Player → CB1 Studio & Remote → CB1 theme**. The colours carry across the playback panels, CB1 Studio and CB1 Remote.

![The Kodi movie gallery, CB1 Studio with dynamic tone mapping on a tablet and CB1 Remote on a phone in all five themes](docs/cb1/images/r3/themes.gif)

<p align="center"><a href="https://croquemr.github.io/CB1-Gallery/"><strong>Compare themes and interfaces in 535 screenshots</strong></a><br><sub>Kodi · CB1 Studio · CB1 Remote</sub></p>

[CB1 Abyss Skin for Kodi](https://github.com/CroqueMr/CB1-Abyss-Skin) shares the five themes with LibreELEC × CB1. The built-in edition adds player controls for CB1 and [Omniphony](https://github.com/CroqueMr/Omniphony).

## CB1 Remote

In Kodi, go to **Settings → Player → CB1 Studio & Remote** and enable **Activate CB1 Studio & Remote**. On your phone, open the **CB1 Remote** address shown there.

Resume a film or episode from **Continue watching**, search your library or browse a series by season. Pause, seek, skip chapters and select audio tracks or subtitles. You can also open Player Info, Signal Analyzer, Omniphony and Quick Switch on the TV.

**LG TV control over IP** – Pair a compatible LG webOS TV in **CB1 Remote → Settings → Control an LG TV**. From your phone, adjust the TV volume, switch HDMI inputs and change the picture settings available in the active mode. You can also have Kodi wake the TV and switch to its HDMI input.

<p align="center">
  <a href="docs/cb1/images/r3/phone-lg-tv.webp"><img src="docs/cb1/images/r3/phone-lg-tv.webp" width="16%" alt="CB1 Remote controlling an LG OLED G5, with HDMI input, picture mode, OLED pixel brightness and contrast."></a>
  <img src="docs/cb1/images/r3/mobile-tour.webp" width="82.6%" alt="CB1 Remote playing 1917, library search with Continue watching, and the option to resume Blade Runner 2049. CB1 Studio shows a dynamic tone curve and room measurements.">
  <br>
  <sub>CB1 Remote · LG TV controls, playback, search and resume &nbsp; | &nbsp; CB1 Studio · Tone mapping and room measurements</sub>
</p>

## CB1 Studio

Open CB1 Studio in a browser on your local network. The film stays on the TV while you adjust the picture or set up your headphones, speakers and room correction.

In Kodi, go to **Settings → Player → CB1 Studio & Remote**, enable **Activate CB1 Studio & Remote** and open the **CB1 Studio** address shown there.

https://github.com/user-attachments/assets/edd45070-4044-475a-bdad-8148ff85f657

<p align="center">
  <a href="https://croquemr.github.io/CB1-Gallery/tours/studio.mp4"><strong>▶ CB1 Studio tour</strong></a> · 1:14 · Picture profiles at 0:09 · Omniphony at 0:37
</p>

### Video · Tune the picture for your display

Watching HDR films on a projector? Create an HDR to SDR profile, set the output peak for your screen and choose a tone mapping curve. In **Live Edit**, switch between the original and adjusted picture before saving.

- **Dynamic tone mapping** adapts to changes in brightness. Watch the curve move as the scene changes, then adjust the highlights or lift shadow detail.
- **Video Analyzer** shows where highlights clip and how much detail remains near black. Compare the editable profile with up to two references.
- **Picture profiles** store luminance, colour and calibration adjustments. Assign a profile to a circuit or choose different profiles by mastering peak.

<p align="center">
  <img src="docs/cb1/images/r3/studio-picture.webp" width="100%" alt="CB1 Studio in Ink with a dynamic tone curve, a film preview and Video Analyzer open.">
  <br>
  <sub>Video Analyzer compares input and output levels alongside the picture. The histogram, waveform and chromaticity plot help locate clipping and colour changes.</sub>
</p>

<a id="omniphony"></a>

### Audio · Omniphony for headphones and speakers

If your receiver already handles the soundtrack, you can keep Kodi passthrough. Choose **[Omniphony](https://github.com/mgth/Omniphony)** to render supported soundtracks on the PC, including Dolby TrueHD Atmos, Dolby Digital Plus Atmos and DTS:X.

- **Headphones** render the spatial mix as binaural stereo. Follow active sound objects in the 3D scene as they move around you.
- **Speakers** render the mix as multichannel PCM for a 5.1 or 7.1 layout. Check individual channel levels while the film plays.
- **Room correction** uses a measurement microphone to capture each speaker’s response. Inspect the frequency response and decay, then review the proposed correction before applying it.

Try **Quick Switch → Omniphony** for the current film. Choose **Use this audio renderer by default** to keep it for future playback. Audio settings are independent of picture profiles.

<p align="center">
  <img src="docs/cb1/images/r3/omniphony-scene-ink.jpg" width="48%" alt="CB1 Studio in the Ink theme showing ten active audio objects, their coloured trails around the listener and 5.1 speaker levels.">
  <img src="docs/cb1/images/r3/omniphony-room-ink.jpg" width="48%" alt="Omniphony Room correction in CB1 Studio showing the 3D decay plot for the front left speaker from 20 to 300 Hz.">
  <br>
  <sub>Omniphony in CB1 Studio · 3D scene and speaker levels (left) · Room correction and 3D decay (right)</sub>
</p>

## Getting started

1. **Check your HDMI connection.** Use the GPU’s native HDMI output and check the [hardware guide](docs/cb1/HARDWARE.md) for your GPU, receiver and display.
2. **Install a published build.** Download the `.img.gz` file from [Releases](https://github.com/CroqueMr/libreelec-CB1/releases), write it to a USB drive and boot from it. Back up the destination drive before installation. Check the release notes to see which features your build includes.
3. **Add your library.** In Kodi, open **Videos → Files → Add videos…** and select a folder or network share. Add films and TV shows as separate sources so Kodi can identify them correctly.

Already running CB1? Check **Settings → LibreELEC → Updates** or read the [update guide](docs/cb1/SOFTWARE-UPDATE.md).

## Recommended hardware

- **Recommended minimum for native playback up to 4K60 and conversions below 30 fps** — AMD Ryzen 5 **3500U**, Intel **N100**, or better. Includes full FEL in TV-led Dolby Vision Master Reference
- **More headroom for LLDV Reference (up to 30 fps) and demanding high-frame-rate conversions** — AMD Ryzen 3 **7330U**, Intel Core **i3-1315U**, or faster graphics.

Native playback and converted playback have different GPU costs. 4K60 SDR conversion may exceed the N100’s headroom, particularly with the playback controls open. Native LLDV is limited to source rates up to 30 fps.

[Performance guide](docs/cb1/PERFORMANCE-GUIDE.md#hardware-reference-points) · [Full hardware list](docs/cb1/HARDWARE.md)

## Native HDMI compatibility

Use a native HDMI output wired to the GPU. Check the [driver coverage table](docs/cb1/DRIVER-COVERAGE.md) before choosing a system, especially if you plan to use a DisplayPort or USB-C adapter.

<details>
<summary>GPU families and community builds for other platforms</summary>

- **Intel** — Integrated graphics on mobile and desktop Core 8th Gen or newer, selected 7th Gen Kaby Lake systems, Core Ultra Series 1/2, and N-series including N100/N150. Dedicated GPUs include Arc A/B and Iris Xe MAX.
- **AMD** — Ryzen APUs with Radeon graphics, including mobile 2000–6000, 7030/7035/7040/8040 and Ryzen AI 300, plus desktop 2000G/3000G/4000G/5000G/8000G. Dedicated GPUs include Radeon RX 5000/6000/7000 and Vega M. RX 550 support is experimental. RX 9000 awaits physical HDMI validation.
- **NVIDIA** — Experimental support for GeForce GTX 10/16 and RTX 20/30/40/50. Physical validation remains incomplete.

### Dolby Vision on other platforms

These community projects are separate from the main x86-64 image.

- **Raspberry Pi 5** — TV-led Dolby Vision with output matching CB1 Master Reference at the same settings. [dangerouslaser's dedicated build](https://github.com/dangerouslaser/libreelec-rpi-dv)
- **Intel NUC 11 (CM11EBV58W)** — Parade PS185 DP-to-HDMI PCON, with TV-led Dolby Vision, HDR10 and HBR audio via [Snuffpig's dedicated fork](https://github.com/Snuffpig/libreelec-CB1-intel-pcon).
- **macOS on Apple silicon** — [Suisui by Jinbei Studio](https://github.com/JinbeiStudio/jinbeistudio-suisui#install) brings CB1 Master Reference to mpv for TV-led Dolby Vision over HDMI, including Profile 7 FEL.

</details>

## CB1 NScale

[CB1 NScale](https://github.com/CroqueMr/CB1-NScale) reconstructs fine detail when scaling video to a higher resolution. **NScale Fast** is designed for lower-power GPUs. Both work independently of the playback circuit and leave native-resolution video at its original size.

[![1917 at the same crop, with the 480p source on the left and CB1 NScale 4K output on the right](docs/cb1/images/r3/nscale-1917-ink.png)](docs/cb1/images/r3/nscale-1917-ink.png)

[Compare the images interactively](https://croquemr.github.io/CB1-NScale-Comparison/) · [Performance and settings](docs/cb1/PERFORMANCE-GUIDE.md#cb1-nscale-and-nscale-fast)

## Add-ons

- **[CB1 PlayerProcessInfo](https://github.com/frodo19/service-cb1-ppi)** by frodo19 — Customize the Player Information panel's colours, text styling and transparency.

## Found a bug or have a feature suggestion?

Ask questions, share your setup or compare playback results in the **[LibreELEC × CB1 forum thread](https://forum.libreelec.tv/thread/30362-x86-64-libreelec-x-cb1-builds-dolby-vision-fel-hdr10-and-full-3d/)**. See [Contributing](.github/CONTRIBUTING.md) for reporting guidelines.

[Report a bug](https://github.com/CroqueMr/libreelec-CB1/issues/new/choose) with your build version, GPU, HDMI connections, source format and steps to reproduce it. Include the active circuit shown in Player Info and a [debug log](docs/cb1/DIAGNOSTICS.md).

For new features, [send your suggestion privately](https://docs.google.com/forms/d/e/1FAIpQLSfCZxNrMoGxVIr-opLA5n26QcMsr47SdQeT1zauwZ8nZCksEA/viewform). Tell me what you’re trying to do and what’s missing today. An email address is required so we can reply and keep you informed about your suggestion.

## Documentation

[Source changes by repository](docs/cb1/SOURCES.md) · [Component versions](docs/cb1/VERSIONS.md) · [Processing and metadata](docs/cb1/PROCESSING.md) · [Algorithms](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md) · [Blu-ray menus and subtitles](docs/cb1/PLAYBACK.md#bitmap-subtitles-and-blu-ray-menus) · [AMD HDMI 3D](docs/cb1/3D.md) · [Audio](docs/cb1/AUDIO-INFORMATION.md) · [Full documentation index](docs/cb1/README.md) · [Licensing](docs/cb1/LICENSING.md) · [Credits](docs/cb1/CREDITS.md)

LibreELEC × CB1 is a community build based on [LibreELEC](https://libreelec.tv/) and [Kodi](https://kodi.tv/). It is independent of Dolby, Intel, AMD and NVIDIA.

<p align="center">
  <a href="https://opencollective.com/libreelec/donate">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/cb1/images/donate-libreelec.png">
      <img src="docs/cb1/images/donate-libreelec-light.png" alt="Donate to LibreELEC via Open Collective" width="278">
    </picture>
  </a>
</p>
