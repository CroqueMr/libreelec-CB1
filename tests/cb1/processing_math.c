/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <libplacebo/cb1_processing.h>
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

static void near(float a, float b)
{
    assert(isfinite(a) && fabsf(a - b) < 1e-5f);
}

static void set(struct pl_cb1_processing *p, enum pl_cb1_tweak t, float value)
{
    p->mask |= UINT64_C(1) << t;
    p->values[t] = value;
    assert(pl_cb1_processing_valid(p));
}

static void luma_ramp(const struct pl_cb1_processing *p)
{
    float previous = 0;
    assert(pl_cb1_processing_luma(p, 0) == 0);
    for (unsigned i = 1; i <= 1000; i++) {
        const float v = pl_cb1_processing_luma(p, i / 1000.0f);
        assert(isfinite(v) && v >= previous - 1e-6f && v <= 1);
        previous = v;
    }
}

static void color_sample(const struct pl_cb1_processing *p, const float w[3], const float in[3])
{
    float out[3];
    memcpy(out, in, sizeof out);
    pl_cb1_processing_color(p, out, w);
    for (unsigned i = 0; i < 3; i++)
        assert(isfinite(out[i]) && out[i] >= 0 && out[i] <= 1);
    near(out[0]*w[0] + out[1]*w[1] + out[2]*w[2],
         in[0]*w[0] + in[1]*w[1] + in[2]*w[2]);
}

