# Playback and settings

Open **Kodi > Settings > Player > Videos > CB1 - Dolby Vision engine**.
Only source-compatible rendering
modes appear during playback. Unavailable modes show their blocking reason.

| Source | Available processing |
| --- | --- |
| Dolby Vision | Reference, Master Reference, Adaptive HDR Mapping, HDR10 Rendering, HDR10 : LLDV Reference conversion, Dolby Vision : LLDV Reference, HDR10+ Rendering, SDR Rendering or Kodi default |
| HDR10 | HDR10 Native, Dolby Vision Rendering, Dolby Vision : Adaptive HDR Mapping or SDR Conversion |
| HDR10+ | HDR10+ Native, Kodi default for ordinary HDR10, Dolby Vision Rendering or SDR Conversion |
| HLG | HLG Native, Dolby Vision Rendering or SDR Conversion |
| SDR | SDR Native (default), HDR10 Rendering or Dolby Vision Rendering |
| 3D | Native Kodi playback |

The **Dolby Vision default playback**, **HDR10 default playback**, **HDR10+ default playback**,
**HLG default playback** and **SDR default playback** selectors store independent defaults. Their right-hand
values show the saved choices, including the Dolby Vision conversion method.
Opening or reopening a file, restarting playback or advancing the playlist uses
that source's default. HLG-based Dolby Vision with RPU uses the Dolby Vision default.

Quick rendering selection through **O** or the video-settings button changes only
the current playback session. Pause, seek, decoder reopening and display recreation
retain that choice. These live choices never save over a default. Editing a default
during playback affects the next file; calibration and other tuning still apply live.
**Kodi default** and the explicit native paths use Kodi playback. Unavailable circuits show their reason. If the default LLDV circuit is unavailable because the source frame rate exceeds its limit, the player uses HDR10 rendering and shows a notification after the first accepted picture; the saved default is unchanged.

## TV profile

Configure the display characteristics for **Adaptive HDR Mapping**, including
the display peak in nits and the supported gamut. These
settings are hidden when the selected mode does not use them. The peak also
appears when a selected CM4 Auto/Auto 2 rule needs it; that does not enable
Adaptive processing in Reference or Master.

P3-D65 is the default gamut. Keep it unless the display profile calls for another
gamut. The configured peak is a processing reference, not a measurement made by
the player.

**HDR10 : LLDV Reference conversion** uses separate display calibration settings:
manual peak brightness (50–10000 nits), OLED/LCD/projector black-level presets or
a custom black level, and target gamut. Zero peak means not configured.
The black presets are estimates, not measurements of the display.
Disable the TV's dynamic tone mapping for this HDR10 output to avoid a second
dynamic mapping stage.

**Dolby Vision : LLDV Reference** reads the peak, black level and primaries from the
active display's Dolby Vision EDID and sends a low-latency Dolby Vision signal.
The LLDV format selector shows the available HDMI transport and explains any
display or driver limitation.

[Compare FEL upscalers: VAAPI, Bilinear, Reference and former Nearest neighbour](FEL-UPSCALING.md).

## Rendering and Master diagnostics

Each mode uses one fixed rendering recipe. Reference and conversions retain
their qualified performance optimizations. Master Reference keeps its exact
reconstruction and dedicated filters. There is no quality On/Off/Auto selector.

Master Reference retains its requested circuit when rendering headroom is low.
Presentation-margin diagnostics remain available. GUI, capture, pause and
discontinuous pictures are excluded from those measurements.

**HDR/DV to SDR target** configures Dolby Vision, HDR10, HDR10+ and HLG conversion to SDR. It does not change native SDR playback. **SDR output gamut** selects BT.709 (default) or accepted BT.2020 for SDR output, including native SDR.

## FEL upscaling and frame preparation

At Expert level:

- **FEL upscaling**: VAAPI, Bilinear (GPU) or Reference (GPU). VAAPI falls back to
  GPU bilinear when unavailable. The enhancement layer is not discarded.
Eligible CB1 modes prepare the next frame asynchronously when needed. Native
Kodi retains its own scheduling.

Master Reference uses its own reference FEL filters, independently of the saved
FEL preference.

**Master Reference output**, at Expert level, selects YCbCr or IPT-PQc2 transport.
YCbCr is the default. Profile 5 keeps its direct IPT path in either Master output.

**Disable L2 trims** is an Expert option, off by default, for Reference and Master
Reference only. It removes outgoing L2 blocks without changing movie pixels or
source metadata. L8 remains active. Adaptive, AI and HDR conversions ignore it.

## CM2.9 to CM4 metadata

