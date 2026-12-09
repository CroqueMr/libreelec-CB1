# R2.2.0 DTM look-ahead

Look-ahead is a per-profile preference for CB1 Compression and Libplacebo
Compression. The checkbox in Studio's Speed popover defaults to on. Profiles
without the preference also use the default. An explicit off value is saved
with the profile.

The current playback path is HDR10 Native with an active dynamic profile on
amdgpu, near 23.976/24 fps, using progressive P010 VAAPI surfaces and the
ordinary GLES path. The path was selected for qualification on the Ryzen 5
7430U and LG G5 at 2160p. Dolby Vision, LLDV, HDR-to-SDR conversion and scaled
rendering paths continue with their existing DTM timing.

## How it works

The renderer samples up to two positions ahead in Kodi's existing presentation
queue, into a target of at most 128 × 72 pixels. A measurement is used for its
decoded serial, PTS and playback generation. Late measurements are discarded.
An exact measurement prevents a second causal measurement for the same frame
and prevents an older causal result from changing scene history. A short queue
uses the retained or causal estimate. The presentation clock, renderer queue
size and audio pipeline remain owned by Kodi.

A seek, profile or output change invalidates obsolete measurements. There is no
look-ahead wait while draining at the end of the file. The decoder drains
hardware frames after real decode progress even if the hardware has no picture
ready yet. A final frame can use a ready measurement or the standard estimate.

Studio's graph illustrates Speed over successive measurements. The Look-ahead
setting explains its effect on scene changes and isolated flashes. The rate of
fresh measurements and the adaptation rate both affect the response over time.

## Compatibility and diagnostics

The optional setting lives on the profile row. R2.1 can read the stored library
while ignoring this preference. Importing an export that sets it may need R2.2
and a R2.1 library edit can remove it. Preserve the R2.2 backup across rollback
if the preference matters.

For qualification only, set the Kodi process environment variable
`CB1_DTM_LOOKAHEAD_FRAMES=0` for the standard path. Values `2`, `4` and `6` can
cap the look-ahead experiment. A profile with the checkbox off always uses the
standard path. Set `CB1_DTM_LOOKAHEAD_TRACE=1` for per-draw decision and acceptance
traces and, where available, a GPU duration query for the native GLES video
pass. The query ring does not wait for outstanding measurements. GPU
discontinuities invalidate the affected queries.

## Qualifying on AMD

- Compare off and on with the same numbered 4K24 clips, profiles and Speed.
  Move cuts through different phases of the causal sampler. Check both cut
  directions, a within-shot change, a flash, and a short queue.
- Compare the first three presented frames after each cut, the measurement
  used on each frame and its signal. Compare drops, skips and the GLES GPU
  p95 under the same trace settings.
- Verify pause, seeks in both directions, a seek away from EOF, natural EOF
  after the final frame, a new title with overlapping PTS, Live Edit and
  output changes. Check PCM and passthrough. HDMI mode confirms signalling.
  Direct measurement of audible A/V sync requires synchronized capture.
- Check excluded render paths and fixed or disabled profiles for unwanted
  future sampling. Intel performance is outside the AMD qualification gate.

## AMD qualification results

On the 7430U and G5, the two 572-frame HDR10 fixtures played to natural EOF
with the last frame presented. All six short runs reported zero additional
video drops or skips in the measured steady-state windows.

| Dynamic base and fixture | New cut sample, off / on (frames after cut) | GLES video p95, off / on |
| --- | --- | --- |
| CB1 with PCM and subtitles | 1 / 0 | 4.495 / 4.345 ms |
| Libplacebo with PCM and subtitles | 2 / 0 | 4.563 / 4.349 ms |
| CB1 with staggered cuts and single-frame flash | 1–3 / 0 | 4.607 / 4.522 ms |

The flashed frame used its own peak, and the next frame used the dark-scene
measurement. The 191-second Libplacebo run with subtitles presented all
4,576 source frames. It recorded zero additional steady-state drops and skips,
and a 4.335 ms GLES video p95. These query times cover the video pass.

A paused seek, resume, near-EOF jump and backward jump presented frames in
four distinct generations and ended naturally. AC-3 passthrough was reported
by Kodi. The first new image after the paused seek was verified on resume.
The 1-, 2- and 6-frame clips presented their last frame before natural EOF.
An explicit stop after an HDR10 → SDR → HDR10 round trip produced a non-EOF
stop. Future sampling stopped in SDR and resumed in HDR10.

Live Edit accepted both toggle values on a paused image under distinct
profile revisions. The fixed and disabled profile runs and the HLG, FEL,
LLDV, scaled HDR10, and HDR10+ source runs submitted zero future samples.
The G5 received HDR10 for the HDR10+ source. Direct A/V synchronization and
native HDR10+ output were outside these measurements.
