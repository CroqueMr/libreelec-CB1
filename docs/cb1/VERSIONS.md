# Versions and source repositories

This table follows the current main integration. The native LibreELEC package recipes pin the build sources, including the source used for CB1 engine 2.5.

| Component | Version / source |
| --- | --- |
| R2.5.0 build | CB1-R2.5.0 |
| LibreELEC | [13 Beta 1 (12.95.1)](https://github.com/LibreELEC/LibreELEC.tv/tree/3a98afddff5b38120e34487da8851558425b06cf) |
| Kodi | [22.0 RC2](https://github.com/CroqueMr/xbmc/tree/d1827990bf060e6a00fd690663e3b7c52f0f540f) |
| CB1 engine | 2.5 from the [pinned engine source](https://github.com/CroqueMr/CB1/tree/502c38e97898c9e5d01ae2b45ec96cbd5ab52e0b) |
| Linux | [7.4](https://github.com/torvalds/linux/tree/v7.4) with CB1 display-driver changes |
| LibreELEC Settings | [CB1 updater fork](https://github.com/CroqueMr/service.libreelec.settings/tree/043ef806b66d17ad67330d2cff5aae8a2e2cc854) in signed builds. Ordinary builds use LibreELEC Settings upstream. |
| FFmpeg | [9.0.2](https://github.com/CroqueMr/FFmpeg/tree/3140eb58c2045a6b650bd7f3da9bc2d93c9eef00) |
| libplacebo | [7.387.0](https://github.com/CroqueMr/libplacebo/tree/1b092c09be53c563178856002e2bdc1b5f259100) |
| libbluray | [1.5.2](https://github.com/CroqueMr/libbluray-cb1/tree/d43c25352fbf5fe0d36865e3473ed86b55e74b9a) |
| Mesa | 26.3.0 |
| Intel Media Driver | 26.3.5 |
| libva | 2.24.1 |
| NVIDIA, Turing and newer | R620 620.73.04 |
| NVIDIA, Pascal | R580 580.196.07; automatically selected in the same image |
| NVIDIA EGL-GBM | 1.1.4 (library ABI 1.1.3) |
| CB1 NScale | Separately licensed runtime bundle in the official distribution image; excluded from public source builds |

Dolby Vision LLDV Reference and HDR10 LLDV Reference both use circuit version 2.0.
CB1 circuit versions are defined in the pinned engine and shown in Player Information. [Current circuit identifiers](https://github.com/CroqueMr/CB1/blob/502c38e97898c9e5d01ae2b45ec96cbd5ab52e0b/docs/CIRCUITS.md).

[Integration history and source checks](SOURCES.md) trace the changes to the source forks.

Exact version and revision metadata is in [cb1-versions.json](../../config/cb1-versions.json), with integration/staging receipts in [cb1-source-lock.json](../../config/cb1-source-lock.json). The native package recipes are the authority for the archives and hashes actually selected by the build. [Build instructions](BUILD.md).

The x86-64 release files are named `LibreELEC-x86_64-13.0-CB1-R2.5.0.img.gz` and `LibreELEC-x86_64-13.0-CB1-R2.5.0.tar`. Internal platform identity remains `Generic.x86_64` for updates. Builder: `Community & CroqueMr`.

AMD HDMI 3D changes are part of the matched Linux/Kodi sources, not a separate CB1 circuit. [3D support](3D.md).
