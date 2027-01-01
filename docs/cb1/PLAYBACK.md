# Playback and settings

Open **Kodi > Settings > Player > CB1 Playback**.
Only source-compatible rendering
modes appear during playback. Unavailable modes show their blocking reason.

| Source | Available processing |
| --- | --- |
| Dolby Vision | Dolby Vision Master Reference, Dolby Vision Reference, Dolby Vision Adaptive HDR Mapping (Legacy), HDR10 Rendering, HDR10 LLDV Reference, Dolby Vision LLDV Reference, HDR10+ Conversion, SDR Conversion or Kodi Default |
| HDR10 | HDR10 Native, Dolby Vision Rendering, Dolby Vision Adaptive HDR Mapping or SDR Conversion |
| HDR10+ | HDR10+ Native, Kodi default for ordinary HDR10, Dolby Vision Rendering or SDR Conversion |
| HLG | HLG Native, Dolby Vision Rendering or SDR Conversion |
| SDR | SDR Native (default), SDR Rendering, HDR10 Conversion or Dolby Vision Rendering |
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

## Processing profiles

Create and edit profiles in CB1 Studio. In Kodi, use **Circuit profiles** to
assign saved profiles to circuits and Quick Switch to select them during playback.
The earlier native curve editor is no longer included.
Kodi and CB1 Studio use the same circuit assignments and rules. HDR10, HDR10+
and Dolby Vision circuit assignments use **Fixed** by default.
**By mastering peak** selects a saved profile, no profile, or the fixed assignment
using inclusive upper thresholds for the declared source mastering peak. An explicit
unknown-peak action applies when usable mastering metadata is not available during
initial stream opening (including Dolby Vision L6 that arrives only after decoding).
The mastering peak is not MaxCLL, measured content luminance, or the display peak.
The selection is frozen for the playing title; seeking, decoder reopening, and editing
rules do not reselect it. Quick Switch remains a manual session override. The static
assignment is preserved when a circuit uses rules, including when rolling back to
an older build. Interactive disc and realtime openings retain fixed assignments.

## Legacy circuits

**Enable legacy circuits** is Off by default, in Kodi and Studio Playback Settings.
It restores the historical Dolby Vision Adaptive HDR Mapping choices for Dolby
Vision and HDR10 sources, using their original calibration and dynamic processing.
Custom processing profiles and Live Edit cannot be applied to either legacy circuit.
Disabling the setting resets a saved Adaptive default to Master Reference (Dolby
Vision) or HDR10 Native (HDR10); a currently playing file is not interrupted.
Other circuit defaults and assignments are unchanged.

## TV profile

Use **TV profile** in CB1 playback settings or Video output formats in Kodi, or
the matching button in CB1 Studio's Display page. All three entry points edit
one saved HDR display profile: peak luminance, black level and gamut.
Changes are available when playback is stopped.

**HDR10 LLDV Reference**, **Adaptive HDR Mapping** (legacy), and the CM4 rules
that require a display peak use this shared profile. The peak and black floor
are user-entered display characteristics; they are not measured by the player.
For HDR10 LLDV Reference, disable dynamic mapping on the display when comparing
the player-led result.

**Dolby Vision LLDV Reference** reads the target from the active display's
Dolby Vision EDID by default. Choose **TV profile** as the LLDV target to use
the manual calibration instead. Manual LLDV and HDR10 LLDV Reference require a
peak of at least 50 nits. HDMI eligibility still requires valid Dolby Vision
EDID data and a compatible driver format for native LLDV.

On upgrade, an existing manual display target is retained first, with its LLDV
override preserved. Otherwise the existing HDR10 rendering calibration, or
the legacy TV peak and gamut, becomes the shared profile. The older settings
remain hidden for migration. HDR-to-SDR conversion targets stay independent,
and existing SDR-to-HDR conversion curve targets are retained.

[Compare FEL upscalers: VAAPI, Bilinear, Master and former Nearest neighbour](FEL-UPSCALING.md).

## Rendering and Master diagnostics

