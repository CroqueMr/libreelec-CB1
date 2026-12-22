# Interface screenshots

## R2.3.0

[Player Info and Video Analyzer](../RELEASE-R2.3.0.md) use the new Kodi and
Studio layouts. The Studio profile, the example HDMI fallback and the
changing luminance history are illustrations. Player Info with Master
Reference and the other scopes use playback captures from the 7430U.
The presentation data is confined to the documentation.

## Player Information and Quick Switch

Player Information was captured on the AMD Ryzen 5 7430U with 4K Dolby Vision
Profile 7 FEL at 23.976 fps. The R1.3.0 Quick Switch illustration preserves
the existing *1917* background. It combines the captured R1.3.0 Circuits tab
with the exact circuit labels and Master Reference selected. Availability
indicators and the information footer are omitted for documentation. This
is an interface montage, not a live playback capture or a statement of
hardware capabilities or image fidelity.

| Image | Panel |
| --- | --- |
| [Player Information](player-information-amd-1917-bright.png) | Master Reference active with Full FEL and TV-led output. The image was brightened slightly, the seek bar was removed, and the Drop / Skip counter was retouched to show 0 / 0 for illustration. [Original capture](player-information-amd-1917.png) |
| [Quick Switch](quick-switch-r130-1917.png) | R1.3.0 Circuits tab with Master Reference selected, composited over the established background. |

## Earlier captures

| Image | Source |
| --- | --- |
| [Previous Quick Switch](quick-switch-intel-1917-balanced.png) | Historical Intel capture; availability labels were removed for documentation. |
| [Playback settings](playback-settings-4modes-r2.png) | Intel N100 running 4Modes-r2. |
| [Compact Quick Switch](quick-switch-compact-pr165.png) | Compact layout from [PR #165](https://github.com/CroqueMr/libreelec-x86-DV/pull/165). |
| [Blu-ray BD-J menu](bluray-bdj-menu.jpg) | Back to the Future menu from the Blu-ray ISO test campaign. |

Native captures illustrate the interface, not HDR/Dolby Vision image fidelity or
sustained performance. The two **RC3 sRGB previews** below were
captured on an Intel N100 running the published RC3 image. Their BT.2020/PQ
captures are converted for SDR browsers without replacing labels or changing
playback processing.

| File | Content |
| --- | --- |
| `player-information-rc3.png` | Player information with Dolby Vision Master Reference, CB1 0.5, CM2.9/CM4 status and separate audio source/actual Kodi output |
| `quick-switch-rc3.png` | Quick Switch with the source-compatible RC3 playback choices |

## Archived captures

These retain their original labels and build version. They do not describe the
current playback menu.

| File | Content |
| --- | --- |
| `quick-switch-rc2-sdr.png` | RC2 Quick Switch on Avatar; 1920x1080 sRGB preview |
| `player-information-rc2-sdr.png` | RC2 Player information; 1920x1080 sRGB preview |
| `player-information-rc2.png` | RC2 native 3840x2160 capture; Avatar Profile8 in Master Reference, Dolby Digital Plus Atmos source decoded to stereo PCM |
| `rc1-quick-rendering-menu.png` | RC1; Avatar; compact automatic-height panel with all seven Dolby Vision source choices |
| `beta4-quick-rendering-menu.png` | Avatar; six rendering choices, Master Reference active |
| `quick-display-hdr10.png` | HDR10 source; AI Reference, Adaptive AI and native HDR10 |
| `beta4-player-information-master-reference.png` | Avatar Profile 8 in Master Reference, with its AC3 audio track |
| `player-information-standard.png` | Historical Profile 8 capture in Standard, now named Reference |

Screenshot readback does not change playback processing.
No labels or processing values were altered in these images.
