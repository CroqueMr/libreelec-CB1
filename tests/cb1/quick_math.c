/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <libplacebo/cb1_processing.h>

static void density(const struct pl_cb1_processing *p, float low, float high)
{
    float prev = pl_cb1_processing_luma(p,low);
    for (unsigned i=1;i<=65536;i++) {
        const float x=low+(high-low)*i/65536;
        const float y=pl_cb1_processing_luma(p,x);
        assert(isfinite(y) && y >= prev-2e-7f && y >= low-2e-7f && y <= high+2e-7f);
        prev=y;
    }
}

int main(void)
{
    struct pl_cb1_processing p={0};
    assert(pl_cb1_processing_valid(&p) && !pl_cb1_processing_active(&p));
    assert(!pl_cb1_processing_quick_active(&p) && !pl_cb1_processing_luma_active(&p));
    assert(pl_cb1_processing_luma(&p,1.25f)==1.25f);
    assert(pl_cb1_quick_tone_sample(&p.quick,-.1f)==-.1f);
    p.quick=(struct pl_cb1_quick_tone){.black_nits=.005f,.white_nits=203,.peak_nits=1000,
        .shadow_end_nits=5,.shadow_strength=.25f,.highlight_start_nits=600,.highlight_strength=.6f,.domain_nits=1000};
    assert(pl_cb1_processing_valid(&p) && pl_cb1_processing_active(&p));
    assert(pl_cb1_processing_quick_active(&p) && pl_cb1_processing_luma_active(&p));
    assert(pl_cb1_quick_tone_matches_peak(&p,1000) && !pl_cb1_quick_tone_matches_peak(&p,4000));
    const float black=p.quick.black_nits/p.quick.peak_nits, end=p.quick.shadow_end_nits/p.quick.peak_nits;
    for (unsigned i=0;i<6;i++) {
        const float anchor=(float[]){0,black,end,.203f,.6f,1}[i];
        assert(pl_cb1_processing_luma(&p,anchor)==anchor);
    }
    assert(pl_cb1_processing_luma(&p,black*.5f)==black*.5f);
    assert(pl_cb1_processing_luma(&p,.1f)==.1f);
    assert(pl_cb1_processing_luma(&p,.5f)==.5f);
    assert(pl_cb1_processing_luma(&p,.0025f)>.0025f);
    assert(pl_cb1_processing_luma(&p,.8f)>.8f);
    p.quick.shadow_strength=1; p.quick.highlight_strength=1;
    density(&p,0,1); density(&p,black,end); density(&p,.6f,1);
    p.quick.shadow_strength=-1;
    assert(pl_cb1_processing_luma(&p,.0025f)<.0025f);
    density(&p,0,1); density(&p,black,end);
    const struct pl_cb1_quick_tone good=p.quick;
    p.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_MAPPING);p.values[PL_CB1_TWEAK_MAPPING]=1;
    assert(!pl_cb1_processing_valid(&p));p.mask=0;p.values[PL_CB1_TWEAK_MAPPING]=0;
    p.quick.shadow_strength=NAN;assert(!pl_cb1_processing_valid(&p));p.quick=good;
    p.quick.highlight_strength=1.01f;assert(!pl_cb1_processing_valid(&p));p.quick=good;
    p.quick.shadow_end_nits=p.quick.black_nits;assert(!pl_cb1_processing_valid(&p));p.quick=good;
    p.quick.highlight_start_nits=p.quick.white_nits-1;assert(!pl_cb1_processing_valid(&p));p.quick=good;
    p.quick.white_nits=p.quick.peak_nits;assert(!pl_cb1_processing_valid(&p));
    p.quick.highlight_strength=0;assert(pl_cb1_processing_valid(&p));
    p.quick=(struct pl_cb1_quick_tone){0};
    assert(pl_cb1_processing_valid(&p) && !pl_cb1_processing_active(&p));
    assert(pl_cb1_quick_tone_matches_peak(&p,100));
    p.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_EXPOSURE);p.values[PL_CB1_TWEAK_EXPOSURE]=.5f;
    const struct pl_cb1_processing old=p;
    p.quick=good;
    struct pl_cb1_processing onlyquick={.quick=good};
    for (unsigned i=0;i<4096;i++) {
        const float x=(float)i/4095;
        assert(fabsf(pl_cb1_processing_luma(&p,x)-
            pl_cb1_processing_luma(&old,pl_cb1_processing_luma(&onlyquick,x)))<2e-7f);
    }
    // The existing equation clips exactly at the channel threshold before gamma.
    p=(struct pl_cb1_processing){.mask=PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_RED_OFFSET)|PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_GAMMA)};
    p.values[PL_CB1_TWEAK_RED_OFFSET]=-.125f;p.values[PL_CB1_TWEAK_GAMMA]=2.f;
    assert(pl_cb1_processing_calibration_scalar(&p,0,.125f)==0);
    assert(pl_cb1_processing_calibration_scalar(&p,0,nextafterf(.125f,0.f))==0);
    assert(pl_cb1_processing_calibration_scalar(&p,0,nextafterf(.125f,1.f))>0);
    p.values[PL_CB1_TWEAK_RED_OFFSET]=.1f;
    assert(pl_cb1_processing_calibration_scalar(&p,0,-.1f)==pl_cb1_processing_calibration_scalar(&p,0,0));
    p.mask |= PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_RED_GAIN);p.values[PL_CB1_TWEAK_RED_GAIN]=.5f;
    assert(pl_cb1_processing_calibration_scalar(&p,0,1.25f)==pl_cb1_processing_calibration_scalar(&p,0,1));
    puts("Advanced CPU oracle: quick anchors, monotonicity, neutral, bounds, composition, calibration cutoff PASS");
}