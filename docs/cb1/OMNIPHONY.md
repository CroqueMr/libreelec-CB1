# Omniphony in LE × CB1

This is an experimental, opt-in audio path for Generic x86-64 GBM. The upstream [Omniphony project](https://github.com/mgth/Omniphony) supplies the renderer. The LibreELEC package pins a local fork of that repository. Changes to the engine are in its own history. There is no dependency on another distribution's Omniphony port.

## Using it

1. Keep Kodi as the default in System → Audio for the existing decoder and passthrough policy. In a seekable film, choose Speakers or Headphones from Quick Switch or the playback audio menu. The player reopens audio at the current position. Only an explicit default action changes the next film. Choosing Kodi returns to its normal audio path. Passthrough cannot carry the local PCM processing.
2. Open Player Info → Signal Analyzer → Omniphony. OK expands the audio view. Back collapses it, then returns to Player Info. Object count means audible objects in the current rendered block. The projections are indicative. They do not measure the acoustic field in the room.
3. In CB1 Studio use Audio → Omniphony independently of the picture profiles. The movie and default buttons have different scopes. The rendering tab includes advanced settings. Diagnostics are also available in the shared Kodi log. The System page reads the renderer version from the loaded library alongside both NScale versions.
4. For a personal SOFA file, place headphones.sofa or room.sofa in special://profile/omniphony/ before selecting it. A BRIR includes its own room. Personal sets need separate listening tests.
5. For measurements, stop playback, select a matching 2.0, 2.1, 5.1 or 7.1 PCM output and set a safe listening volume before starting. Reset manual delays, gains and bass management first. Select a 48 kHz microphone and input channel under Room correction. Optionally install microphone.txt in the same profile directory. Check the device, volume and layout again at confirmation. Source level alone cannot guarantee a safe sound pressure level.
6. Stay on the measurement screen. Stop in Kodi, a playback request, a change of device, an audio discontinuity or an expired control session interrupts the trial. A stereo idle GUI can be accepted before confirmation. AudioEngine must actually negotiate the expected multichannel PCM endpoint before any sweep. The first release of this workflow covers a single position. The subwoofer is measured separately. Automatic alignment and FIR design exclude the LFE.
7. Review the proposed gains, delays and predicted response. Only explicit Apply saves a bank for the next speaker stream. Stop playback to restore the previous correction in the same session within 15 minutes. A Kodi restart or a different login loses the temporary undo. Export important filters before editing. A measured input and the predicted result are different from a second acoustic measurement.
8. The live analyzer aligns block telemetry to accepted audio and the reported sink queue. A 10 ms bucket retains peaks and sample-weighted RMS. Normal movie playback follows the sink until the final buffered frames have been presented, when the player is still active. External HDMI, receiver and display latency are unknown. This is a monitor of the render path, not acoustic feedback. A missing or incompatible library falls back to native Kodi. Select Kodi explicitly before removing the package if the previous selection should not return after reinstall.

## Music

Kodi keeps its original music path until you choose a different **Music audio renderer**
in **Settings → System → Audio**. The movie default is independent. With playback
stopped, choose **Music** under **Audio rendering** in CB1 Studio. During playback
Quick Switch changes the current PAPlayer session. Use the separate default action
to keep the choice. CB1 Remote includes a music library and queue controls.

PAPlayer owns decoding, ReplayGain, fades and the playlist clock. The renderer
processes decoded PCM before interface sounds. It cannot recover encoded objects
from PCM. Passthrough stays with Kodi. Speakers use correction for the negotiated
layout and output device. Headphones bypass speaker filters.

For a gapless album, turn off crossfade. Tracks with compatible output formats
share one running renderer. A change of sample rate or layout can reopen HDMI.
**Best match** lets Kodi follow supported source rates. **Optimized** may keep a
compatible rate. Check the source and output rates separately in CB1 Studio.
A displayed rate or container depth cannot establish bit-perfect playback.

For a receiver that handles its own bass management, choose **2.0**. Choose **2.1**
only for a discrete LFE output. On HDMI, stereo bass redirection requires both an
LFE allocation and a multichannel LPCM descriptor for the rate. Stereo sources
use an 80 Hz fourth-order Linkwitz–Riley crossover. A discrete LFE input bypasses
the split. Automatic alignment excludes the subwoofer. Check the crossover and
subwoofer level on the actual system.

## Omniphony Monitor

Choose **Omniphony Monitor** in Quick Switch, the Kodi audio settings, CB1 Studio or CB1 Remote to see the scene and meters while Kodi handles playback. Switching between Kodi and Monitor keeps the same decoder and audio output. Kodi remains the default.

For PCM, the meters follow Kodi's mix. For passthrough, Monitor analyses a copy of the encoded audio after Kodi applies its DialNorm settings. The 3D view shows objects when the decoder exposes them. The selected reference room (7.1 by default) estimates speaker levels. Your receiver determines the final speaker output.

## Gain, output and monitoring

In CB1 Studio, open **Audio → Omniphony → Gain and dynamics**. Each output
has its own settings. Start at 0 dB. Saving master gain or automatic
reduction updates the active renderer at the next audio packet. Reduction
reacts **after** a clipping event, so the first peak can clip. The gain
stays reduced until a new gain is set or the stream reopens. DialNorm
and Dolby compression take effect at the next stream open when the
decoder supplies the metadata.

- **Stereo speakers** use Kodi's 5.1 to 2.0 downmix. Centre mix belongs
  to the current movie. Left and right trims and delays act after the
  downmix. Enable the link to edit both together.
- **5.1 and 7.1** have independent speaker positions, crossovers and
  spatial settings. FIR can add about 100 ms of processing latency.
  Kodi removes the priming samples and drains the tail. Manual channel
  delays can extend the tail. Recheck room correction after moving speakers.
- **Headphones** start in Direct mode. The listener and objects appear
  without an array of virtual speakers. Virtual speakers use the saved room.
  A measured BRIR uses its own emitters and replaces the synthetic reflections
  and reverb. Tracking controls require a sensor.

In Speaker layout, choose a preset or edit the room dimensions and positions.
A front-only room such as 3.0 or 3.1 folds side and rear objects onto the
available speakers. A separate LFE track needs an LFE output in that layout.
Choose 3.1 to keep it. A Monitor layout changes the analysis view and leaves
the channel count negotiated by Kodi alone.

In Kodi, expand the Omniphony panel with **OK**, then use **Left/Right**
to reach **Levels and gain**. Compare the configured gain with the
applied gain, check peaks, headroom and clipping, and follow 10 seconds
of peak and RMS history. Studio shows 30 seconds. The stereo meters
switch to the downmix once ActiveAE reports samples. The clip counter
belongs to the renderer. These readings cannot detect clipping in the
receiver or measure acoustic output.

## Checking a measurement

For Linux capture, Companion uses CPAL 0.18.2 with ALSA 0.11. The device identifier is used to reopen the selected input. Enumeration probes recording support per device. A playback-only plugin cannot hide the remaining microphones. Where the advertised range permits it, capture requests two 50 ms periods. The device can negotiate a different size. This setting does not affect film playback.

Discontinuous, repeated and backwards capture timestamps are refused. The existing 5 ms tolerance on positive intervals is unchanged. Check the shared Kodi log for the capture flags. A queue overflow, an invalid sample, a timing gap and a stream error require different checks. A refusal preserves the previous filter bank. Stop playback and restore a stable device before trying again.

## Source ownership

| Source | Local delta | Upstream disposition |
| --- | --- | --- |
| [mgth/Omniphony](https://github.com/mgth/Omniphony/tree/4ef617c0d8443355c010df78a18009866eb96963) | Host PCM, local object metering, FIR validation, preloaded binaural DSP, diagnostics, local measurement and head tracking ABI | Candidate generic changes. Keep separate from Kodi and packaging. |
| [harletty-bridge](https://github.com/harletty/harletty-bridge/tree/9166d11fa079b7874bffdafdff2722b5be5f848b) | Raw end-of-stream handling and opt-in JOC timing | Candidate codec changes. Verify against original elementary streams before submission. |
| [Omniphony Companion](https://github.com/mgth/omniphony-companion/tree/ef4351b1d68bf1755d6642427a2cd346b3765d98) | ALSA input timing, optional desktop backend and local measurement client over inherited pipes | Separate generic CLI work from integration policy. No new listening service. |
| xbmc | Player codec, ActiveAE measurement lease, movie scope, overlays, HTTP methods and CB1 Studio | CB1-specific |
| LibreELEC × CB1 | Package recipes, fixed configuration, skins, translations, contract tests and pins | Integration only |

The [renderer fork](https://github.com/CroqueMr/Omniphony/pull/1) and [Kodi integration](https://github.com/CroqueMr/xbmc/pull/298) are pinned by commit and SHA-256 in their package recipes.

## Parity and evidence

| Capability | State | Boundary or reference |
| --- | --- | --- |
| Dolby Digital, E-AC-3 JOC, TrueHD and DTS | Tested on fixtures | Raw bridge samples and JOC playback. A short TrueHD fixture does not establish full Atmos support on every disc. |
| Conventional channel audio | Tested in Kodi VM | PCM, FLAC, AAC, Opus and WMAv2 output counts against the same FFmpeg build. |
| DTS:X, HRA, MA, Auro-3D | Unverified | Requires identified, authorised media and reference output. |
| IAMF and Eclipsa | Raw IAMF LPCM bridge tested | Stream descriptors and split audio units are covered in the digital host. This does not deliver presentation descriptors from the Kodi demuxer. Container playback remains unverified. |
| 5.1, 7.1, speaker gain and delay, crossover, FIR | Tested digitally | Verify real output order on the selected receiver. Manual tuning follows layout. Correction also binds to the negotiated route. |
| Binaural, SOFA and BRIR | Tested digitally | Impulse and timing tests. Speaker layouts remain limited to the supported channel sets. |
| Head tracking | Synthetic Sony poses through the packaged helper | Verify BLE, real sensor orientation and motion-to-ear latency on hardware. |
| Room correction | Virtual microphone and file import | Validate an actual USB microphone, playback level and receiver. Multiposition and full subwoofer workflows remain external. |
| Player Info, Quick Switch, Remote, diagnostics and CB1 Studio | VM and browser | Browser viewport tests include mobile widths. Real mobile devices and AV receivers remain unverified. |
| Custom scripts, offline rendering and advanced authoring | External | Use the official tools separately. No arbitrary script or path is accepted from a web client. |

### Optional head tracking

CB1 Studio shows the loaded Omniphony version next to NScale in System. The local
host extensions use ABI 0.18. Head tracking is off by default. Choose a sensor
in headphone settings and reopen playback. Only the installed binaural stream
requests the helper. Sony expects a local pose source. Waves Nx requires a
compatible Bluetooth device. Neither an app nor a sensor is bundled.

In the 3D scene, the listener wears headphones whenever binaural playback
is active. The arrow shows the current direction only while tracking is
receiving valid poses. If the sensor stops reporting, the arrow disappears
and the headphones remain visible. Speaker playback shows the listener alone.

Recenter applies to the current stream only. A stale pose, a missing helper
or a busy port must not interrupt headphone playback. After an automatic
fallback to native PCM, the renderer releases the helper. Diagnostic events
use the shared Kodi log. The 3D view is read-only and its count represents
active objects. Meter timing tests do not measure motion-to-ear latency.

On every upstream update review changes to codecs, available speaker maps, ABI, measurement schema and latency. Run the host fixture tests, controller and UI scenarios and compare the resulting channel maps, timing and available features. Treat an unclassified change as pending review.
