# Playback diagnostics

Set **CB1 log detail** under **Settings → System → Logging** at Standard level or
higher. **Beta extensive** is the default. It includes **Enhanced** diagnostics
and render queue details on buffer timeouts.
**Normal** keeps warnings, errors, output selections, fallbacks and key playback
events, while reducing renderer counters, periodic health reports and other
diagnostic detail. The setting takes effect immediately and is independent of
Kodi's debug and component logging settings.

`DVBRIDGE_DIAGNOSTICS=0` disables the supplement for developer builds.

## Black screen after stopping playback

Use **Enhanced** or **Beta extensive**. Play the affected file once, stop it,
then leave the menu idle for at least six seconds before collecting Kodi's log.
Keep the TV on the same input. Include the menu output format, the refresh rate
setting and whether the display still indicated Dolby Vision. Debug logging is
optional.

Group the `CB1 HDMI transition` records by `session`. The GBM renderer takes
up to five snapshots per playback, outside the ordinary line budget.

| Phase | Observation |
| --- | --- |
| `before` | First render tick on opening the file |
| `video` | First accepted video presentation |
| `stop` | First render-side observation of playback ending |
| `menu-1s`, `menu-5s` | First ticks at least one and five seconds after output returns to the GUI |
| `restore-timeout` | Restoration still pending after five seconds, if render ticks continue |

A new file supersedes pending observations. A seek does not restart them.
**Normal** retains the final summary and reports anomalies during recovery.

Check the connector, EDID blob, link, CRTC, active mode and HDR/DV state
together. An EDID blob ID can change when identical data is republished.
`gui` is the effective GUI choice and `requested_gui` is the saved preference.
An active DV signal is expected on a DV menu. The SDR menu checks flag
residual DV or HDR state. On NVIDIA, `nv_vsif_kind` describes the exposed
metadata blob. Native LLDV can use `active_lldv` without that blob.

`max_bpc` is a ceiling. `source=readback` identifies driver readback and
`source=programmed` identifies the programmed output. Missing properties stay
explicit. These observations describe the host. A TV can still show a black
screen even if all reported properties have returned to their menu values.

## Playback stutter

To investigate playback stutter when an overlay opens, select **Enhanced** and
enable Kodi's **Enable debug logging** under **Settings → System → Logging**.
The `CB1 overlay` summary reports the first and slowest calls for Player Info
refresh and GUI draw, plus peak times for composition, presentation, DRM
submission and fence polling. These are wall-clock call durations. The
`CB1 render buffer timeout` line reports the wait time, the last published
render buffer counts and the playback counters. `opened_ms` and `now_ms`
use the same monotonic clock. Disable debug logging after reproducing the issue.

For an issue, attach `kodi.log` with the build version, exact CPU/GPU, display,
HDMI connection chain, source format and selected mode. For 3D, include the source
layout and selected output mode. Distinguish visible stutter, reported drops,
skips and timing warnings; they do not necessarily describe the same event.

The shared budget permits 24 ordinary lines per sliding 30-second playback window.
The first failure and final summary have one exemption each. Lines are bounded to
1 KiB including space for Kodi's normal prefix; suppression and truncation counts
are reported. Pause and disabled Dolby Vision do not trigger waiting warnings.

| Fact | Meaning |
| --- | --- |
| DV property absent / zero / one / unknown | Separate states of the cached DRM property inventory |
| Request, test, commit | Separate transaction stages; a successful test is not an accepted commit |
| Accepted commit cache | Software state, not a measurement of the physical HDMI signal |
| Maximum bpc | Requested ceiling, not measured cable encoding |
| FEL presented | Filter/backend of an accepted reconstructed frame; selection alone is not execution |
| Backend unscoped | Graphics callback has no proven source-frame association |

Capability caches refresh after an accepted same-size frequency transition. This
does not force 60 Hz or establish the cause of a particular 120 Hz cold-start report.
Unknown connection generation and link type remain unknown.

NVIDIA signal diagnostics include the accepted vendor InfoFrame blob and
dithering state. These are cached accepted properties, not HDMI measurements.
The framebuffer format can be RGB8 for the DV tunnel or half-float for HDR10;
framebuffer precision does not establish wire depth. NVIDIA wire depth remains
queried from the accepted per-head driver state where available, not measured
on the HDMI cable. No total-GPU or NVDEC percentage
is substituted for an unavailable per-client rendering counter.

For AMD output-format investigations, run `pastekodi -c` during steady playback,
not after stopping. Its `amdgpu_current_stream` entries report the selected DC
stream's pixel encoding, component depth (`bpc=0` means unknown), colorspace,
range and signal type from a single locked snapshot. The accompanying DRM state
identifies the active CRTC and connector. An inactive CRTC returns a read error;
missing debugfs or an unavailable snapshot is not evidence for RGB or YCbCr.
These values describe the driver's selected stream, not a measurement of HDMI
wire packing, actual InfoFrame transmission or TV processing. Compare HDR10+
and HDR10 at the same resolution and refresh rate, with the same overlay.

The kernel collector reports open/read errors, overruns, relevant-message counts
and whether the retained cursor was drained. `requested_from_boot_us` is the
requested window start. `coverage_scope=retained-cursor` and
`history_before_cursor=unknown` do not guarantee complete historical coverage of
the preceding 60 seconds. Silence is not proof that no earlier event occurred.