Reference and Master Reference share the Master reconstruction. Master Reference
retains its dedicated FEL filter and 32-bit floating-point film storage after an
active custom processing profile. Reference offers a choice of FEL filters and
16-bit normalized PQ storage after a profile, with FP32 fallback if unsupported.
Both use the same profile controls; neither reduces quality in response to load.
See [processing and metadata](PROCESSING.md#reference-and-master-reference).

Master Reference retains its requested circuit when rendering headroom is low.
Presentation-margin diagnostics remain available. GUI, capture, pause and
discontinuous pictures are excluded from those measurements.

**HDR/DV to SDR target** configures Dolby Vision, HDR10, HDR10+ and HLG conversion to SDR. It does not change native SDR playback. **SDR output gamut** defaults to Auto and follows the source gamut for native SDR and SDR conversion.

## FEL upscaling and frame preparation

At Expert level:

- **FEL upscaling**: VAAPI, Bilinear (GPU) or Master (GPU). VAAPI falls back to
  GPU bilinear when unavailable. The enhancement layer is not discarded.
Eligible CB1 modes prepare the next frame asynchronously when needed. Native
Kodi retains its own scheduling.

Master Reference uses its own reference FEL filters, independently of the saved
FEL preference.

**Master Reference output**, at Expert level, selects YCbCr or IPT-PQc2 transport.
YCbCr is the default. Profile 5 keeps its direct IPT path in either Master output.

**Disable L2 trims** is an Expert option, off by default. Reference and Master
Reference omit outgoing L2 blocks. Dolby Vision LLDV Reference and HDR10 LLDV
Reference exclude L2 when computing the picture. Authored L8 remains available
and the source metadata stays intact. The setting does not enable CM4 generation.

## CM2.9 to CM4 metadata

At Advanced level, select **Off**, **Only if source has no L2 trims**, **Always**,
**Auto** or **Auto 2** for Reference/Master and both LLDV outputs. Off is the default.
The option adds compatible neutral CM4 blocks; it does not recover authored L8
trims or alter reconstructed pixels. Auto uses mastering brightness and its
selected trigger. On player-led output Auto 2 acts as Always. On TV-led output it uses scene L1 and TV peak, with 20% headroom by default.
The decision uses original L2 presence even when **Disable L2 trims** is enabled.
Both settings deliberately change outgoing metadata; leave both off to retain
the original Master metadata. [Conditions and defaults](https://github.com/CroqueMr/CB1/blob/88e32ad635a9d8bd3184845eeff4718ff88c0eb3/docs/CM4-APPEND.md).

## Playback panels

Press **O**:

1. Player information.
2. Quick Switch, when applicable.
3. Video only.

Play/pause and seek remain available. Quick rendering selection is always
enabled. Disable **Enhanced Player information** to use Kodi's original panel
without removing the quick selector.

Quick Switch uses Kodi controls in a compact bottom-right panel. Press
**Left** or **Right** to switch between circuits, profiles and upscalers.
The Profiles tab appears when processing profiles are enabled.
A live upscaler choice applies to the current video only; it does not change
the saved defaults. Unavailable choices show their reason. The panel height
follows the available options; longer lists use native scrolling. Other
selectors keep the active skin's layout.

![Quick Switch with Dolby Vision Master Reference selected](images/r2.3.0/quick-switch.jpg)

*1917 on the Ryzen 5 7430U.*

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
video rectangle. Under **Settings â†’ Player â†’ Videos â†’ Upscalers**, choose one
rule for the next playback. **Same filter** uses the default upscaler for every
video. **By resolution** splits at 1920 pixels wide or 1080 pixels high,
including cropped 1080p films. **By video frame rate** splits at 30 fps using the
source video cadence. **By folder** matches a Kodi folder and its subfolders,
which can be useful for 2D animation. The default upscaler covers files outside
that folder, sources with unknown frame rates and unavailable filters. You can
edit the same settings in **CB1 Studio â†’ Playback Settings â†’ Upscalers**.

With the verified NScale runtime included in the official image, a new profile
defaults to **CB1 NScale Fast**. Public-source builds without the bundle default
to **Kodi default**, which follows Kodi's normal video scaling preference,
including per-title settings. The separate **Auto** choice uses Kodi's automatic
filter selection. Quick Switch overrides the upscaler for the current video.

Every rule offers the same filters. NScale and NScale Fast appear just after
Kodi default when the bundle is available. The final spatial filter is
independent of the selected playback circuit across SDR, HDR10, HDR10+, HLG,
Dolby Vision Master Reference and LLDV. Native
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

Dolby Vision uses the file's L5 active area by default, including after an upgrade.
On both LLDV outputs, CB1 checks the reconstructed picture for encoded
letterbox bars when L5 is absent. Profile 7 FEL uses both paired layers.
Profile 8 and FEL require exact black across all three components. Profile 5
also checks the decoded intensity and allows limited compression noise.
Two consecutive pictures must agree on matching top and bottom boundaries.
Non-black FEL edge detail remains visible. Ambiguous pictures keep the full
frame. Explicit L5 offsets, including zero, take priority. This local mask
leaves the authored trims and Kodi zoom unchanged.

**Disable L5 metadata** is shared by Kodi and CB1 Studio under Dolby Vision.
It controls the active-area offsets sent to a TV-led display.

- **Off** (default) keeps the picture margins, even with menus or subtitles.
  Some displays may mask subtitles in the black bars.
- **Only with subtitles** sends zero offsets while the selected track can
  draw subtitles, including forced bitmap captions and gaps between lines.
- **Always** sends zero offsets throughout playback.

This does not change Kodi zoom, source masking, or player-led tone mapping.
An existing enabled switch migrates to Always.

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

On both LLDV outputs, SDR subtitles sit behind the disc's PQ menu.
Kodi's playback controls remain above it. Partially transparent PQ
palette entries retain fractional coverage through texture filtering.

Blu-ray navigation uses Kodi/libbluray. RC3 bundles the Java runtime and BD-J
JAR pair matching native libbluray 1.5.0; no separate Java add-on is required.
Disc-specific Java applications and repeated-disc memory behaviour are not
universally qualified. Menu compatibility depends on the disc application.

## Profile 20 in 2D

Before opening an MV-HEVC film, select **Monoscopic / 2D** under **Settings >
Player > Videos > Playback mode of stereoscopic 3D videos**. With **Ask me**,
choose 2D when prompted. Pick a Dolby Vision output in the usual circuit selector.

In Player Info, **Input** identifies the source profile and the eye in use.
**Output** confirms the signal. LLDV over HDR10 appears as HDR10. A 20.4 file
playing the HLG base alone uses HLG processing. Native LLDV requires a
source at or below 30 fps. See [Profile 20 playback](3D.md#dolby-vision-profile-20).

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
**SDR output gamut** defaults to Auto. BT.2020 sources stay in BT.2020, including
HDR or Dolby Vision converted to SDR. BT.709 sources stay in BT.709. The two fixed
settings select the output gamut regardless of the source. When the HDMI driver
or display cannot carry BT.2020, playback renders a fresh BT.709 frame. Player
Process Info shows the accepted gamut, peak and gamma. The output carries no Dolby Vision, HDR10 or HDR10+ metadata.

The independent SDR target offers Reference (100 nits, gamma 2.4), Bright room
(200 nits, gamma 2.2), or Custom / Projector. Custom peak is 20â€“500 nits,
gamma 1.8â€“2.8 and black floor 0â€“5 nits below the peak. These are rendering
targets, not measurements of the screen. HDR calibration is preserved separately.

Plain HLG offers native playback, Dolby Vision Rendering and SDR Conversion. The reference
path normalizes original HLG with the BT.2100 1000-nit / gamma 1.2 reference
before analysis; it does not invent authored L2/L8 trims. HLG-base Dolby Vision
P8.4/P10.4 with RPU remains Dolby Vision and retains full reconstruction.


### Dolby Vision LLDV format selection

Open **Dolby Vision default playback** and select **Dolby Vision LLDV Reference**.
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

Native SDR is unchanged and selected by default. For eligible progressive SDR sources, HDR10 Conversion uses the configured HDR10 target (1,000 nits by default), and Dolby Vision Rendering uses a fixed 600-nit TV-led target. A saved SDR-to-HDR expansion profile can optionally shape HDR10 Conversion. Dolby Vision Rendering uses CB1 GPU expansion. The Dolby Vision L1 statistics describe the expanded picture and L3 is neutral. No Dolby Vision metadata is attributed to SDR input. Quick Switch changes only the current playback; availability follows the actual source import, GPU and HDMI sink. Native SDR and its selected video upscaler remain available. 24 fps conversions were qualified on N100 and Ryzen 5 7430U; 4K60 conversion can exceed the N100â€™s GPU headroom, particularly with on-screen controls.
