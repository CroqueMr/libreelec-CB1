# R2.2.0 DTM look-ahead

The first experiment targets HDR10 Native with an active dynamic profile on the
Ryzen 5 7430U at 2160p23.976/24. It uses progressive P010 VAAPI surfaces on the
ordinary GLES path. The current Dolby Vision, LLDV, HDR-to-SDR conversion and
upscaler paths have their own rendering constraints and stay on their existing
timing.

## Experiment

Set the Kodi process environment variable `CB1_DTM_LOOKAHEAD_FRAMES` to `2`, `4`
or `6`. An unset variable (or `0`) is the reference run. The value caps how many
positions ahead the renderer can sample. A short queue may provide less lead.
At 24 fps the three limits represent 83, 167 and 250 ms of source material.

Kodi uses its existing presentation queue. One asynchronous readback at a time
samples the original video into a target of at most 128 × 72 pixels. The
measurement applies to its own decoded serial and PTS. A seek or selection
revision change invalidates pending measurements. When the GPU or queue falls
behind, the existing causal sampler keeps running. An isolated bright frame uses
its own curve without resetting scene state, when the adjacent measurement is
available. Output still uses one tone curve.

The experiment stays opt-in until AMD qualification. It shares the playback
clock, audio path, output mode and buffer budget of the reference run.

## AMD qualification

- Compare 0, 2, 4 and 6 on identical clips and profiles. Use a frame-numbered
  4K24 HDR10 clip with bright-to-dark and dark-to-bright cuts, a smooth fade,
  and single-frame and sustained highlights. Repeat for both dynamic bases.
- On the first frame after each cut, compare the selected peak and the rendered
  highlights. Verify that a single-frame flash does not shift the following
  dark frame. Compare timed sample coverage, displayed drops and skips, and p95
  GPU time. Use the smallest depth that consistently improves cut timing
  without adding steady-state drops.
- Repeat with subtitles, pause and resume, long forward and backward seeks,
  and a live profile change. Check audio sync in PCM and passthrough. Test a
  short-queue or slow-source case to verify the causal fallback.
- Run a short pass with no profile, a fixed profile, HDR-to-SDR conversion,
  Dolby Vision FEL and LLDV to check eligibility and playback. Intel timings
  are informational. Projector compensation is a separate lot.
