# CB1 Studio analysis API

The Studio browser uses `POST /cb1/api` on the same origin as `/cb1/`. The request uses `Content-Type: application/json`, a Studio session cookie and `version: 1`. Playback and display state belong to Kodi. Use `studioState` to discover the current presentation identity and source/output formats.

## Video Analyzer

Fetch new measurements from the current playback context.

```json
{"version":1,"op":"videoAnalyzer","seq":"0","rgb":"both"}
```

| Request field | Meaning |
|---|---|
| `seq` | Required sequence cursor. Start at `"0"`, then carry the last returned `seq`. |
| `rgb` | Optional. Use `"input"` or `"output"` when the two RGB plots use the same domain. Use `"both"` when the waveform and CIE plot use different domains, or when the CIE plot needs an input fallback. Omit this field for luminance history without RGB raster data. |
| `picture` | Optional frame identifier from `capture`. Requests the clipping mask for that exact picture when a matching sample is available. |
| `freeze` | Optional Boolean. Requires `picture`. `true` asks for the retained scope for that picture. An expired picture can return a response without a matching scope or mask. |

The supported RGB selections are closed. Unsupported values, incorrect types and extra fields in this operation return HTTP 400. An accepted request can return partial data while rendering starts or a selected transport offers only one measurable bank.

### Scope response

- `seq` advances the history cursor. Use `generation`, `stream`, `selectionRevision`, `id` and `profileRevision` together to identify the presentation context. `id` is the effective processing profile. Studio serializes the 64-bit identifiers as decimal strings to preserve precision.
- `history` contains new samples with `picture`, `seconds` on the playback timeline, and `peak`, `output` and `dtm` in cd/m² (nits). A negative luminance marks an unavailable measurement. `dropped` and `skipped` are cumulative video counters. Use deltas within a single playback run.
- `input` and `output` are optional independent scopes. Each has `peak` and `mean` in nits. `histogram` contains 64 counts. The first bin represents black, followed by 63 logarithmic bins covering 0.001 to 10,000 nits. `waveform` contains 80 PQ luminance rows by 64 horizontal columns in row-major order. The browser labels the SDR waveform in IRE and the HDR waveform in nits.
- A scope can include `rgbWidth`, `rgbSamples` and `rgbToXyz`. The Base64 raster contains little-endian 32-bit words. Zero marks an unsampled cell. Subtract one from each nonzero word before unpacking 10-bit PQ values from bits 0–9 for red, 10–19 for green and 20–29 for blue. `rgbToXyz` is an optional row-major 3×3 matrix for the linear RGB primaries of that bank. Use this matrix to compute CIE 1931 xy when present.
- The output scope may also provide `limit` in nits. `clipping` describes a matched frame and includes its `picture`, `width`, `height`, `valid`, `highlights`, `shadows` and raster `cells`. Rows start at the bottom of the picture, in GLES raster order. Each cell uses `0` for unmarked, `1` for estimated highlight clipping and `2` for estimated shadow clipping. An output bank describes engine-side measurements. TV-Led panel behavior is outside the scope of these measurements.

The browser polls only while the analyzer is open, visible and matched to the current Editable or reference presentation. Keep one request in flight. Kodi stops producing analyzer-only measurements shortly after polling ceases. Clear cached measurements on a context change, and compare the mask picture to the displayed JPEG before drawing it.

## Onscreen capture

```json
{"version":1,"op":"capture","framePeak":true}
```

A successful response carries an SDR JPEG data URL in `image`, its dimensions up to 960×540, the presentation context and a `picture` identifier. `framePeak` asks for available input, source and output nits and any dynamic peak values associated with that picture. `gpuPreview: true` confirms that the preview color conversion completed on the GPU. JPEG encoding and HDMI transport are independent of this receipt.

Studio schedules the GPU path every 500 ms after receiving a matching GPU preview. The CPU or unconfirmed path uses 800 ms. Requests are skipped when the browser tab is hidden, the editor has no matching picture or Freeze holds the preview. `capture-busy` and `capture-unavailable` are transient conditions. Consumers should keep the last matching image and wait for the next eligible capture. The analyzer history can advance faster than JPEG delivery.