At Advanced level, select **Off**, **Only if source has no L2 trims**, **Always**,
**Auto** or **Auto 2** for Reference/Master. Off is the default.
The option adds compatible neutral CM4 blocks; it does not recover authored L8
trims or alter reconstructed pixels. Auto uses mastering brightness and its
selected trigger. Auto 2 uses scene L1 and TV peak, with 20% headroom by default.
The decision uses original L2 presence even when **Disable L2 trims** is enabled.
Both settings deliberately change outgoing metadata; leave both off to retain
the original Master metadata. [Conditions and defaults](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/CM4-APPEND.md).

## Playback panels

Press **O**:

1. Player information.
2. Quick Switch, when applicable.
3. Video only.

Play/pause and seek remain available. Quick rendering selection is always
enabled. Disable **Enhanced Player information** to use Kodi's original panel
without removing the quick selector.

Quick Switch uses Kodi controls in a compact bottom-right panel. Press
**Left** to choose an upscaler and **Right** to choose a rendering circuit.
A live upscaler choice applies to the current video only; it does not change
the saved defaults. Unavailable choices show their reason. The panel height
follows the available options; longer lists use native scrolling. Other
selectors keep the active skin's layout.

![R1.3.0 Quick Switch with Dolby Vision Master Reference selected](images/quick-switch-r130-1917.png)

*Interface montage: the R1.3.0 tab chrome and circuit labels are shown without the availability indicators or information footer.*

**Enhanced Player information** and **Show playback mode at start** are at Advanced
level. The startup notification is off by default and does not repeat on manual
mode changes.

GPU usage is Kodi's render-engine occupancy, including visible GUI. Unsupported
counters remain hidden. Source audio format and PCM/passthrough output are
reported separately.

![RC3 Player information with audio source and Kodi output](images/player-information-rc3.png)

The panel distinguishes file metadata, CB1 processing and metadata sent to the
TV, including live CM2.9-to-CM4 Auto/Auto 2 status.
Unknown audio fields are hidden. Atmos source metadata does not imply Atmos
output when Kodi decodes to PCM. [Audio field definitions](AUDIO-INFORMATION.md).

GUI compositing optimizations apply automatically on eligible CB1 paths through
their existing capability and safety checks. Movie pixels and metadata are unchanged.

## Geometry, scaling and display modes

Kodi owns the output resolution, refresh-rate whitelist, aspect ratio, zoom and
video rectangle. **Upscaler – 1080p and above** and **Upscaler – below 1080p**
select a spatial filter by source resolution, including for HDR and Dolby Vision.
The first setting applies from 1920 pixels wide or 1080 pixels high, so it also
covers cropped 1080p films. On a new profile with the verified NScale runtime
included in the official image, both settings default to **CB1 NScale Fast**.
Existing explicitly saved choices are preserved. Public-source builds without
the bundle default to **Kodi default**, which follows Kodi's normal video
scaling preference, including per-title settings. The separate **Auto**
choice uses Kodi's automatic filter selection.

Both settings offer the same filters, and NScale and NScale Fast appear just
after Kodi default when the bundle is available. The final spatial filter is
independent of the selected playback circuit: native SDR, HDR10, HDR10+, HLG,
and CB1 conversions including Dolby Vision Master Reference and LLDV. Native
BT.601 and 8-bit HLG sources are supported by the shader path. Geometry,
decoder texture format and GPU capabilities still determine whether a filter
can run; when unavailable or unsuccessful, Kodi uses its supported scaler
instead. Player Information reports the filter actually used, and displays
no upscaler when enlargement is unnecessary.

