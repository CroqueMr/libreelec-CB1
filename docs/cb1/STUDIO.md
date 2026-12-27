# CB1 Studio

This guide follows the [R2.3.0 source integration](SOURCES.md).

CB1 Studio is the browser interface for configuring picture processing in LibreELEC × CB1. Kodi owns playback, saved profiles and display output. The browser connects to the Kodi device on your network.

## Connect Studio and Remote

1. In Kodi, open **Settings → Player → CB1 Studio & Remote** and turn on **Activate CB1 Studio & Remote**. Both interfaces are off by default.
2. Follow the prompts to set a password if needed. Kodi shows two addresses under the switch. **CB1 Studio** opens the editor at `/cb1/`. **CB1 Remote** opens the remote control at `/cb1/remote/`.
3. Open Remote directly on a trusted local network. Anyone on that network can use the remote controls, including LG TV controls if enabled. Studio asks for the password when you open the editor. Use the menu at the top to switch between the two pages in the same browser.

**Change password** updates the Kodi web server password for Studio and other clients that use it. **Sign out** ends the Studio session. Turning off the switch disables both pages and LG automation, including the keyboard shortcut. It keeps saved profiles and TV pairing details.

If Kodi shows **Web server unavailable**, check **Settings → Services → Control**. Both **Allow remote control via HTTP** and **Require authentication** must be on. Check the addresses again after changing the port or network.

## Optional LG TV control

In Remote, open **Settings → Control an LG TV**. Choose **Find a TV** or enter the TV's local IP address. Select the TV and accept the pairing request on its screen. Select the HDMI port connected to Kodi. For wake-up, enter the TV's MAC address and enable Wake on LAN on the TV. Power sync and **Win + H** are optional.

The picture controls depend on what the TV reports for the current input and picture mode. During audio passthrough Kodi cannot adjust the volume. Use the paired TV if it controls the sound, or adjust the receiver directly.

## Profiles and Live Edit

1. Open **Profiles → New profile** and choose one of four routes from source to output (SDR → SDR, SDR → HDR, HDR → SDR or HDR → HDR). On compatible circuits, HDR includes HDR10, HDR10+, HLG and Dolby Vision.
2. Choose a base mapping and add adjustments. Use **Tone mapping**, **Luminance**, **Color** and **Calibration & CLF** to edit the profile. A conversion preset can establish the source-to-display mapping. Subsequent adjustments shape that result.
3. Choose up to two saved reference profiles to compare with the editable profile. You can compare the curves and select which profile Onscreen displays where supported.
4. Play a video on a compatible route and choose **Start live edit**. Use **Original** and **Adjusted** to compare in Onscreen. Save the profile or use **Save as new** to retain the edit.

Onscreen can show the currently presented image during compatible playback and provides play, pause and seek. Its browser image is an SDR preview. The graph uses nits on each axis. A frame peak can appear when a matching sample is available. It represents sampled content luminance for the presented image.

The playback header shows the source, effective circuit, applied profile and output. For example, Master Reference can fall back to HDR10 Rendering on a projector whose EDID has no Dolby Vision. Assign the profile to the effective circuit. If Live Edit is disabled, use the reason shown by Studio to check the route, display or playback state.

## Dynamic tone mapping

Select **Source to display** to see the mapping together with the adjustments. **Adjustments only** isolates the changes made on top of the base. During compatible playback the live curve follows the scene. The **Input peak** control follows the title during playback. Set the display target in **Base mapping**.

| Profile | Dynamic base choices |
| --- | --- |
| HDR → HDR | Libplacebo Compression, CB1 Compression, CB1 Adaptative HDR, CB1 Expansion |
| HDR → SDR or SDR → SDR | Libplacebo Compression, CB1 Compression |
| SDR → HDR | Fixed conversion and custom expansion options |

Use **Speed** to tune how quickly compression follows a change in brightness. **Simulate peak** lets you explore the curve without changing the playing title. The CB1 Adaptative HDR preset is distinct from selecting a legacy circuit.

Expand **Video Analyzer** to inspect the histogram, luminance history, waveform and chromaticity for the current selection. Use **Freeze** to hold a sample for inspection, then **Live** to resume. The analyzer can show the sampled picture peak while the graph shows the peak used for mapping. See the [measurement definitions](STUDIO-API.md).

## Assign profiles

Open **Circuit Profiles** in Studio or **Circuit profiles** under **CB1 Studio & Remote** in Kodi. Both edit the same assignments. **Fixed** assigns a profile for that circuit. **By mastering peak** selects a profile using the declared mastering peak when the movie opens. The chosen profile stays active for that title. Quick Switch can select a compatible profile for the current video.

Choose **None** to clear an assignment. The **Processing profiles** toggle bypasses assigned profiles while keeping saved assignments. Adaptive HDR legacy circuits apply their existing processing and do not accept profiles. For Dolby Vision conversions, match the input and output families shown for the active circuit. A profile association on a TV-led circuit can update the outgoing Dolby Vision metadata. The player handles the mapping on LLDV routes.

## Logs and system

- **Playback Settings** contains settings shared with Kodi. **Display & output settings** shows EDID capabilities and the output controls shared with Kodi.
- **Logs** shows the raw current or previous Kodi log. You can copy it, download it or create a share link. Check what the log contains before sharing the link. [Diagnostics](DIAGNOSTICS.md)
- **System** shows the installed build, engine details and available components, including NScale when installed. It can restart the device and, on signed builds with the updater provisioned, check for updates, display release notes and install an authorized version. [Software update](SOFTWARE-UPDATE.md)

Studio starts with Kodi's language. Select a different browser language from the sidebar.

[Video Analyzer and Onscreen API](STUDIO-API.md).
