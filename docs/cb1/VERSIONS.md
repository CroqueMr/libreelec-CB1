# Versions and source repositories

This table describes the R3.1.0 build. The native LibreELEC package recipes pin the build sources, including the source used for CB1 engine 2.6.

| Component | Version / source |
| --- | --- |
| R3.1.0 build | CB1-R3.1.0 |
| LibreELEC | [13 Beta 1 (12.95.1)](https://github.com/LibreELEC/LibreELEC.tv/tree/3a98afddff5b38120e34487da8851558425b06cf) |
| Kodi | 22.0 RC2 with the pinned source revision in [cb1-versions.json](../../config/cb1-versions.json) |
| CB1 engine | 2.6 from the [pinned engine source](https://github.com/CroqueMr/CB1/tree/4e73cc3ac6a83e13f1fbdb1f80baecb3eddf7b22) |
| Omniphony | [0.8.0](https://github.com/CroqueMr/Omniphony/tree/dfc4c5f540fc4cbeb4977c7e56ca8e1b3f8d8a33) |
| Abyss | [Classic 1.0.1 + R3.1 series view](https://github.com/CroqueMr/CB1-Abyss-Skin/tree/a377da1eff19835a9d0f9246e9b4cfbe62c57eae) with the native CB1 layer |
| Linux | [7.4](https://github.com/torvalds/linux/tree/v7.4) with CB1 display-driver changes |
| LibreELEC Settings | [CB1 updater fork](https://github.com/CroqueMr/service.libreelec.settings/tree/043ef806b66d17ad67330d2cff5aae8a2e2cc854) in signed builds. Ordinary builds use LibreELEC Settings upstream. |
| FFmpeg | [9.0.2](https://github.com/CroqueMr/FFmpeg/tree/3140eb58c2045a6b650bd7f3da9bc2d93c9eef00) |
| libplacebo | [7.387.0](https://github.com/CroqueMr/libplacebo/tree/1b092c09be53c563178856002e2bdc1b5f259100) |
| libbluray | [1.5.2](https://github.com/CroqueMr/libbluray-cb1/tree/167575b82af6cac92a02514cde0314cca6314d52) |
| Mesa | 26.3.0 |
| Intel Media Driver | 26.3.5 |
| libva | 2.24.1 |
| NVIDIA, Turing and newer | R620 620.73.04 |
| NVIDIA, Pascal | R580 580.196.07; automatically selected in the same image |
| NVIDIA EGL-GBM | 1.1.4 (library ABI 1.1.3) |
| CB1 NScale | Separately licensed runtime bundle in the official distribution image; excluded from public source builds |

Dolby Vision LLDV Reference and HDR10 LLDV Reference both use circuit version 2.0.
CB1 circuit versions are defined in the pinned engine and shown in Player Information. [Current circuit identifiers](https://github.com/CroqueMr/CB1/blob/4e73cc3ac6a83e13f1fbdb1f80baecb3eddf7b22/docs/CIRCUITS.md).

[Integration history and source checks](SOURCES.md) trace the changes to the source forks.

Exact version and revision metadata is in [cb1-versions.json](../../config/cb1-versions.json), with integration/staging receipts in [cb1-source-lock.json](../../config/cb1-source-lock.json). The native package recipes are the authority for the archives and hashes actually selected by the build. [Build instructions](BUILD.md).

The x86-64 release files are named `LibreELEC-x86_64-13.0-CB1-R3.1.0.img.gz` and `LibreELEC-x86_64-13.0-CB1-R3.1.0.tar`. Internal platform identity remains `Generic.x86_64` for updates. Builder: `CroqueMr`.

AMD HDMI 3D changes are part of the matched Linux/Kodi sources, not a separate CB1 circuit. [3D support](3D.md).