In CB1 rendering circuits, spatial scaling runs in the final picture stage
without changing the negotiated output or the reconstruction contract.
Master Reference retains its reconstruction precision. RCAS is a separate
sharpening pass after EASU. [Image quality and performance](PERFORMANCE-GUIDE.md#video-upscalers).

Reconstruction and processing precede final spatial scaling and tunnel packing.
FEL upscaling is a separate enhancement-layer operation.

Dolby Vision processing respects authored L5 active-area margins, including when an
old configuration saved the former encoded-frame override. Kodi zoom and placement
still apply; no automatic aspect-ratio correction is inferred.

**Normal** fits the picture using Kodi's normal aspect-ratio rules.
**Original size** keeps source-sized placement within the selected HDMI mode;
it does not request a matching HDMI resolution by itself. **Auto** avoids
unnecessary near-native UHD enlargement while retaining normal scaling for
smaller sources. Manual zoom remains available.

## Bitmap subtitles and Blu-ray menus

Native **Player > Subtitles** settings provide PGS/DVB brightness, saturation,
placement, vertical offset and size. Original colors, placement and 100% size
are the defaults. SDR and PQ authoring have separate color controls. Explicit
PGS authoring changes require subtitle reselection or reopening playback.
Disc-menu graphics and text subtitles are excluded.
Video-relative placement follows Kodi's video rectangle; encoded black bars
are not removed through a separate L5 interpretation.

A UHD disc authors its menu graphics in the dynamic range of the video they
accompany. While the play item carries HDR10 or Dolby Vision video, BD-J and
HDMV menu graphics are read as BT.2020 PQ, as the disc authored them, and drawn
with the PQ bitmaps: straight into Kodi's HDR output, into the PQ subtitle layer
of the Dolby Vision circuits, or converted to sRGB for SDR output. Their
brightness and colour are therefore the disc's own, for example about 283 nits
for The Call of the Wild's menu text and about 409 nits for Avatar: Fire and
Ash's. Menus over SDR video are unchanged.

Blu-ray navigation uses Kodi/libbluray. RC3 bundles the Java runtime and BD-J
JAR pair matching native libbluray 1.5.0; no separate Java add-on is required.
Disc-specific Java applications and repeated-disc memory behaviour are not
universally qualified. Menu compatibility depends on the disc application.

## AMD HDMI 3D

MVC Blu-ray ISO, side-by-side and top-and-bottom use native Kodi stereo controls,
not CB1 rendering modes. Configure **Playback mode of stereoscopic 3D videos**
under **Player > Videos** and the preferred output under **System > Display**.
[3D setup](3D.md).

## Refresh rate and diagnostics

Use Kodi's native **Adjust display refresh rate: On start/stop** and whitelist the
display's supported video modes. Native audio, subtitle and fallback controls
remain Kodi-owned.

Automatic diagnostics are recorded in `kodi.log`. Attach it to an issue with the
build version, CPU/GPU, display and HDMI route. No automatic upload is performed.

## SDR rendering target

SDR Rendering reconstructs the original Dolby Vision base, applicable enhancement/FEL
and RPU before mapping to SDR. HDR10/HDR10+ use their original decoded image.
**SDR output gamut** defaults to BT.709. BT.2020 is available when the active HDMI
driver and display advertise BT.2020 RGB. If the output rejects it, playback
renders a fresh BT.709 frame. Player Process Info shows the accepted gamut, peak
and gamma. The output carries no Dolby Vision, HDR10 or HDR10+ metadata.

The independent SDR target offers Reference (100 nits, gamma 2.4), Bright room
(200 nits, gamma 2.2), or Custom / Projector. Custom peak is 20–500 nits,
gamma 1.8–2.8 and black floor 0–5 nits below the peak. These are rendering
targets, not measurements of the screen. HDR calibration is preserved separately.

Plain HLG offers native playback, Dolby Vision Rendering and SDR Conversion. The reference
path normalizes original HLG with the BT.2100 1000-nit / gamma 1.2 reference
before analysis; it does not invent authored L2/L8 trims. HLG-base Dolby Vision
P8.4/P10.4 with RPU remains Dolby Vision and retains full reconstruction.


### Dolby Vision LLDV format selection

Open **Dolby Vision default playback** and select **Dolby Vision : LLDV Reference**.
The format selector lists HDMI formats and a reason for unavailable choices.
Automatic keeps the driver and TV compatibility checks. Player Information
reports the format actually committed, including the experimental indicator
for forced 4:2:2. The TV characteristics group shows the target peak and black
level read from the Dolby Vision EDID.

On supported HDMI paths, choose **4:2:2 10-bit** explicitly when the selector
labels it forced and experimental. Automatic prefers native 10-bit, then
a compatible 12-bit transport. The driver checks the display and timing for each LLDV
commit. The Ryzen 5 7430U path at UHD 23.976/24 Hz carries 10 useful bits in a
12-bit HDMI carrier.


## SDR default playback

Native SDR is unchanged and selected by default. For eligible progressive SDR sources, SDR to HDR10 Rendering uses a fixed 1000-nit container, and Dolby Vision Rendering uses a fixed 600-nit TV-led target. The original CB1 GPU expansion retains SDR blacks, follows a shared diffuse response and expands highlights; the peak is a ceiling, not the brightness of every white pixel. The Dolby Vision L1 statistics describe the expanded picture and L3 is neutral. No Dolby Vision metadata is attributed to SDR input. Quick Switch changes only the current playback; availability follows the actual source import, GPU and HDMI sink. Native SDR and its selected video upscaler remain available. 24 fps conversions were qualified on N100 and Ryzen 5 7430U; 4K60 conversion can exceed the N100’s GPU headroom, particularly with on-screen controls.
