# LLDV and HDR10 output

## Native low-latency Dolby Vision

**Purpose.** Render Dolby Vision on the PC for the target advertised in the display’s Dolby Vision EDID by default. Send the result as native low-latency Dolby Vision.

CB1 reconstructs the source from its base layer and RPU, including a matched enhancement layer for FEL. The player maps the reconstructed image to the target from the active display’s Dolby Vision EDID. That target supplies peak luminance, black floor and color primaries. The result is packed into a driver-admitted low-latency HDMI format with Dolby Vision signaling. An explicitly selected manual TV profile can replace the rendering target without bypassing the EDID and driver transport requirements.

The circuit requires valid target data and a compatible output. RPU reconstruction and available creative controls are resolved before mapping and packing. Incomplete or invalid EDID data, incompatible targets and driver or timing limitations can make it unavailable. Player Information shows the target used for active playback. [Circuit version](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/CIRCUITS.md) · [Rendering and metadata](PROCESSING.md) · [Rendering implementation](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/src/dvbridge_render.c)

## HDMI format selection

The LLDV HDMI format selector appears under Dolby Vision default playback when LLDV is selected. It reports the display data and explains why unavailable formats cannot be selected. An accepted format depends on both the display’s advertised capabilities and the driver’s output checks at the selected timing. On the qualified AMD path, 4:2:2 has 10 useful bits in a 12-bit carrier. The selector labels forced formats experimental. See the [AMD and Intel format notes](PLAYBACK.md#dolby-vision-lldv-format-selection). [Native HDMI support](DRIVER-COVERAGE.md#circuit-mapping)

The RX 550 (1002:699f) and RX 540X (1002:6987) admit native HDMI UHD LLDV at 23.976, 24, 25, 29.97 and 30 Hz. Their 4:2:2 10-bit output uses the native path when an RGB10 scanout is available. The forced packed transport remains an explicit option where native 10-bit is unavailable.

The driver can expose experimental packed 4:2:2 at 12 bits on supported Intel (i915 and Xe), AMD (admitted DCN, Vega M, RX 550 and RX 540X) and NVIDIA (R580 and R620) HDMI ports. Kodi prefers an accepted native 12-bit format over the experimental carrier. The experimental mode requires an explicit selection. Alder Lake-N keeps its existing qualified packed path and saved format. A Dolby V2 Low Latency interface includes 4:2:2 12-bit capability. For the shorter Dolby V1 block the Low Latency field must indicate that interface. Port and timing checks still apply.

NVIDIA R620 can offer RGB, YCbCr 4:4:4 and YCbCr 4:2:2 at 10 or 12 bits, depending on the GPU, port, display and selected HDMI timing. Deep RGB and 4:4:4 modes must meet their own TMDS bandwidth and SCDC limits. A native 12-bit route requires an integer UNORM16 GBM/EGL scanout. Kodi confirms the exact accepted native NVIDIA format before reporting it as active. The experimental packed 4:2:2 12-bit option remains available where the native path is unavailable and the Dolby EDID allows it.

Intel Display11 and later can use native RGB10 on the admitted HDMI output when the Dolby block advertises 10-bit RGB/4:4:4. The AMD 4:2:2 10-bit path covers the DV-admitted DCN families, Vega M, RX 550 and RX 540X. AMD can also use 4:4:4 10-bit when the Dolby block advertises it and HDMI deep color, TMDS bandwidth and SCDC qualify. The new transport and family combinations still need physical HDMI qualification.

NVIDIA R580 offers native 4:2:2 10-bit when the GPU, HDMI port, EDID and RGB10 scanout qualify. Other supported R580 paths keep the explicit forced option. The NVIDIA routes confirm the accepted link state through NVKMS before reporting native LLDV playback.

Auto prefers native 10-bit routes before native 12-bit routes. Display Details also shows the RGB and YCbCr 4:4:4 depths the display advertises. Minor EDID primary rounding is logged without an adjustment warning; significant valid gamut corrections remain visible.

Native LLDV is limited to source rates up to 30 fps. At 59.94/60 fps it is unavailable in Quick Switch. If selected as the default, playback falls back to HDR10 Rendering when available and shows an informational notification after the first accepted picture.

## HDR10 LLDV Reference

This separate circuit maps the reconstructed Dolby Vision image to manually configured peak luminance, black floor and gamut. The output is ordinary HDR10 with static HDR signaling and requires accepted output depth of at least 10 bits.

The **HDR10 HDMI output** setting defaults to Auto. **YCbCr 4:2:2 12 bits · Experimental** is available for HDR10 LLDV Reference on eligible HDMI outputs. AMD DCN and NVIDIA R620 request native 12-bit YCbCr from a 16-bit RGB buffer. Intel HDR-capable native HDMI (including Display10 and Skylake/Kaby Lake with GMP) and NVIDIA R580 pack the composed PQ picture into a neutral RGB8888 carrier for native HDMI. The TV receives limited-range BT.2020 YCbCr with static HDR10 metadata. The HDR10 mode checks HDR, BT.2020 YCbCr, 4:2:2, and the selected HDMI timing independently of Dolby Vision capability. Refused 4:2:2 combinations can retry Auto on ports with automatic deep-color support. [Manual-only AMD HDMI ports](DRIVER-COVERAGE.md#manual-hdr10-over-native-hdmi) have no such fallback. [Tone mapping and creative controls](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/ALGORITHMS.md#dolby-vision-to-lldv-reference--hdr10-output)
