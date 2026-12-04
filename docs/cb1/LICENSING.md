# Licensing and credits

Licenses apply to individual components, not uniformly to the entire image.
The combined modified Kodi executable requires **GPL-3.0-only** in the current
build. Existing upstream files retain their own notices.

| Part | Current terms |
| --- | --- |
| Original project rendering, Adaptive, creative trims and player adapters | GPL-2.0-or-later where granted; third-party notices retained |
| Replacement metadata serialization, cache, transport and composition helpers | GPL-2.0-or-later; provenance in the engine migration record |
| HDR10 AI analysis and inference adapter | GPL-2.0-or-later; FFmpeg-derived filter remains LGPL-2.1-or-later |
| Modified libplacebo additions | Per-file GPL-2.0-or-later/LGPL-2.1-or-later terms; upstream notices retained |
| FFmpeg libraries in this build | GPL-3.0-or-later, with `--enable-gpl --enable-version3` |
| Modified Kodi executable in this build | GPL-3.0-only under the selected combined-build conditions; compatible project adapters do not change that |
| Intel/AMD display-driver and HDMI 3D changes | Existing MIT/GPL-2.0-compatible file notices; Linux remains GPL-2.0-only |
| LightGBM library | MIT |
| L1/L3 model assets | GPL-2.0-or-later, owner's additional grant dated 2026-10-22 |
| CB1 NScale runtime and model assets | Separately licensed bundle in the official distribution image; not part of the public source tree |
| NVIDIA open kernel modules | MIT OR GPL-2.0-only |
| NVIDIA userspace/firmware | NVIDIA redistribution terms, not GPL |
| Original project tooling/documentation and other dependencies | MIT where declared; otherwise their retained upstream/file terms |

The GPLv2 migration covers the project's additions and replacements, not the
complete image. FFmpeg retains `--enable-gpl --enable-version3` and the selected
Kodi build retains its GPLv3 conditions. An API or shared-library boundary does
not remove those requirements. [Engine license details](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/LICENSING.md).

Source archives provide release sources, patches, the L1/L3 metadata model
and build material. Keep source and vendor inputs available alongside the
binaries, with notices and license texts. The L1/L3 model lock records the
owner's additional grant and `redistribution_cleared: true`; weights and
normalization are unchanged. The CB1 NScale runtime is distinct from the L1/L3
metadata model and is distributed separately under its own terms. The public
source tree includes only the generic optional upscaler interface.
No proprietary Dolby SDK is used. This license inventory is not patent clearance.

Published Beta5's historical inventory is retained in the
[license map](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/LICENSE-MAP.md). The current replacements and grants
are documented in the [migration record](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/GPL2-MIGRATION.md).
Offline comparisons do not certify hardware or establish patent clearance.

The 2026-10-28 HDR transport additions do not import, copy, translate or adapt
Hades code. They use the pre-existing candidate and original Linux/NVIDIA
interfaces under compatible per-file terms. Existing Hades attribution below
refers to earlier integration and is retained. No new GPLv3 dependency is added;
this does not change the combined-image licensing stated above.

## Credits

- Neutral CM4 blocks, PQ formulas, and Dolby Vision tooling and references from [quietvoid’s dovi_tool](https://github.com/quietvoid/dovi_tool).
- Bitmap subtitle controls, CM2.9-to-CM4 selection rules, and read-only Atmos program and EMDF parsing from [avdvplus](https://github.com/avdvplus/xbmc). [Audio provenance](AUDIO-INFORMATION.md)
- Blu-ray and UHD Blu-ray menu navigation and BD-J fixes adapted from [SamuriHL's CoreELEC work](https://github.com/SamuriHL/CoreELEC).
- Blu-ray 3D and stereo-output work by [CinemaOne](https://github.com/cinema-ONE) and [popcornmix](https://github.com/popcornmix).
- Global rendering-engine optimizations by [dangerouslaser](https://github.com/dangerouslaser).
- The three-column Player Information redesign and bug fixing by [CorentinB](https://github.com/CroqueMr/libreelec-CB1/pull/92).
- NVIDIA GeForce GTX 10-series (Pascal) support includes work adapted from [LibreELEC Hades by hadesdevls](https://github.com/hadesdevls/LibreELEC-Hades).
- [hadesdevls](https://github.com/hadesdevls): HDR10+ distribution estimator and semantic scene comparison, adapted under the author's additional GPL-2.0-or-later offer.
- Passthrough Dialnorm controls adapted from [CoreELEC p3i work by pannal](https://github.com/CroqueMr/libreelec-CB1/pull/155).
- Development assistance from OpenAI ChatGPT, GPT-6 Astra, GPT-6.1 Sol and Codex.
- ashlar contributed the idea and part of the code for shader-based CNN upscaling.
- [Snuffpig](https://github.com/Snuffpig) diagnosed and proposed the fix for deferred Dolby Vision mode switches ([#297](https://github.com/CroqueMr/libreelec-CB1/pull/297)) and contributed GPU telemetry and scaling diagnostics.
- [sunlollyking](https://github.com/sunlollyking) contributed the desktop OpenGL integration.
- **Thank you to everyone who tests the builds, reports issues, shares logs and samples, and retests fixes. Your feedback helps improve each release.**

Original source attribution is retained. No certification or affiliation with
Dolby, LibreELEC, Kodi, Intel, AMD or NVIDIA is claimed.