int main(void)
{
    _Static_assert(PL_CB1_TWEAK_COUNT == 38, "Kodi tweak catalog");
    const float weights[3] = {.2627f, .6780f, .0593f};
    const float original[3] = {.19f, .42f, .81f};
    struct pl_cb1_processing p = {0};
    float rgb[3];
    memcpy(rgb, original, sizeof rgb);
    assert(pl_cb1_processing_valid(NULL) && !pl_cb1_processing_active(NULL));
    assert(pl_cb1_processing_valid(&p) && !pl_cb1_processing_active(&p));
    assert(pl_cb1_processing_value(&p, PL_CB1_TWEAK_CONTRAST) == 1);
    assert(pl_cb1_processing_value(&p, PL_CB1_TWEAK_PIVOT) == .18f);
    assert(pl_cb1_processing_luma(&p, .12345f) == .12345f);
    pl_cb1_processing_color(&p, rgb, weights);
    pl_cb1_processing_calibrate(&p, rgb);
    assert(!memcmp(rgb, original, sizeof rgb));

    // Persist the dependent controls; none owns pixels without its driver.
    set(&p, PL_CB1_TWEAK_PIVOT, .6f);
    set(&p, PL_CB1_TWEAK_SHADOW_HUE, 70);
    set(&p, PL_CB1_TWEAK_HIGHLIGHT_HUE, -85);
    set(&p, PL_CB1_TWEAK_HUE_PROTECTION, 1);
    assert(!pl_cb1_processing_active(&p));
    assert(!pl_cb1_processing_stage_active(&p, PL_CB1_LUMA_MASK));
    assert(!pl_cb1_processing_stage_active(&p, PL_CB1_COLOR_MASK));
    assert(pl_cb1_processing_luma(&p, .12345f) == .12345f);
    pl_cb1_processing_color(&p, rgb, weights);
    assert(!memcmp(rgb, original, sizeof rgb));
    set(&p, PL_CB1_TWEAK_CONTRAST, 2);
    assert(pl_cb1_processing_stage_active(&p, PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_PIVOT)));
    near(pl_cb1_processing_luma(&p, .6f), .6f);
    set(&p, PL_CB1_TWEAK_SHADOW_TINT, 1);
    assert(pl_cb1_processing_stage_active(&p, PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_SHADOW_HUE)));
    set(&p, PL_CB1_TWEAK_HIGHLIGHT_TINT, 1);
    assert(pl_cb1_processing_stage_active(&p, PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_HIGHLIGHT_HUE)));
    set(&p, PL_CB1_TWEAK_HUE, 90);
    assert(pl_cb1_processing_stage_active(&p, PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_HUE_PROTECTION)));
    set(&p, PL_CB1_TWEAK_CONTRAST, 1);
    set(&p, PL_CB1_TWEAK_SHADOW_TINT, 0);
    set(&p, PL_CB1_TWEAK_HIGHLIGHT_TINT, 0);
    set(&p, PL_CB1_TWEAK_HUE, 0);
    assert(!pl_cb1_processing_active(&p));
    assert(pl_cb1_processing_value(&p, PL_CB1_TWEAK_PIVOT) == .6f);
    assert(pl_cb1_processing_value(&p, PL_CB1_TWEAK_SHADOW_HUE) == 70);
    assert(pl_cb1_processing_value(&p, PL_CB1_TWEAK_HIGHLIGHT_HUE) == -85);
    assert(pl_cb1_processing_value(&p, PL_CB1_TWEAK_HUE_PROTECTION) == 1);
    p = (struct pl_cb1_processing){0};
    set(&p, PL_CB1_TWEAK_CONTRAST, 1);
    assert(!pl_cb1_processing_active(&p));
    assert(pl_cb1_processing_luma(&p, .12345f) == .12345f);
    p.mask |= UINT64_C(1) << 63;
    assert(!pl_cb1_processing_valid(&p));
    p = (struct pl_cb1_processing){0};
    p.mask = UINT64_C(1) << PL_CB1_TWEAK_MAPPING;
    p.values[PL_CB1_TWEAK_MAPPING] = 1.5f;
    assert(!pl_cb1_processing_valid(&p));
    p.values[PL_CB1_TWEAK_MAPPING] = NAN;
    assert(!pl_cb1_processing_valid(&p));
    p = (struct pl_cb1_processing){0};

    set(&p, PL_CB1_TWEAK_EXPOSURE, 2);
    assert(pl_cb1_processing_luma(&p, .1f) > .1f);
    set(&p, PL_CB1_TWEAK_EXPOSURE, -2);
    assert(pl_cb1_processing_luma(&p, .1f) < .1f);
    p = (struct pl_cb1_processing){0};
    set(&p, PL_CB1_TWEAK_CONTRAST, 2);
    set(&p, PL_CB1_TWEAK_PIVOT, .3f);
    near(pl_cb1_processing_luma(&p, .3f), .3f);

    // Both ends of every admitted scalar, then interacting extremes.
    for (unsigned t = PL_CB1_TWEAK_EXPOSURE; t < PL_CB1_TWEAK_MAPPING; t++) {
        p = (struct pl_cb1_processing){0};
        set(&p, t, pl_cb1_tweak_limits[t].minimum);
        luma_ramp(&p);
        set(&p, t, pl_cb1_tweak_limits[t].maximum);
        luma_ramp(&p);
    }
    for (unsigned combination = 0; combination < 128; combination++) {
        p = (struct pl_cb1_processing){0};
        for (unsigned t = PL_CB1_TWEAK_EXPOSURE; t < PL_CB1_TWEAK_MAPPING; t++)
            set(&p, t, ((combination >> (t % 7)) & 1) ?
                pl_cb1_tweak_limits[t].maximum : pl_cb1_tweak_limits[t].minimum);
        luma_ramp(&p);
    }

    float y = -1;
    assert(!pl_cb1_processing_map(1, 100, 0, 2000, 203, &y));
    assert(!pl_cb1_processing_map(1, 100, NAN, 2000, 203, &y));
    assert(!pl_cb1_processing_map(1, 100, 200, 2000, 203, &y));
    assert(!pl_cb1_processing_map(2, 100, 1000, 2000, 0, &y));
    assert(pl_cb1_processing_map(1, 1000, 1000, 2000, 203, &y) && y == 1000);
    assert(pl_cb1_processing_map(2, 1000, 1000, 2000, 203, &y) && y == 2000);
    assert(pl_cb1_processing_map(1, 4000, 4000, 2000, 203, &y) && y == 2000);
    for (unsigned direction = 1; direction <= 2; direction++) {
        const float peak = direction == 1 ? 4000 : 1000;
        float previous = 0;
        assert(pl_cb1_processing_map(direction, 0, peak, 2000, 203, &y) && y == 0);
        assert(pl_cb1_processing_map(direction, 203, peak, 2000, 203, &y) && y == 203);
        for (unsigned i = 1; i <= 1000; i++) {
            assert(pl_cb1_processing_map(direction, i*peak/1000, peak, 2000, 203, &y));
            assert(y >= previous && y <= 2000);
            previous = y;
        }
    }

    p = (struct pl_cb1_processing){0};
    set(&p, PL_CB1_TWEAK_SATURATION, 0);
    memcpy(rgb, original, sizeof rgb);
    pl_cb1_processing_color(&p, rgb, weights);
    near(rgb[0], rgb[1]); near(rgb[1], rgb[2]);
    const float colors[][3] = {{0,0,0}, {1,1,1}, {.4f,.4f,.4f}, {1,0,0}, {0,1,0}, {0,0,1},
                                {.72f,.45f,.31f}, {.95f,.95f,.2f}, {.01f,.04f,.07f}};
    for (unsigned t = PL_CB1_TWEAK_SATURATION; t <= PL_CB1_TWEAK_GAMUT_MAPPING; t++) {
        for (unsigned high = 0; high <= 1; high++) {
            p = (struct pl_cb1_processing){0};
            set(&p, t, high ? pl_cb1_tweak_limits[t].maximum : pl_cb1_tweak_limits[t].minimum);
            for (unsigned n = 0; n < sizeof colors / sizeof colors[0]; n++)
                color_sample(&p, weights, colors[n]);
        }
    }
    p = (struct pl_cb1_processing){0};
    set(&p, PL_CB1_TWEAK_SATURATION, 2);
    set(&p, PL_CB1_TWEAK_HUE, 140);
    set(&p, PL_CB1_TWEAK_VIBRANCE, 1);
    set(&p, PL_CB1_TWEAK_WHITE_HOT, .7f);
    set(&p, PL_CB1_TWEAK_CLIP_GUARD, 1);
    set(&p, PL_CB1_TWEAK_GAMUT_MAPPING, 2);
    rgb[0] = rgb[1] = rgb[2] = .4f;
    pl_cb1_processing_color(&p, rgb, weights);
    assert(rgb[0] == .4f && rgb[1] == .4f && rgb[2] == .4f);
    for (unsigned n = 0; n < sizeof colors / sizeof colors[0]; n++)
        color_sample(&p, weights, colors[n]);

    // Calibration order: linear gain/offset, levels, gamma, then channel-domain LUT.
    p = (struct pl_cb1_processing){0};
    set(&p, PL_CB1_TWEAK_RED_GAIN, 2);
    set(&p, PL_CB1_TWEAK_RED_OFFSET, -.1f);
    set(&p, PL_CB1_TWEAK_WHITE_LEVEL, .5f);
    set(&p, PL_CB1_TWEAK_BLACK_LEVEL, .1f);
    set(&p, PL_CB1_TWEAK_GAMMA, 2);
    const float lut[] = {0,0,0, .2f,.5f,.8f, 1,1,1};
    p.lut_count = 3; p.lut = lut;
    for (unsigned i = 0; i < 3; i++) {
        p.lut_min[i] = .1f;
        p.lut_max[i] = .9f;
    }
    assert(pl_cb1_processing_valid(&p));
    rgb[0] = .2f; rgb[1] = .3f; rgb[2] = .3f;
    pl_cb1_processing_calibrate(&p, rgb);
    near(rgb[0], .2f); near(rgb[1], .5f); near(rgb[2], .8f);
    p.lut_max[0] = .1f;
    assert(!pl_cb1_processing_valid(&p));
    p.lut_max[0] = .9f; p.lut_count = 1;
    assert(!pl_cb1_processing_valid(&p));
    p.lut_count = 3; p.lut = NULL;
    assert(!pl_cb1_processing_valid(&p));
    puts("COMPLETE processing scalar, mastering, colour, calibration and LUT oracle");
    return 0;
}
