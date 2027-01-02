# Source changes by repository

Use [component versions](VERSIONS.md) to reproduce a Generic x86-64 build. Each recipe pins a commit and an archive digest. Branch names help contributors find the current code. They do not select a build.

| Component | Source and reviews | What to change there |
| --- | --- | --- |
| [Abyss](https://github.com/CroqueMr/CB1-Abyss-Skin) | [Classic 1.0.1 + R3.1 series view](https://github.com/CroqueMr/CB1-Abyss-Skin/tree/4818364a760e009126df16fbe02bbb3529f02e03) · [26](https://github.com/CroqueMr/CB1-Abyss-Skin/pull/26) | Shared Kodi skin. CB1 overlays and shortcuts live in the LibreELEC recipe. |
| Omniphony | [Renderer](https://github.com/CroqueMr/Omniphony/pull/1) · [2](https://github.com/CroqueMr/Omniphony/pull/2) · [3](https://github.com/CroqueMr/Omniphony/pull/3) · [4](https://github.com/CroqueMr/Omniphony/pull/4) · [Integration](OMNIPHONY.md) | Audio rendering, object data and measurements. |
| CB1 2.6 | [193](https://github.com/CroqueMr/CB1/pull/193) · [main](https://github.com/CroqueMr/CB1/tree/main) · [115](https://github.com/CroqueMr/CB1/pull/115) · [116](https://github.com/CroqueMr/CB1/pull/116) · [117](https://github.com/CroqueMr/CB1/pull/117) · [118](https://github.com/CroqueMr/CB1/pull/118) · [119](https://github.com/CroqueMr/CB1/pull/119) | FEL reconstruction, colour, trim selection, tone curve execution and the rendering contract |
| Kodi | [Pinned source](https://github.com/CroqueMr/xbmc/tree/68406dfb721f98df88ba2384b6574e451cf52f81) · [327](https://github.com/CroqueMr/xbmc/pull/327) · [321](https://github.com/CroqueMr/xbmc/pull/321) · [326](https://github.com/CroqueMr/xbmc/pull/326) · [319](https://github.com/CroqueMr/xbmc/pull/319) · [320](https://github.com/CroqueMr/xbmc/pull/320) · [317](https://github.com/CroqueMr/xbmc/pull/317) · [298](https://github.com/CroqueMr/xbmc/pull/298) · [main](https://github.com/CroqueMr/xbmc/tree/main) · [186](https://github.com/CroqueMr/xbmc/pull/186) | Playback, output switching, profile selection, look-ahead, CB1 Studio and its HTTP handlers |
| libplacebo | [main](https://github.com/CroqueMr/libplacebo/tree/main) · [21](https://github.com/CroqueMr/libplacebo/pull/21) · [22](https://github.com/CroqueMr/libplacebo/pull/22) · [23](https://github.com/CroqueMr/libplacebo/pull/23) | GPU processing, tone curves and Video Analyzer sampling |
| FFmpeg | [main](https://github.com/CroqueMr/FFmpeg/tree/main) · [22](https://github.com/CroqueMr/FFmpeg/pull/22) | Decoding, packet metadata and MV-HEVC |
| libbluray | [Pinned source](https://github.com/CroqueMr/libbluray-cb1/tree/167575b82af6cac92a02514cde0314cca6314d52) · [31](https://github.com/CroqueMr/libbluray-cb1/pull/31) · [28](https://github.com/CroqueMr/libbluray-cb1/pull/28) | Blu-ray disc and menu handling |
| LibreELEC Settings | [master](https://github.com/CroqueMr/service.libreelec.settings/tree/master) · [2](https://github.com/CroqueMr/service.libreelec.settings/pull/2) | The provisioned software updater |
| LibreELEC × CB1 | [integration PRs](https://github.com/CroqueMr/libreelec-CB1/pulls?q=is%3Apr+is%3Amerged) | Recipes, platform configuration, kernel and drivers, packaging, integration tests |

## Reproducing the migration

The [patch ledger](SOURCE-HISTORY.md) links all 180 Kodi and 14 libplacebo inputs to their replacement commits. The reference is [1176510d](https://github.com/CroqueMr/libreelec-CB1/tree/1176510d6e443e415f10431fe6fab99c6da19fae). For Kodi, replay the reference recipe in C locale. For libplacebo, follow its explicit recipe order. Compare paths, bytes, executable modes and link targets against the pinned fork archives. GNU patch wrote 25 Kodi and two libplacebo backup files with the suffix `.orig` during replay. The archives omit these generated backups. All 10,581 Kodi and 255 libplacebo files and links matched. The engine changed three documentation files and the dependency manifest.

FFmpeg retains its original archive pin. The merge commit on its main branch has the same tree. The older CB1 snapshot in this repository is still used by historical staging checks. The Generic Kodi build links the separate [cb1-engine package](../../packages/multimedia/cb1-engine/package.mk). The [31 retired engine patches](https://github.com/CroqueMr/libreelec-CB1/tree/1176510d6e443e415f10431fe6fab99c6da19fae/packages/multimedia/cb1-engine/patches) targeted seven older revisions.

## Review and verification

1. Submit each behaviour change to the owning repository. Use a focused label such as `Patch DV`, `Patch HDR`, `Patch TM`, `Patch Studio`, `Patch upscaling`, `Patch i18n`, `Patch UI`, `Patch 3D`, `Patch pilotes`, `Patch perf`, `Patch fix`, `Patch build` or `Docs`.
2. Link the source review from the integration PR. Update the recipe, the [version inventory](../../config/cb1-versions.json), the [source lock](../../config/cb1-source-lock.json) and the component links together.
3. Run `python3 scripts/cb1-stage.py --check` and the [integration tests](../../.github/workflows/cb1-source-checks.yml). CI checks the engine against the selected FFmpeg and libplacebo trees before applying the test callback. The legacy ABI probe deliberately uses headers from the earlier libplacebo revision.
4. For a source-only move, compare the effective files before and after the move. Keep functional changes in their own review. The previous recipe remains available at its original commit.

### Earlier reviews

[Kodi 175](https://github.com/CroqueMr/xbmc/pull/175) is represented by patches 0039–0048. [Kodi 178](https://github.com/CroqueMr/xbmc/pull/178) is represented by 0153 with a follow-up in 0154. External Blu-ray subtitles use the picture-timing work in [550](https://github.com/CroqueMr/libreelec-CB1/pull/550) and [589](https://github.com/CroqueMr/libreelec-CB1/pull/589). The alternative clock in [Kodi 171](https://github.com/CroqueMr/xbmc/pull/171) differs. After the migration, [Kodi 187](https://github.com/CroqueMr/xbmc/pull/187) brought the subtitle seek ordering fix from [Kodi 177](https://github.com/CroqueMr/xbmc/pull/177) to the pinned source. The HDMI recovery proposal in [Kodi 172](https://github.com/CroqueMr/xbmc/pull/172) remains separate.
