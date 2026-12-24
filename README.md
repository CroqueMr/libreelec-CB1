<p>
  <img src="docs/cb1/images/libreelec-cb1-studio-header.png" alt="LibreELEC × CB1. Precision video player for Kodi, with Dolby Vision Master Reference, CB1 Studio and CB1 NScale." width="100%">
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/cb1/images/cb1-preview-version-dark.svg">
  <img src="docs/cb1/images/cb1-preview-version-light.svg" alt="CB1-R2.3.1 · CB1 2.5" width="100%">
</picture>

## Exceptional picture quality, made simple.

LibreELEC × CB1 is a dedicated Linux-based operating system for x86-64 PCs that turns your hardware into a powerful home cinema player, bringing Dolby Vision, HDR10+, full Blu-ray menus and advanced video processing to the familiar Kodi experience.

Enjoy your movies with great picture quality right out of the box. For those who want to go further, CB1 Studio gives you fine control over tone mapping, colour, upscaling and much more.

### What you get out of the box

- **Full Dolby Vision support.** On compatible hardware, CB1 reconstructs the Full Enhancement Layer (FEL) on UHD Blu-ray titles that include it.
- **Native HDR10+ playback.** CB1 sends the movie’s original dynamic metadata to compatible TVs and projectors so they can adjust brightness scene by scene.
- **HDR10, HLG and SDR.** Play these formats natively or use CB1’s conversion options to suit your display.
- **Full Blu-ray menus.** Browse chapters, extras, audio tracks and subtitles using the original HDMV and BD-J menus on Blu-ray and UHD Blu-ray ISOs.
- **Blu-ray 3D over HDMI.** Watch 3D movies with MVC frame packing on compatible systems, or use side-by-side and top-and-bottom formats.
- **[CB1 NScale](#cb1-nscale).** Upscale lower-resolution videos with a neural network that preserves film grain and fine detail. Choose NScale Fast for lower-power GPUs.
- **[Quick Switch and Player Information](#player-information-and-quick-switch).** Switch playback modes and upscalers during a movie and check the HDMI signal. You can also set upscaling rules by resolution, frame rate or folder.

### For home cinema enthusiasts

LibreELEC × CB1 comes with a **built-in video processor**. Use **[CB1 Studio](#cb1-studio)** in your browser to fine-tune the picture for your TV or projector.

- **Dolby Vision playback.** Choose Master Reference for TV-led playback or LLDV for player-led output on compatible displays. CB1 supports CMv4.0 metadata and full enhancement layer (FEL) reconstruction on UHD Blu-ray remuxes. [See DMDreview’s grayscale comparison](#dolby-vision-output-accuracy)
- **Dolby Vision on HDR10 displays.** Retain full FEL reconstruction and tailor HDR10 output to your display’s peak brightness, black level and colour gamut.
- **HDR10+ dynamic metadata.** Play HDR10+ natively, convert Dolby Vision to HDR10+ or use HDR10+ scene data for Dolby Vision output.
- **Optional SDR expansion.** Keep native SDR by default, or use the GPU to expand it to 1,000-nit HDR10 or 600-nit TV-led Dolby Vision.
- **[Dolby Vision Profile 20 in 2D](docs/cb1/3D.md#dolby-vision-profile-20).** Play a single view through TV-led Dolby Vision or LLDV with compatible source metadata and an eligible display.
- **Dynamic tone mapping.** Libplacebo Compression and CB1 Compression adjust highlights as scene brightness changes on compatible playback profiles. [Tune the curve in CB1 Studio](#cb1-studio)
- **Picture profiles and calibration.** Create and compare profiles, adjust colour and set reference white and black levels in CB1 Studio. Use Live Edit to see changes as you watch.

<p align="center">
  <a href="https://github.com/CroqueMr/libreelec-CB1/releases">Downloads and release notes</a> ·
  <a href="docs/cb1/SOFTWARE-UPDATE.md">Software updates</a> ·
  <a href="#native-hdmi-compatibility">HDMI compatibility</a> ·
  <a href="#recommended-hardware">Recommended hardware</a> ·
  <a href="#dolby-vision-output-accuracy">Output accuracy</a> ·
  <a href="#cb1-nscale">CB1 NScale</a> ·
  <a href="#cb1-studio">CB1 Studio</a> ·
  <a href="#add-ons">Add-ons</a> ·
  <a href="#whats-next">What's next?</a> ·
  <a href="#found-a-bug-or-have-a-feature-suggestion">Report a bug or suggest a feature</a>
</p>

## Dolby Vision output accuracy

DMDreview tested Dolby Vision Master Reference on LibreELEC R1.0.0 Beta5 against the AM6B+ and Dune using the same synthetic grayscale pattern. The chart shows how often the output differs from the reference in intensity and the two chroma components, and how large those differences are in 12-bit code values.

<a href="https://www.youtube.com/watch?v=-9wbVaEgMX8">
  <img src="docs/cb1/images/dolby-vision-grayscale-comparison-studio.svg" alt="Independent grayscale comparison of Dolby Vision Master Reference, AM6B+ and Dune" width="100%">
</a>

[Watch DMDreview’s analysis](https://www.youtube.com/watch?v=-9wbVaEgMX8)

## Player Information and Quick Switch

### Player Information

[![Player Information showing Dolby Vision Master Reference, full FEL and TV-led output on the Ryzen 5 7430U](docs/cb1/images/r2.3.0/player-info.png)](docs/cb1/images/r2.3.0/player-info.png)

Press **O** during playback to check the source, processing and HDMI output.

### Quick Switch

[![Quick Switch with the Circuits tab open and Dolby Vision Master Reference selected](docs/cb1/images/r2.3.0/quick-switch.jpg)](docs/cb1/images/r2.3.0/quick-switch.jpg)

*Use **Left** and **Right** to switch between circuits, profiles and upscalers. The Profiles tab appears when processing profiles are enabled. [Playback controls](docs/cb1/PLAYBACK.md#playback-panels).*

### Video Analyzer

[![Video Analyzer overview during 1917 with histogram, luminance, waveform and chromaticity](docs/cb1/images/r2.3.0/overview.jpg)](docs/cb1/images/r2.3.0/overview.jpg)

Press **OK** in Player Information to open Video Analyzer. Switch views with **Left** and **Right**. [See all five views](docs/cb1/RELEASE-R2.3.0.md#video-analyzer-in-kodi).

*The luminance history illustrates a simulated scene change.*

## Dolby Vision

Common sources include **Profile 5**, **Profile 7 MEL/FEL**, **Profile 8.1/8.2/8.4**, and **Profile 10**. Circuit availability also depends on the exact source and output. [Playback settings](docs/cb1/PLAYBACK.md) · [Circuit versions](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/CIRCUITS.md)

| Circuit | Output | What it does |
| --- | --- | --- |
| [Dolby Vision : Master Reference](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/MASTER-REFERENCE.md) | Dolby Vision, TV-led | State-of-the-art Dolby Vision output with uncompromised precision. |
| [Dolby Vision : Reference](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md#dolby-vision-reference) | Dolby Vision, TV-led | Optimized Dolby Vision output with imperceptible quality loss, significantly reducing GPU load. |
| [Dolby Vision : Adaptive HDR Mapping](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md#authored-dolby-vision-adaptive-hdr-mapping) | Dolby Vision, TV-led | Uses the configured display profile and scene metadata to expand selected highlights and midtones. |
| [Dolby Vision : LLDV Reference](docs/cb1/LLDV.md#native-low-latency-dolby-vision) | Dolby Vision, player-led | Maps to the display target read from its Dolby Vision EDID. |
| [HDR10 : Rendering](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md#dolby-vision-to-hdr10-rendering) | HDR10 | Uses source mastering information and scene guidance. |
| [HDR10 : LLDV Reference conversion](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md#dolby-vision-to-lldv-reference--hdr10-output) | HDR10 | Maps to a manually configured HDR10 target with compatible creative guidance. |
| [HDR10+ : Conversion](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/HDR10PLUS.md#metadata-conversion) | HDR10+ | Reconstructs the image and generates frame-owned dynamic metadata for an HDR10+ display. |
| [SDR : Conversion](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/SDR-HLG.md#sdr-values-and-presentation) | SDR, BT.709 by default | Reconstructs Dolby Vision and maps it to the selected SDR target. |
| [Kodi : Default](docs/cb1/NATIVE-PLAYBACK.md#dolby-vision) | Kodi-selected | Uses Kodi’s original playback and fallback behavior. |

**Reference vs Master Reference.** Both reconstruct applicable FEL and send the Dolby Vision metadata to the TV for TV-led display mapping. Reference substantially reduces GPU work, with small image differences intended to be imperceptible in normal viewing. Master Reference preserves the highest reconstruction precision with exact source-domain arithmetic and dedicated FEL filters on admitted sources. [Processing and metadata](docs/cb1/PROCESSING.md#reference-and-master-reference) · [Matched image crops and GPU measurements](docs/reports/master-reference-vs-standard-2026-10-21.md)

## HDR10+

| Circuit | Output | What it does |
| --- | --- | --- |
| [HDR10+ : Native](docs/cb1/NATIVE-PLAYBACK.md#hdr10-native) | HDR10+ | Preserves the decoded picture and authored dynamic metadata on a compatible HDMI chain. |
| [Dolby Vision : Rendering](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/HDR10PLUS.md#hdr10-to-dolby-vision) | Dolby Vision, TV-led | Preserves the source picture and uses HDR10+ scene statistics to generate Dolby Vision metadata. |
| [SDR : Conversion](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/SDR-HLG.md#sdr-values-and-presentation) | SDR, BT.709 by default | Maps the picture to the independent SDR target using available scene statistics. |
| [Kodi : Default](docs/cb1/NATIVE-PLAYBACK.md#hdr10-kodi-default) | HDR10 | Uses the ordinary Kodi HDR path. Select **HDR10+ : Native** to send the source dynamic metadata. |

## HDR10 and HLG

| Source | Circuit | Output | What it does |
| --- | --- | --- | --- |
| HDR10 | [HDR10 : Native](docs/cb1/NATIVE-PLAYBACK.md#hdr10) | HDR10 | Keeps native HDR10 playback on a compatible display. |
| HDR10 | [Dolby Vision : Rendering](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md#reference-output) | Dolby Vision, TV-led | Derives Dolby Vision scene metadata through image analysis and a LightGBM model. |
| HDR10 | [Dolby Vision : Adaptive HDR Mapping](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md#adaptive-hdr-mapping-output) | Dolby Vision, TV-led | Combines generated scene metadata with highlight expansion for the configured display. |
| HDR10 | [SDR : Conversion](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/SDR-HLG.md#sdr-values-and-presentation) | SDR, BT.709 by default | Maps the original PQ picture to the selected SDR target. |
| HLG | [HLG : Native](docs/cb1/NATIVE-PLAYBACK.md#hlg) | HLG | Keeps the original HLG signal on a compatible display. |
| HLG | [Dolby Vision : Rendering](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/SDR-HLG.md#plain-hlg-to-dv-reference) | Dolby Vision, TV-led | Normalizes HLG to the BT.2100 reference display before scene analysis and Dolby Vision output. |
| HLG | [SDR : Conversion](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/SDR-HLG.md#plain-hlg-to-sdr) | SDR | Maps the original HLG picture to the selected SDR target. |

## SDR

| Circuit | Output | What it does |
| --- | --- | --- |
| [SDR : Native](docs/cb1/NATIVE-PLAYBACK.md#sdr) | SDR | Default. Plays the original SDR source through Kodi, with BT.709 or supported BT.2020 output. |
| [HDR10 : Rendering](docs/cb1/PLAYBACK.md#sdr-default-playback) | HDR10 | Expands eligible SDR content in the CB1 GPU engine using a fixed 1,000-nit output target. |
| [Dolby Vision : Rendering](docs/cb1/PLAYBACK.md#sdr-default-playback) | Dolby Vision, TV-led | Expands eligible SDR content using a fixed 600-nit target and generated L1 metadata and neutral L3. |

Video upscaling is selected by source resolution, not dynamic range. Native SDR is the default; the two new circuits require compatible output and sufficient GPU headroom.

## CB1 NScale

CB1 NScale is a neural video upscaler trained from scratch to reconstruct UHD detail while preserving the original grain, textures and natural edges, rather than artificially sharpening the picture. It adapts the scaling pipeline to the enlargement ratio.

- **CB1 NScale** — prioritizes reconstruction fidelity.
- **CB1 NScale Fast** — optimized for low-power GPUs and the default for new profiles in the official R1.4.0 image.

Both work independently of the selected SDR, HDR, HLG or Dolby Vision circuit. No upscaling is applied at native output resolution. The separately licensed NScale bundle is included in the release image, not the public source tree.

[![1917 — 480p source and CB1 NScale 4K output, shown at the same crop](https://raw.githubusercontent.com/CroqueMr/CB1-NScale/9a8904a6e84a26f80559425485111af62c0df38d/examples/1917/480p-detail.png)](https://raw.githubusercontent.com/CroqueMr/CB1-NScale/9a8904a6e84a26f80559425485111af62c0df38d/examples/1917/480p-detail.png)

[CB1 NScale repository](https://github.com/CroqueMr/CB1-NScale) · [Interactive image comparison and GPU/CPU measurements](https://croquemr.github.io/CB1-NScale-Comparison/) · [Performance and settings](docs/cb1/PERFORMANCE-GUIDE.md#cb1-nscale-and-nscale-fast)

## Native HDMI compatibility

Use a native HDMI port wired to the GPU (recommended 2.0 and above). DisplayPort and USB-C to HDMI converters are outside this support list.

- **Intel** — Integrated graphics on mobile and desktop Core 8th Gen or newer, selected 7th Gen Kaby Lake systems, Core Ultra Series 1/2, and N-series including N100/N150. Dedicated GPUs include Arc A/B and Iris Xe MAX.
- **AMD** — Ryzen APUs with Radeon graphics: mobile 2000–6000, 7030/7035/7040/8040 and Ryzen AI 300, plus desktop 2000G/3000G/4000G/5000G/8000G. Dedicated GPUs include Radeon RX 5000/6000/7000 and Vega M. RX 550 support is experimental. RX 9000 awaits physical HDMI validation.
- **NVIDIA** (experimental compatibility; not recommended) — Dedicated GeForce GTX 10/16 and RTX 20/30/40/50. The x86-64 image automatically selects the matching R580 or R620 stack; physical validation remains incomplete.

[Full hardware list](docs/cb1/HARDWARE.md) · [HDMI output support by format](docs/cb1/DRIVER-COVERAGE.md)

### Dolby Vision on other platforms

Dedicated community builds, separate from the main x86-64 image:

- **Raspberry Pi 5** — TV-led Dolby Vision with output matching CB1 Master Reference at the same settings. [dangerouslaser's dedicated build](https://github.com/dangerouslaser/libreelec-rpi-dv)
- **Intel NUC 11 (CM11EBV58W)** — Parade PS185 DP-to-HDMI PCON, with TV-led Dolby Vision, HDR10 and HBR audio via [Snuffpig's dedicated fork](https://github.com/Snuffpig/libreelec-CB1-intel-pcon).
- **macOS on Apple silicon** — [Suisui by Jinbei Studio](https://github.com/JinbeiStudio/jinbeistudio-suisui#install) brings CB1 Master Reference to mpv for TV-led Dolby Vision over HDMI, including Profile 7 FEL.

## Recommended hardware

- **Recommended minimum for native playback up to 4K60 and conversions below 30 fps** — AMD Ryzen 5 **3500U**, Intel **N100**, or better. Includes full FEL in TV-led Dolby Vision Master Reference
- **More headroom for LLDV Reference (up to 30 fps) and demanding high-frame-rate conversions** — AMD Ryzen 3 **7330U**, Intel Core **i3-1315U**, or faster graphics.
- **Not currently recommended** — [Intel Tiger Lake integrated graphics](https://github.com/CroqueMr/libreelec-CB1/issues/641) and [NVIDIA GeForce RTX 40 series GPUs](https://github.com/CroqueMr/libreelec-CB1/issues/461) due to unresolved playback compatibility issues on some systems.
  
Native playback and converted playback have different GPU costs. 4K60 SDR conversion may exceed the N100’s headroom, particularly with the playback controls open. Native LLDV is limited to source rates up to 30 fps.

**Future features may be more demanding and will likely require faster hardware.**

Both tiers require native HDMI. [Performance details](docs/cb1/PERFORMANCE-GUIDE.md#hardware-reference-points)

## CB1 Studio

If you want to fine-tune the picture for your TV or projector, use CB1 Studio in your browser to create and compare profiles, adjust tone mapping live, and inspect the playback signal with Video Analyzer.

![Dolby Vision movie → DV to SDR conversion → optional custom tone mapping → SDR output](docs/cb1/images/cb1-studio-circuit-profile.png)

Choose a playback circuit for your source and display. For example, select **DV to SDR conversion** for a Dolby Vision movie on an SDR display. Add an **HDR → SDR** profile if you want to customise the tone mapping. The display still receives SDR.

### Optional Profile

Start from a preset or create your own profile. When you choose a dynamic base curve, the graph updates during playback so you can see how the mapping responds to scene brightness.

- **Tone mapping & Dynamic Tone mapping** — shape the curve with highlight compression, expansion, shadow lift and filters for specific brightness ranges.
- **Luminance** — adjust brightness and contrast, including how near-black detail is rendered.
- **Color** — adjust saturation and color temperature.
- **Calibration & CLF** — set reference white and display black, or import a compatible 1D CLF LUT.

Use **Live Edit** to compare the original and adjusted picture during compatible playback. Save a profile and assign it to a circuit in Studio or Kodi. Choose **None** to use the circuit's built-in processing. [Get started with CB1 Studio](docs/cb1/STUDIO.md)

[![CB1 Studio Live Edit, with the tone mapping curve on the left and the Onscreen view on the right](docs/cb1/images/r2.3.0/studio.png)](docs/cb1/images/r2.3.0/studio.png)

*CB1 Studio with Video Analyzer during Dolby Vision → SDR playback. The profile and luminance history are illustrative.*

## Add-ons

Optional community-maintained tools, installed separately:

- **[CB1 PlayerProcessInfo](https://github.com/frodo19/service-cb1-ppi)** by frodo19 — Customize the Player Information panel's colours, text styling and transparency.

## What's next?

- **Stability and performance** — The priority is a stable, high-performance build across supported hardware, formats and playback circuits.
- **Bug fixes** — Investigate and fix previously unknown bugs reported through [GitHub Issues](https://github.com/CroqueMr/libreelec-CB1/issues).
- **New features** — Add features based on user suggestions.

## Found a bug or have a feature suggestion?

For general questions and build discussion, see [Contributing](.github/CONTRIBUTING.md).

For bugs and performance problems, [open a GitHub issue](https://github.com/CroqueMr/libreelec-CB1/issues/new/choose). I’ll take a look and get back to you as soon as I can.

For new features, [send your suggestion privately](https://docs.google.com/forms/d/e/1FAIpQLSfCZxNrMoGxVIr-opLA5n26QcMsr47SdQeT1zauwZ8nZCksEA/viewform). Tell me what you’re trying to do and what’s missing today. An email address is required so we can reply and keep you informed about your suggestion.

**For a bug report**

1. In Kodi, go to **Settings → System → Logging → Enable debug logging**.
2. Reproduce the problem.
3. Open **Settings → LibreELEC → System → Submit Log**. Choose **Upload latest Kodi log and configs, and view the short URL**. If Kodi crashed, upload the latest crash log from the same menu as well.
4. Paste the short URL shown on screen into your issue. Include the build version, GPU, TV or projector, HDMI chain, source format, selected circuit and steps to reproduce.
5. Turn debug logging off after you share the log.

[More diagnostics](docs/cb1/DIAGNOSTICS.md)

## Documentation

[Source changes by repository](docs/cb1/SOURCES.md) · [Component versions](docs/cb1/VERSIONS.md) · [Processing and metadata](docs/cb1/PROCESSING.md) · [Algorithms](https://github.com/CroqueMr/CB1/blob/3767ed44a3d330e6fdafdf7370ae186d1f2372a8/docs/ALGORITHMS.md) · [Blu-ray menus and subtitles](docs/cb1/PLAYBACK.md#bitmap-subtitles-and-blu-ray-menus) · [AMD HDMI 3D](docs/cb1/3D.md) · [Audio](docs/cb1/AUDIO-INFORMATION.md) · [Full documentation index](docs/cb1/README.md) · [Licensing and credits](docs/cb1/LICENSING.md)

LibreELEC × CB1 is an unofficial community build made possible by the LibreELEC project. It is independent of Dolby, Intel, AMD, and NVIDIA.

<p align="center">
  <a href="https://opencollective.com/libreelec/donate">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/cb1/images/donate-libreelec.png">
      <img src="docs/cb1/images/donate-libreelec-light.png" alt="Donate to LibreELEC via Open Collective" width="278">
    </picture>
  </a>
</p>
