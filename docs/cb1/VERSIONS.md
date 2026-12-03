# Versions and source repositories

This table follows the current integration branch. The [CB1-R1.4.0 source baseline](https://github.com/CroqueMr/libreelec-CB1/tree/f2a3690dc51bccbbbe54b1cf0aab0b303d5122ed) records the source used for the R1.4.0 image. Build sources are pinned in the native LibreELEC package recipes; the retained `CB1/` snapshot is not the linked CB1 1.3 engine.

| Component | Version / source |
| --- | --- |
| R1.4.0 baseline | [CB1-R1.4.0](https://github.com/CroqueMr/libreelec-CB1/tree/f2a3690dc51bccbbbe54b1cf0aab0b303d5122ed) |
| LibreELEC | [13 Beta 1 (12.95.1)](https://github.com/LibreELEC/LibreELEC.tv/tree/3a98afddff5b38120e34487da8851558425b06cf) |
| Kodi | [22.0 RC2](https://github.com/CroqueMr/xbmc/tree/7ea84458e9b010886e779e9cb44533b1f43f4bf5) |
| CB1 engine | [1.3](https://github.com/CroqueMr/CB1/tree/c25627745c7e9d534665f41a44057dd547defb6e) |
| Linux | 7.4-rc4 with CB1 display-driver changes |
| LibreELEC Settings | [CB1 updater fork](https://github.com/CroqueMr/service.libreelec.settings/tree/f6f3668b7b0ffe1296b7b57b6fb530deca885413) in signed builds. Ordinary builds use LibreELEC Settings upstream. |
| FFmpeg | [9.0.2](https://github.com/CroqueMr/FFmpeg/tree/7b8d24a65caa80c0084b00b56d5a12ed6ef6bbb3) |
| libplacebo | [7.387.0](https://github.com/CroqueMr/libplacebo/tree/5f00846ac146d6afd8dd024ca070230994913e89) |
| libbluray | [1.5.1](https://github.com/CroqueMr/libbluray-cb1/tree/3ecc836cc69cf9358e34fb516984ecc6fc4e8975) |
| Mesa | 26.3.0 |
| Intel Media Driver | 26.3.5 |
| libva | 2.24.1 |
| NVIDIA, Turing and newer | R620 620.73.04 |
| NVIDIA, Pascal | R580 580.196.07; automatically selected in the same image |
| NVIDIA EGL-GBM | 1.1.4 (library ABI 1.1.3) |
| CB1 NScale | Separately licensed runtime bundle in the official distribution image; excluded from public source builds |

CB1 circuit versions are defined in the pinned engine and shown in Player Information. [Current circuit identifiers](https://github.com/CroqueMr/CB1/blob/c25627745c7e9d534665f41a44057dd547defb6e/docs/CIRCUITS.md).

Exact version and revision metadata is in [cb1-versions.json](../../config/cb1-versions.json), with integration/staging receipts in [cb1-source-lock.json](../../config/cb1-source-lock.json). The native package recipes are the authority for the archives and hashes actually selected by the build. [Build instructions](BUILD.md).

The x86-64 release files are named `LibreELEC-x86_64-13.0-CB1-R1.4.0.img.gz` and `LibreELEC-x86_64-13.0-CB1-R1.4.0.tar`. Internal platform identity remains `Generic.x86_64` for updates. Builder: `Community & CroqueMr`.

AMD HDMI 3D changes are part of the matched Linux/Kodi sources, not a separate CB1 circuit. [3D support](3D.md).
