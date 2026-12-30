# LibreELEC × CB1 credits

[Project home](../../README.md) · [Licensing](LICENSING.md)

## Projects and creators

- [LibreELEC](https://libreelec.tv/) provides the operating system and [Kodi](https://kodi.tv/) provides the media player.
- [CB1](https://github.com/CroqueMr/CB1) handles video processing. [CB1 NScale](https://github.com/CroqueMr/CB1-NScale) provides video upscaling.
- [Mathieu Grenet](https://github.com/mgth) created [Omniphony](https://github.com/mgth/Omniphony), the spatial audio engine and calibration tools used for headphone rendering, speaker playback and room correction.
- [DMDreview](https://www.youtube.com/watch?v=-9wbVaEgMX8) measured Dolby Vision output accuracy on LibreELEC × CB1 R1.0.0 Beta5.

## CB1 Abyss

The CB1 Abyss skin draws inspiration from [Abyss for Jellyfin](https://github.com/AumGupta/abyss-jellyfin) by Om Gupta and builds on Estuary by phil65 and Team Kodi, with contributions by Ichabod Fletchman.

## Playback and audio

- Neutral CM4 blocks, PQ formulas, and Dolby Vision tooling and references from [quietvoid’s dovi_tool](https://github.com/quietvoid/dovi_tool).
- Bitmap subtitle controls, CM2.9-to-CM4 selection rules, and read-only Atmos program and EMDF parsing from [avdvplus](https://github.com/avdvplus/xbmc). [Audio provenance](AUDIO-INFORMATION.md)
- Blu-ray and UHD Blu-ray menu navigation and BD-J fixes adapted from [SamuriHL's CoreELEC work](https://github.com/SamuriHL/CoreELEC).
- Blu-ray 3D and stereo-output work by [CinemaOne](https://github.com/cinema-ONE) and [popcornmix](https://github.com/popcornmix).
- Passthrough Dialnorm controls adapted from [CoreELEC p3i work by pannal](https://github.com/CroqueMr/libreelec-CB1/pull/155).

## Rendering and hardware

- Global rendering-engine optimizations by [dangerouslaser](https://github.com/dangerouslaser).
- NVIDIA GeForce GTX 10-series (Pascal) support includes work adapted from [LibreELEC Hades by hadesdevls](https://github.com/hadesdevls/LibreELEC-Hades).
- [hadesdevls](https://github.com/hadesdevls): HDR10+ distribution estimator and semantic scene comparison, adapted under the author's additional GPL-2.0-or-later offer.
- ashlar contributed the idea and part of the code for shader-based CNN upscaling.
- [Snuffpig](https://github.com/Snuffpig) diagnosed and proposed the fix for deferred Dolby Vision mode switches ([#297](https://github.com/CroqueMr/libreelec-CB1/pull/297)) and contributed GPU telemetry and scaling diagnostics.
- [sunlollyking](https://github.com/sunlollyking) contributed the desktop OpenGL integration.

## Interface and development

- The three-column Player Information redesign and bug fixing by [CorentinB](https://github.com/CroqueMr/libreelec-CB1/pull/92).
- Development assistance from OpenAI ChatGPT, GPT-6 Astra, GPT-6.1 Sol and Codex.

**Thank you to everyone who tests the builds, reports issues, shares logs and samples, and retests fixes. Your feedback helps improve each release.**
