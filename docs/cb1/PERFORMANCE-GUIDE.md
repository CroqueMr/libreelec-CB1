# Image quality and performance

## Reference vs Master Reference

Both TV-led paths reconstruct applicable FEL and forward display-management metadata. Master Reference uses exact source-domain integer arithmetic and dedicated FEL filters for its admitted source formats. Reference uses a lighter reconstruction recipe. [Master Reference contract](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/MASTER-REFERENCE.md) · [Reference algorithm](https://github.com/CroqueMr/CB1/blob/10b8a83944be871e8973dbcaf7f8b93a69e3d4bb/docs/ALGORITHMS.md#dolby-vision-reference)

On the Ryzen 5 7430U with **Beta5 Debug**, the circuit then named **Standard** reduced graphics-engine busy time by **34% on Avatar** and **50% on 1917**. Both matched measurement windows reported zero missed presentations. These figures describe the two measured excerpts at 23.976 fps on the historical build. The report includes unamplified crops, amplified difference maps, per-component errors and raw measurements. [Matched comparison](../reports/master-reference-vs-standard-2026-10-21.md)

## Video upscalers

The video upscaler has independent settings for 1080p and above and below 1080p. Both offer the same filters across SDR, HDR, HLG and Dolby Vision, independently of the selected playback circuit. With the verified NScale bundle installed, a new profile defaults to **CB1 NScale Fast** for both resolution ranges; without it, **Kodi default** remains the default. Existing explicit settings are preserved. Scaling is applied only when enlargement is needed, and Player Information reports the filter actually used.

| Filter | What it does | Median GPU time, film / animation |
| --- | --- | --- |
| Kodi Default | Keeps the normal Kodi selection. Bilinear was effective on this test setup. | 0.83 / 0.85 ms |
| Lanczos | Uses a windowed sinc filter for sharper detail. | 7.22 / 7.23 ms |
| FSR 1 EASU | Enlarges the image with edge-adaptive spatial sampling. | 5.07 / 5.07 ms |
| FSR 1 EASU + RCAS | Adds contrast-adaptive sharpening after the EASU pass. | 6.80 / 6.85 ms |
| FSRCNNX x2 | Uses a convolutional shader for 2× enlargement. | 24.51 / 24.70 ms |
| Anime4K Fast | Uses a lightweight CNN upscaler aimed at animated edges and detail. | 28.91 / 30.38 ms |

The **Ryzen 5 7430U SDR scaling comparison** uses matching 1080p-to-4K crops from *Tears of Steel* and *Sintel*. These are GPU render timings for the scaling comparison. Decode, subtitles and display are outside the timings. The PDF includes P95 and the exact crop coordinates. Blender Foundation film stills are credited in the report under CC BY 3.0. [PDF with same-position crops and timings](../reports/upscaler-comparison-amd.pdf)

### CB1 NScale and NScale Fast

NScale is the separately licensed neural upscaler included in the official R1.3.0 distribution image. NScale prioritizes faithful reconstruction; NScale Fast reduces GPU cost and is the recommended starting point on integrated graphics. The generic external-upscaler interface is open source; the private runtime and model assets are not included in this repository.

The [interactive comparison](https://croquemr.github.io/CB1-NScale-Comparison/) provides synchronized crops and performance measurements from the same film and animation frames. Its measurements are separate from the historical AMD shader table above.

In the R1.3.0 qualification, NScale Fast held 24 fps with 720p and 1080p inputs on both Intel N100 and Ryzen 5 7430U, and 60 fps on the tested Ryzen. Full NScale is more demanding and does not run in real time on the N100 in the measured 1080p cases. Even Fast may exceed the N100's GPU budget at 60 fps. Actual load depends on source geometry, output resolution, frame rate, circuit and GPU. Switching shaders during a film may briefly cause skips while the new filter is prepared. These are measured examples, not throughput guarantees.

[CB1 NScale repository](https://github.com/CroqueMr/CB1-NScale) · [Published R1.3.0 qualification](https://github.com/CroqueMr/libreelec-CB1/releases/tag/R1.3.0) · [Live selection and defaults](PLAYBACK.md#geometry-scaling-and-display-modes).

The **FEL upscaler** is a separate stage. It resamples the enhancement layer before reconstruction. Master Reference retains its dedicated FEL reconstruction filters when the final picture is enlarged with a video upscaler. [FEL visual comparison](FEL-UPSCALING.md)

## SDR conversion headroom

CB1-R1.2.0 adds SDR-to-HDR10 and SDR-to-Dolby-Vision GPU rendering. The 24 fps film test on N100 and Ryzen 5 7430U passed with the playback controls moving; AMD Dolby Vision skips fell from 10 to zero in the measured window. These are short matched tests, not universal throughput guarantees. The N100 remains GPU-limited on the tested 4K60 converted SDR patterns with on-screen controls. Native SDR remains available.

## Hardware reference points

The Ryzen 5 7430U is the reference system for the AMD playback and upscaling measurements. Use the following integrated graphics as reference points for the tier with more headroom for conversions.

| Processor | Integrated graphics |
| --- | --- |
| AMD Ryzen 3 7330U | Radeon Vega 6, six graphics cores at up to 1.8 GHz |
| Intel Core i3-1315U | Intel UHD Graphics, 64 execution units |
| AMD Ryzen 5 7430U | Radeon Vega 7, seven graphics cores at up to 1.8 GHz |

[AMD Ryzen 3 7330U specifications](https://www.amd.com/en/products/processors/laptop/ryzen/7000-series/amd-ryzen-3-7330u.html) · [Intel Core i3-1315U specifications](https://www.intel.com/content/www/us/en/products/sku/232136/intel-core-i31315u-processor-10m-cache-up-to-4-50-ghz/specifications.html) · [AMD Ryzen 5 7430U specifications](https://www.amd.com/en/products/processors/laptop/ryzen/7000-series/amd-ryzen-5-7430u.html)

In PassMark G3D, the 7330U scored **1,693** against **2,270** for the 7430U, about **25% lower** in that dataset. Playback performance varies with the system, memory configuration, native HDMI path, source and selected circuit. [7330U graphics results](https://www.videocardbenchmark.net/gpu.php?gpu=Ryzen+3+7330U+with+Radeon+Graphics&id=4875) · [7430U graphics results](https://www.videocardbenchmark.net/gpu.php?gpu=Ryzen+5+7430U+with+Radeon+Graphics&id=5948)
