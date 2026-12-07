# CB1 Studio

This guide covers the [CB1-R2.0.0](https://github.com/CroqueMr/libreelec-CB1/releases/tag/R2.0.0).

CB1 Studio is the browser interface for configuring picture processing in LibreELEC × CB1. Kodi owns playback, saved profiles and display output. The browser connects to the Kodi device on your network.

## Connect

1. In Kodi, open **Settings → Player → CB1 Profiles & Studio** and turn on **Activate CB1 Studio**.
2. Follow the Kodi prompts to set a password. Open **Connection URL** to see the address of the device.
3. On a device on the same network, open the displayed address and enter the password. The Studio sign-in form asks for the password only.

Studio starts disabled. **Change password** in the same Kodi settings group lets you reset access if you forget the password. It uses Kodi's authenticated web server. A changed server password also affects other clients using those credentials. Use **Sign out** to end a browser session or turn off **Activate CB1 Studio** in Kodi to disable Studio access. Existing saved profiles remain usable from Kodi.

## Profiles and Live Edit

1. Open **Profiles → New profile** and choose one of four routes from source to output (SDR → SDR, SDR → HDR, HDR → SDR or HDR → HDR). On compatible circuits, HDR includes HDR10, HDR10+, HLG and Dolby Vision.
2. Choose a base mapping and add adjustments. Use **Tone mapping**, **Luminance**, **Color** and **Calibration & CLF** to edit the profile. A conversion preset can establish the source-to-display mapping. Subsequent adjustments shape that result.
3. Choose up to two saved reference profiles to compare with the editable profile. You can compare the curves and select which profile Onscreen displays where supported.
4. Play a video on a compatible route and choose **Start live edit**. Use **Original** and **Adjusted** to compare in Onscreen. Save the profile or use **Save as new** to retain the edit.

Onscreen can show the currently presented image during compatible playback and provides play, pause and seek. Its browser image is an SDR preview. The graph uses nits on each axis. A frame peak can appear when a matching sample is available. It represents sampled content luminance for the presented image.

The playback header shows the source, effective circuit, applied profile and output. For example, Master Reference can fall back to HDR10 Rendering on a projector whose EDID has no Dolby Vision. Assign the profile to the effective circuit. If Live Edit is disabled, use the reason shown by Studio to check the route, display or playback state.

## Assign profiles

Open **Circuit Profiles** in Studio or **Circuit profiles** under **CB1 Profiles & Studio** in Kodi. Both edit the same assignments. **Fixed** assigns a profile for that circuit. **By mastering peak** selects a profile using the declared mastering peak when the movie opens. The chosen profile stays active for that title. Quick Switch can select a compatible profile for the current video.

Choose **None** to clear an assignment. The **Processing profiles** toggle bypasses assigned profiles while keeping saved assignments. Adaptive HDR legacy circuits apply their existing processing and do not accept profiles. Profiles are currently unavailable on the HDR10, HDR10+ and HLG conversions that produce Dolby Vision.

## Logs and system

- **Playback Settings** contains settings shared with Kodi. **Display** shows the connected display, EDID and reported format support.
- **Logs** shows the raw current or previous Kodi log. You can copy it, download it or create a share link. Check what the log contains before sharing the link. [Diagnostics](DIAGNOSTICS.md)
- **System** shows the installed build, engine details and available components, including NScale when installed. It can restart the device and, on signed builds with the updater provisioned, check for updates, display release notes and install an authorized version. [Software update](SOFTWARE-UPDATE.md)

Studio starts with Kodi's language. Select a different browser language from the sidebar.

[Video Analyzer and Onscreen API](STUDIO-API.md).
