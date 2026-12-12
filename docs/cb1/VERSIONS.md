# Versions and source repositories

This table follows the R2.1.0 integration. The native LibreELEC package recipes pin the build sources, including the source used for CB1 engine 2.1.

| Component | Version / source |
| --- | --- |
| R2.1.0 build | CB1-R2.1.0 |
| LibreELEC | [13 Beta 1 (12.95.1)](https://github.com/LibreELEC/LibreELEC.tv/tree/3a98afddff5b38120e34487da8851558425b06cf) |
| Kodi | [22.0 RC2](https://github.com/CroqueMr/xbmc/tree/05afc4d17535c366cd3dd1e936168172e685498e) |
| CB1 engine | 2.1 from the [pinned engine source](https://github.com/CroqueMr/CB1/tree/5c8414969b9ba46a0a528d80e154d89eebba6119) with the CB1-R2.1.0 integration patches |
| Linux | 7.4-rc4 with CB1 display-driver changes |
| LibreELEC Settings | [CB1 updater fork](https://github.com/CroqueMr/service.libreelec.settings/tree/26763411b04649d11df0f6c3f05d8c3b8546f05f) in signed builds. Ordinary builds use LibreELEC Settings upstream. |
| FFmpeg | [9.0.2](https://github.com/CroqueMr/FFmpeg/tree/189ee04ca4af58b4dce084dc3828d119aedc862d) |
| libplacebo | [7.387.0](https://github.com/CroqueMr/libplacebo/tree/5f00846ac146d6afd8dd024ca070230994913e89) |
| libbluray | [1.5.1](https://github.com/CroqueMr/libbluray-cb1/tree/3ecc836cc69cf9358e34fb516984ecc6fc4e8975) |
| Mesa | 26.3.0 |
| Intel Media Driver | 26.3.5 |
| libva | 2.24.1 |
| NVIDIA, Turing and newer | R620 620.73.04 |
| NVIDIA, Pascal | R580 580.196.07; automatically selected in the same image |
| NVIDIA EGL-GBM | 1.1.4 (library ABI 1.1.3) |
| CB1 NScale | Separately licensed runtime bundle in the official distribution image; excluded from public source builds |

Current builds from `main` pin the [consolidated CB1 engine 2.1 source](https://github.com/CroqueMr/CB1/tree/225e0d03d1741b611f50920f03d50345106980f5). The R2.1.0 entry above records the engine source and overlays used for that release.

CB1 circuit versions are defined in the pinned engine and shown in Player Information. [Current circuit identifiers](https://github.com/CroqueMr/CB1/blob/225e0d03d1741b611f50920f03d50345106980f5/docs/CIRCUITS.md).

Exact version and revision metadata is in [cb1-versions.json](../../config/cb1-versions.json), with integration/staging receipts in [cb1-source-lock.json](../../config/cb1-source-lock.json). The native package recipes are the authority for the archives and hashes actually selected by the build. [Build instructions](BUILD.md).

The x86-64 release files are named `LibreELEC-x86_64-13.0-CB1-R2.1.0.img.gz` and `LibreELEC-x86_64-13.0-CB1-R2.1.0.tar`. Internal platform identity remains `Generic.x86_64` for updates. Builder: `Community & CroqueMr`.

AMD HDMI 3D changes are part of the matched Linux/Kodi sources, not a separate CB1 circuit. [3D support](3D.md).
