/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <libplacebo/cb1_processing.h>
#include <assert.h>

static void check_spline(void)
{
    struct pl_cb1_hdr_mapping curve = {
        .target_peak = 500, .source_peak = 4000, .mode = PL_CB1_BASE_DYNAMIC_LIBPLACEBO,
        .dynamic = {.strength = 1, .fallback_peak = 6000, .scene_average = 125},
    };
    assert(pl_cb1_hdr_mapping_valid(curve));
    assert(fabsf(pl_cb1_hdr_mapping_sample(curve, 1000)-253.56f)<.15f);
    assert(fabsf(pl_cb1_hdr_mapping_sample(curve, 4000)-500)<.03f);
    assert(pl_cb1_hdr_mapping_sample(curve, 4000)==pl_cb1_hdr_mapping_sample(curve, 6000));
    const float original = pl_cb1_hdr_mapping_sample(curve, 1000);
    curve.dynamic.scene_average = 400;
    assert(fabsf(original-pl_cb1_hdr_mapping_sample(curve, 1000))>1);
    curve.source_peak = 300;
    assert(pl_cb1_hdr_mapping_sample(curve, 150)==150);
    curve.source_peak = 0;
    assert(pl_cb1_hdr_mapping_sample(curve, 600)==
           pl_cb1_hdr_mapping_sample((struct pl_cb1_hdr_mapping){
             .target_peak=500,.source_peak=6000,.mode=curve.mode,
             .dynamic={.strength=1,.fallback_peak=6000}},600));
    struct pl_cb1_scene_peak detected={0};
    uint32_t bins[PL_CB1_DYNAMIC_BINS]={0};
    bins[80]=128; bins[125]=32;
    pl_cb1_update_scene_peak(&detected,bins);
    assert(detected.average_nits > 0 && detected.average_nits < detected.mapped_nits);
}

static void check_sdr_highlights(void)
{
    struct pl_cb1_hdr_mapping curve = {
        .target_peak = 100, .source_peak = 2600, .mode = PL_CB1_BASE_DYNAMIC_COMPRESSION,
        .dynamic = {.threshold_nits = 55, .strength = .75f, .fallback_peak = 4000},
    };
    assert(pl_cb1_hdr_mapping_sample(curve, 55) == 55);
    const float lower = pl_cb1_hdr_mapping_sample(curve, 500);
    const float upper = pl_cb1_hdr_mapping_sample(curve, 2600);
    assert(fabsf(lower - 72.3f) < .15f);
    assert(fabsf(upper - 96.8f) < .15f);
    assert(upper - lower > 20);
    assert(pl_cb1_hdr_mapping_sample(curve, 4000) > upper);
    const float delta = .05f;
    curve.dynamic.strength = 1;
    const float below = pl_cb1_hdr_mapping_sample(curve, 2600 - delta);
    const float at = pl_cb1_hdr_mapping_sample(curve, 2600);
    const float above = pl_cb1_hdr_mapping_sample(curve, 2600 + delta);
    assert(fabsf((above - at) - (at - below)) < .003f);
    curve.source_peak = 100;
    assert(fabsf(pl_cb1_hdr_mapping_sample(curve, 80) - 80) < .002f);
    curve.source_peak = 0;
    const float fallback = pl_cb1_hdr_mapping_sample(curve, 200);
    curve.dynamic.strength = 0;
    curve.source_peak = 1000;
    assert(pl_cb1_hdr_mapping_sample(curve, 200) == fallback);
}

static void check_adaptation_speed(void)
{
    uint32_t bins[PL_CB1_DYNAMIC_BINS] = {0};
    bins[80] = 128;
    bins[125] = 32;
    struct pl_cb1_scene_peak baseline = {0};
    pl_cb1_update_scene_peak(&baseline, bins);
    struct pl_cb1_scene_peak slow = baseline, normal = baseline, fast = baseline;
    bins[125] = 0;
    bins[137] = 32; // Highlights change, while the middle of the picture stays put.
    pl_cb1_update_scene_peak(&baseline, bins);
    pl_cb1_update_scene_peak_with_speed(&slow, bins, 0.5f);
    pl_cb1_update_scene_peak_with_speed(&normal, bins, 1.0f);
    pl_cb1_update_scene_peak_with_speed(&fast, bins, 2.0f);
    assert(normal.peak_bin == baseline.peak_bin && normal.average_pq == baseline.average_pq);
    assert(slow.peak_bin < normal.peak_bin && normal.peak_bin < fast.peak_bin);
    assert(slow.average_pq < normal.average_pq && normal.average_pq < fast.average_pq);
    bins[80] = 0;
    bins[104] = 128; // A cut substantially changes the middle of the picture.
    pl_cb1_update_scene_peak_with_speed(&slow, bins, 0.5f);
    pl_cb1_update_scene_peak_with_speed(&fast, bins, 2.0f);
    assert(slow.peak_bin == fast.peak_bin && slow.average_pq == fast.average_pq);
    bins[137] = 0;
    bins[125] = 32;
    pl_cb1_update_scene_peak_with_speed(&slow, bins, 0.5f);
    pl_cb1_update_scene_peak_with_speed(&fast, bins, 2.0f);
    assert(slow.peak_bin > fast.peak_bin && slow.average_pq > fast.average_pq);
}

int main(void)
{
    check_adaptation_speed();
    check_spline();
    check_sdr_highlights();
    struct pl_cb1_hdr_mapping m = {
        .target_peak = 600, .mode = PL_CB1_BASE_DYNAMIC_COMPRESSION,
        .dynamic = {.threshold_nits = 100, .strength = .75f, .fallback_peak = 1000},
    };
    assert(pl_cb1_hdr_mapping_valid(m));
    assert(pl_cb1_hdr_mapping_sample(m, 0) == 0);
    assert(pl_cb1_hdr_mapping_sample(m, 100) == 100);
    m.source_peak = 1000;
    const float dim = pl_cb1_hdr_mapping_sample(m, 500);
    m.source_peak = 4000;
    assert(pl_cb1_hdr_mapping_sample(m, 500) < dim);
    const float caps[] = {50, 100, 200, 600, 1500, 10000};
    const float peaks[] = {0, 30, 100, 600, 1500, 4000, 10000};
    for (unsigned i = 0; i < sizeof(caps)/sizeof(caps[0]); ++i) {
        m.target_peak = caps[i];
        m.dynamic.threshold_nits = caps[i] * .6f;
        for (unsigned j = 0; j < sizeof(peaks)/sizeof(peaks[0]); ++j) {
            m.source_peak = peaks[j];
            assert(pl_cb1_hdr_mapping_valid(m));
            float previous = 0;
            for (int x = 0; x <= 10000; x++) {
                float y = pl_cb1_hdr_mapping_sample(m, x);
                assert(isfinite(y) && y >= previous - .002f && y <= fminf(m.target_peak, x));
                previous = y;
            }
        }
    }
    m.dynamic.strength = 1.1f;
    assert(!pl_cb1_hdr_mapping_valid(m));
}
