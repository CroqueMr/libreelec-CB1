/* SPDX-License-Identifier: GPL-2.0-or-later */
#include "cores/VideoPlayer/CB1AdvancedTone.h"
#include <cassert>
#include <cmath>
#include <random>
using namespace CB1::ToneCurves;
int main()
{
  pl_cb1_quick_tone q{};
  AdvancedSettings a;
  assert(ResolveAdvancedQuick(a,100,0,100,q)==AdvancedResolution::Ready);
  assert(q.shadow_strength==0 && q.highlight_strength==0);
  a.shadowPreset=ShadowPreset::Open; a.shadowStrength=.25f;
  a.shadowRelative=false; a.shadowTransition=5;
  a.highlightPreset=HighlightPreset::Soft; a.highlightStrength=.6f;
  a.highlightRelative=false; a.highlightTransition=600;
  a.referenceWhiteNits=203;
  assert(ResolveAdvancedQuick(a,1000,.005f,203,q)==AdvancedResolution::Ready);
  assert(q.peak_nits==1000 && q.black_nits==.005f && q.white_nits==203);
  assert(q.shadow_end_nits==5 && q.shadow_strength==.25f && q.highlight_start_nits==600 && q.highlight_strength==.6f);
  a.referenceWhiteNits=0; a.shadowRelative=true; a.shadowTransition=.1f;
  a.highlightRelative=true; a.highlightTransition=.6f;
  assert(ResolveAdvancedQuick(a,1000,.005f,203,q)==AdvancedResolution::Ready);
  assert(std::abs(q.shadow_end_nits-20.3045f)<.001f);
  assert(std::abs(q.highlight_start_nits-681.2f)<.001f);
  assert(ResolveAdvancedQuick(a,100,0,100,q)==AdvancedResolution::NoHighlightHeadroom);
  assert(q.shadow_strength==.25f && q.highlight_strength==0);
  a.referenceWhiteNits=1200;
  assert(ResolveAdvancedQuick(a,1000,0,203,q)==AdvancedResolution::Invalid);
  a.referenceWhiteNits=203; a.shadowRelative=false; a.shadowTransition=204;
  assert(ResolveAdvancedQuick(a,1000,0,203,q)==AdvancedResolution::Invalid);
  a.shadowPreset=ShadowPreset::Deep; a.shadowStrength=-.35f; a.shadowTransition=0;
  a.highlightPreset=HighlightPreset::Detail; a.highlightTransition=0;
  assert(ResolveAdvancedQuick(a,1000,0,203,q)==AdvancedResolution::Ready);
  assert(q.shadow_strength==-.35f && q.shadow_end_nits>0 && q.shadow_end_nits<203);
  assert(q.highlight_start_nits>203 && q.highlight_start_nits<1000);
  // Authored 1000-nit shoulder must have the same absolute shape on a
  // 10000-nit PQ carrier; it must not move to 6500 nits or clip above it.
  pl_cb1_quick_tone pq{};
  assert(ResolveAdvancedQuick(a,1000,0,203,pq,10000)==AdvancedResolution::Ready);
  assert(pq.peak_nits==1000 && pq.domain_nits==10000);
  assert(std::abs(pl_cb1_quick_tone_sample(&pq,.08f)*10000 -
      pl_cb1_quick_tone_sample(&q,.8f)*1000)<.001f);
  assert(pl_cb1_quick_tone_sample(&pq,.2f)==.2f);
  assert(ResolveAdvancedQuick(a,1000,0,203,pq,600)==AdvancedResolution::Invalid);
  a.shadowStrength=.3f;
  assert(ResolveAdvancedQuick(a,1000,0,203,q)==AdvancedResolution::Invalid);

  // Native LLDV inherits the effective EDID peak and black floor, not the
  // hand-authored profile or calibrated HDR10 display settings.
  Curve profile;
  profile.route=Route::HdrToHdr10;
  profile.curveEnabled=false;
  profile.targetNits=1000;
  profile.advanced=MakeAdvancedPreset(ShadowPreset::Open,HighlightPreset::Soft);
  constexpr float edidPeak=2300.125f;
  constexpr float edidBlack=.75f;
  assert(ValidProfile(profile));
  assert(AdvancedTargetStatus(profile,edidPeak,edidBlack,203,&q)==AdvancedResolution::Ready);
  assert(q.domain_nits==edidPeak && q.peak_nits==1000 && q.black_nits==edidBlack);
  assert(q.shadow_end_nits>edidBlack && q.shadow_end_nits<203);
  assert(pl_cb1_quick_tone_valid(&q));
  assert(pl_cb1_quick_tone_sample(&q,1500/edidPeak)==1500/edidPeak);
  assert(AdvancedTargetStatus(profile,600,edidBlack,203,&q)==AdvancedResolution::Invalid);
  assert(q.domain_nits==0 && q.shadow_strength==0);
  assert(AdvancedTargetStatus(profile,0,0,203,&q)==AdvancedResolution::Invalid);
  assert(AdvancedTargetStatus(profile,edidPeak,203,203,&q)==AdvancedResolution::Invalid);

  profile.advanced = AdvancedSettings{};
  profile.advanced->tonalRanges = std::vector<TonalRange>{
      {RangeType::Below, 12, 1, 2, RangeShape::Progressive, true, "Low light"},
      {RangeType::Around, 100, -1, 1, RangeShape::Standard, true, "Peau éclairée"},
      {RangeType::Above, 400, 1, 2, RangeShape::Late, true, "Reflets"}};
  profile.advanced->autoPeak = false;
  assert(ValidProfile(profile));
  assert(AdvancedTargetStatus(profile, 10000, 0, 203, &q) == AdvancedResolution::Ready);
  assert(q.range_count == 3 && q.peak_nits == 1000 && q.domain_nits == 10000);
  assert(pl_cb1_quick_tone_sample(&q, 0) == 0);
  assert(pl_cb1_quick_tone_sample(&q, .1f) == .1f);
  assert(pl_cb1_quick_tone_sample(&q, .01f) < .01f);
  float previous = 0;
  for (int i = 1; i <= 10000; ++i)
  {
    const float y = pl_cb1_quick_tone_sample(&q, i / 10000.0f);
    assert(y >= previous && y <= 1);
    previous = y;
  }
  auto row = detail::EncodeAdvanced(*profile.advanced);
  assert(detail::DecodeAdvanced(row) == profile.advanced);
  row["tonalRanges"][0]["name"] = "Too long to be displayed on a band";
  assert(!detail::DecodeAdvanced(row));
  row["tonalRanges"][0]["name"] = "New name";
  const auto renamed = detail::DecodeAdvanced(row);
  assert(renamed && renamed->tonalRanges->front().name == "New name");
  assert(ResolveRangeGains(*renamed->tonalRanges).rows ==
         ResolveRangeGains(*profile.advanced->tonalRanges).rows);
  row["unknown"] = true;
  assert(!detail::DecodeAdvanced(row));
  assert(AdvancedTargetStatus(profile, 300, 0, 100, &q) == AdvancedResolution::Invalid);
  profile.advanced->tonalRanges = std::vector<TonalRange>{
      {RangeType::Around, 100, 1, 1, RangeShape::Standard, true},
      {RangeType::Around, 100, -1, 1, RangeShape::Standard, true}};
  assert(!profile.advanced->Active());
  assert(AdvancedTargetStatus(profile, 10000, 0, 203, &q) == AdvancedResolution::Ready);
  assert(!q.range_count);
  profile.advanced->tonalRanges = std::vector<TonalRange>{
      {RangeType::Around, 10, 1, 4, RangeShape::Standard, true},
      {RangeType::Around, 10, -1, 8, RangeShape::Standard, true}};
  assert(ResolveTonalRanges(*profile.advanced, 100, 1, 80, 100, q) ==
         AdvancedResolution::Ready);
  assert(!q.range_count);

  std::mt19937 generator(343);
  std::uniform_real_distribution<float> unit(0.0f, 1.0f);
  for (int shape = 0; shape < 350; ++shape)
  {
    const float peak = shape % 2 ? 100.0f : 4000.0f;
    const float floor = shape % 3 ? 0.0f : 0.01f;
    auto& bands = *profile.advanced->tonalRanges;
    bands.clear();
    for (int band = 0; band < 4; ++band)
      bands.push_back({static_cast<RangeType>((shape + band) % 3),
          std::lerp(.02f, peak * .999f, unit(generator)),
          std::lerp(-4.0f, 4.0f, unit(generator)), std::lerp(.25f, 8.0f, unit(generator)),
          static_cast<RangeShape>((shape + 2 * band) % 3), true});
    assert(ResolveTonalRanges(*profile.advanced, peak, floor, 80, 10000, q) ==
           AdvancedResolution::Ready);
    previous = 0;
    for (int i = 0; i <= 4096; ++i)
    {
      const float t = i / 4096.0f;
      const float x = t * t * (peak / 10000.0f);
      const float y = pl_cb1_quick_tone_sample(&q, x);
      assert(std::isfinite(y) && y >= previous && y <= peak / 10000.0f);
      previous = y;
    }
    assert(pl_cb1_quick_tone_sample(&q, peak / 10000.0f) == peak / 10000.0f);
  }
  const auto filtered = [&](RangeType type, float anchor, float gain, float width, float parameter) {
    TonalRange band{type, anchor, gain, width, RangeShape::Standard, true};
    band.parameter = parameter;
    profile.advanced->tonalRanges = std::vector<TonalRange>{band};
    assert(ValidProfile(profile));
    assert(detail::DecodeAdvanced(detail::EncodeAdvanced(*profile.advanced)) == profile.advanced);
    assert(ResolveTonalRanges(*profile.advanced, 2000, 0, 203, 10000, q) ==
           AdvancedResolution::Ready);
    assert(q.range_count == 1);
  };
  const auto mapped = [&](float nits) { return 10000 * pl_cb1_quick_tone_sample(&q, nits / 10000); };
  filtered(RangeType::LowShelf, 5, .5f, 2, 0);
  assert(mapped(0) == 0 && mapped(1) > 1 && mapped(5) > 7 && mapped(20) == 20);
  assert(std::abs((mapped(20) - mapped(19.99f)) / .01f - 1) < .02f);
  filtered(RangeType::HighShelf, 125, -.5f, 1, 0);
  assert(mapped(100) == 100 && mapped(250) < 200);
  assert(std::abs(mapped(500) / mapped(250) - 2) < .001f);
  filtered(RangeType::Compressor, 250, 0, 1, 2);
  assert(mapped(150) == 150 && std::abs(mapped(1000) - 500) < .01f);
  assert(std::abs(mapped(4000) - 1000) < .01f && mapped(10000) <= 2000);
  filtered(RangeType::Expansion, 250, 1, 0, 2);
  assert(mapped(200) == 200 && mapped(1000) > 1000 && mapped(10000) <= 2000);
  profile.advanced->tonalRanges->push_back(
      {RangeType::LowShelf, 1, 4, .1f, RangeShape::Standard, true});
  profile.advanced->tonalRanges->push_back(
      {RangeType::Around, 2, -4, .25f, RangeShape::Standard, true});
  TonalRange compressor{RangeType::Compressor, 350, 0, 2, RangeShape::Standard, true};
  compressor.parameter = 4;
  profile.advanced->tonalRanges->push_back(compressor);
  assert(ResolveTonalRanges(*profile.advanced, 2000, .01f, 203, 10000, q) ==
         AdvancedResolution::Ready);
  assert(pl_cb1_quick_tone_valid(&q));
  previous = 0;
  for (int i = 0; i <= 16000; ++i)
  {
    const float x = i / 16000.0f;
    const float y = mapped(10000 * x * x * x);
    assert(std::isfinite(y) && y + .001f >= previous && y <= 2000.001f);
    previous = y;
  }
  assert(ResolveTonalRanges(*profile.advanced, 180, 0, 100, 10000, q) ==
         AdvancedResolution::Ready);
  assert(q.range_count == 2);
  profile.advanced->tonalRanges = std::vector<TonalRange>{
      {RangeType::Around, 1200, 1, 2, RangeShape::Standard, true}};
  assert(ValidProfile(profile));
  assert(AdvancedSchema(profile) == 6);
  assert(ResolveTonalRanges(*profile.advanced, 1000, 0, 203, 10000, q) ==
         AdvancedResolution::Ready);
  assert(q.range_count == 0);
  filtered(RangeType::Offset, 0, 0, 0, 5);
  assert(AdvancedSchema(profile) == 7);
  assert(std::abs(mapped(0) - 5) < .001f);
  assert(std::abs(mapped(20) - 25) < .001f);
  assert(std::abs(mapped(2000) - 2000) < .001f);
  filtered(RangeType::Offset, 0, 0, 0, -5);
  assert(mapped(2) == 0 && std::abs(mapped(20) - 15) < .001f);
  profile.advanced->tonalRanges->push_back(
      {RangeType::Offset, 0, 0, 0, RangeShape::Standard, true, {}, 5});
  assert(!profile.advanced->Active());
  filtered(RangeType::ShadowCompressor, 4, 0, 1, 2);
  assert(AdvancedSchema(profile) == 8);
  assert(mapped(0) == 0 && std::abs(mapped(1) - 2) < .001f);
  assert(mapped(8) == 8 && mapped(.0001f) <= .0008f);
  const float shadowKnee = 4 * std::sqrt(2.0f);
  assert(std::abs((mapped(shadowKnee) - mapped(shadowKnee - .002f)) / .002f - 1) < .01f);
  assert(ResolveTonalRanges(*profile.advanced, 2000, .03f, 203, 10000, q) ==
         AdvancedResolution::Ready);
  assert(std::abs(mapped(.03f) - .03f) < .000001f);
  previous = 0;
  for (int i = 1; i <= 4096; ++i)
  {
    const float t = i / 4096.0f;
    const float x = 10 * t * t;
    const float y = mapped(x);
    assert(std::isfinite(y) && y >= previous && y >= x - .000001f && y <= 10);
    previous = y;
  }
  const auto shadow = profile.advanced->tonalRanges->front();
  profile.advanced->tonalRanges->assign(4, shadow);
  assert(ResolveTonalRanges(*profile.advanced, 2000, .03f, 203, 10000, q) ==
         AdvancedResolution::Ready);
  // Match the native and libplacebo fourth-root LUT grid, including a black
  // level between texels and a worst-case stack of four compressors.
  constexpr float grid = 4095;
  const float position = std::sqrt(std::sqrt(.03f / 10000)) * grid;
  const float knot = std::floor(position);
  const auto sampleKnot = [&](float index) {
    const float u = index / grid;
    return mapped(10000 * u * u * u * u);
  };
  const float displayedBlack =
      std::lerp(sampleKnot(knot), sampleKnot(knot + 1), position - knot);
  assert(std::abs(displayedBlack - .03f) < .00005f);
  profile.advanced->tonalRanges->assign(1, shadow);
  profile.advanced->tonalRanges->insert(profile.advanced->tonalRanges->begin(),
      {RangeType::Offset, 0, 0, 0, RangeShape::Standard, true, {}, -1});
  assert(AdvancedSchema(profile) == 8);
  assert(ResolveTonalRanges(*profile.advanced, 2000, 0, 203, 10000, q) ==
         AdvancedResolution::Ready);
  assert(pl_cb1_quick_tone_valid(&q) && std::abs(mapped(1) - 1) < .001f);
  profile.advanced->tonalRanges->erase(profile.advanced->tonalRanges->begin());
  profile.advanced->tonalRanges->front().parameter = 1;
  assert(!profile.advanced->Active());
  TonalRange toe{RangeType::ShadowLift, 5, 0, 0, RangeShape::Standard, true, "Near black", 1, .02f};
  profile.advanced->tonalRanges->assign(1, toe);
  assert(ValidProfile(profile) && AdvancedSchema(profile) == 10);
  assert(detail::DecodeAdvanced(detail::EncodeAdvanced(*profile.advanced)) == profile.advanced);
  assert(ResolveTonalRanges(*profile.advanced, 100, 0, 100, 10000, q) == AdvancedResolution::Ready);
  assert(pl_cb1_quick_tone_valid(&q));
  assert(std::abs(mapped(0) - .02f) < .00001f);
  assert(std::abs(mapped(.1f) - .215248f) < .00001f);
  assert(std::abs(mapped(1) - 1.6528f) < .0001f);
  assert(std::abs(mapped(5) - 5) < .0001f && std::abs(mapped(10) - 10) < .0001f);
  profile.advanced->tonalRanges->push_back(toe);
  assert(!ValidProfile(profile));
  profile.advanced->tonalRanges->clear();

  profile.advanced->peakRollOffNits = 85;
  assert(ValidProfile(profile) && profile.advanced->Active() && AdvancedSchema(profile) == 10);
  assert(detail::DecodeAdvanced(detail::EncodeAdvanced(*profile.advanced)) == profile.advanced);
  assert(ResolveTonalRanges(*profile.advanced, 100, 0, 100, 10000, q) == AdvancedResolution::Ready);
  assert(!q.range_count && q.peak_rolloff_start_nits == 85);
  assert(pl_cb1_quick_tone_valid(&q) && std::abs(mapped(85) - 85) < .0001f);
  assert(mapped(150) > mapped(100) && mapped(150) < 100);
  profile.advanced->tonalRanges->push_back(
      {RangeType::Offset, 0, 0, 0, RangeShape::Standard, true, {}, 20});
  assert(ResolveTonalRanges(*profile.advanced, 100, 0, 100, 10000, q) == AdvancedResolution::Ready);
  assert(std::abs(mapped(80) - 92.5f) < .001f);
  assert(mapped(120) > mapped(100) && mapped(120) < 100);
  assert(ResolveTonalRanges(*profile.advanced, 100, 0, 100, 100, q) == AdvancedResolution::Ready);
  pl_cb1_processing exposed{};
  exposed.quick = q;
  exposed.mask = PL_CB1_TWEAK_BIT(PL_CB1_TWEAK_EXPOSURE);
  exposed.values[PL_CB1_TWEAK_EXPOSURE] = 1;
  assert(pl_cb1_processing_luma(&exposed, .8f) < pl_cb1_processing_luma(&exposed, 1));
  assert(pl_cb1_processing_luma(&exposed, 1) < 1);
  profile.advanced->tonalRanges->clear();
  assert(ResolveTonalRanges(*profile.advanced, 80, 0, 80, 10000, q) == AdvancedResolution::Ready);
  assert(!q.peak_rolloff_start_nits);
  // The HDR expansion shares the renderer's scalar LUT and leaves the low end intact.
  profile.advanced->peakRollOffNits = 0;
  profile.advanced->baseCurve = BaseCurve::HdrPeakExpansion;
  profile.advanced->conversionPreset = true;
  profile.advanced->expansionStartNits = 250;
  profile.targetNits = 2000;
  assert(ValidProfile(profile) && AdvancedSchema(profile) == 11);
  assert(detail::DecodeAdvanced(detail::EncodeAdvanced(*profile.advanced)) == profile.advanced);
  assert(ConversionOutputPeak(profile, 10000) == 10000);
  const PeakExpansion expansion{1000, profile.targetNits, profile.advanced->expansionStartNits};
  assert(expansion.Active() && expansion.Sample(250) == 250);
  assert(std::abs(SampleNativeBaseLuma({expansion, {}}, nullptr, .1f) * 10000 - 1980) < .01f);
  assert(SampleNativeBaseLuma({expansion, {}}, nullptr, .3f) > .198f);
  float last = 0;
  for (int i = 0; i <= 10000; ++i)
  {
    const float y = SampleNativeBaseLuma({expansion, {}}, nullptr, i / 10000.0f);
    assert(std::isfinite(y) && y >= last && y <= .2f);
    last = y;
  }
  const PeakExpansion noHeadroom{2000, 1000, 250};
  assert(SampleNativeBaseLuma({noHeadroom, {}}, nullptr, .3f) == .3f);
  profile.advanced->autoPeak = true;
  assert(!ValidProfile(profile));
  profile.advanced->autoPeak = false;
  profile.targetNits = 250;
  assert(!ValidProfile(profile));
  profile.targetNits = 1000;

  // The principal HDR compressor uses source nits and keeps a smooth shoulder
  // above the mastering peak. Its authored settings survive a profile reload.
  Curve projector{};
  projector.route = Route::HdrToSdr;
  projector.targetNits = 80;
  projector.curveEnabled = false;
  projector.advanced.emplace();
  auto& mapping = *projector.advanced;
  mapping.tonalRanges.emplace();
  mapping.baseCurve = BaseCurve::HdrCompressor;
  mapping.conversionPreset = true;
  mapping.compressor = {100, 4, .5f};
  assert(ValidProfile(projector) && AdvancedSchema(projector) == 12);
  assert(detail::DecodeAdvanced(detail::EncodeAdvanced(mapping)) == projector.advanced);
  float prior = -1;
  for (int nits = 0; nits <= 10000; ++nits)
  {
    const auto value = pl_cb1_compressor_sample(mapping.compressor, nits, .02f, 80);
    assert(std::isfinite(value) && value >= prior && value <= 80);
    prior = value;
  }
  assert(pl_cb1_compressor_sample(mapping.compressor, 1000, 0, 80) <
         pl_cb1_compressor_sample(mapping.compressor, 4000, 0, 80));
  auto harder = mapping.compressor;
  harder.ratio = 8;
  assert(pl_cb1_compressor_sample(harder, 1000, 0, 80) <
         pl_cb1_compressor_sample(mapping.compressor, 1000, 0, 80));
  mapping.compressor.knee_stops = -1;
  assert(!ValidProfile(projector));
  mapping.compressor.knee_stops = .5f;
  projector.route = Route::HdrToHdr10;
  projector.targetNits = 2000;
  mapping.compressor = {700, 4, .5f};
  assert(ValidProfile(projector) && AdvancedSchema(projector) == 12);
  assert(ConversionOutputPeak(projector, 10000) == 10000);
  const HdrPeakCompressor hdrCompressor{mapping.compressor, projector.targetNits};
  assert(hdrCompressor.Sample(100) == 100);
  assert(hdrCompressor.Sample(4000) > hdrCompressor.Sample(1000));
  assert(hdrCompressor.Sample(4000) < projector.targetNits);
  const NativeBaseMapping nativeBase{{}, hdrCompressor};
  float lastHdr = 0;
  for (int nits = 0; nits <= 10000; ++nits)
  {
    const float y = SampleNativeBaseLuma(nativeBase, nullptr, nits / 10000.0f) * 10000;
    assert(std::abs(y - hdrCompressor.Sample(nits)) < .01f);
    assert(std::isfinite(y) && y >= lastHdr && y <= projector.targetNits);
    lastHdr = y;
  }
  for (const auto& circuit : CIRCUITS)
    assert(SupportsHdrBaseMapping(circuit.circuit) ==
           (circuit.route == Route::SdrToSdr || circuit.route == Route::HdrToHdr10));
  assert(HdrBaseTarget(projector, CurveCircuit::Hdr10Rendering, 1000) == 2000);
  assert(HdrBaseTarget(projector, CurveCircuit::DvToLldv, 900) == 900);
  assert(HdrBaseTarget(projector, CurveCircuit::HlgNative, 1000) == 1000);
  const pl_cb1_hdr_mapping invalid = {0, 1000, 500, {200, 4, .5}, PL_CB1_BASE_HDR};
  assert(!pl_cb1_hdr_mapping_valid(invalid));
  std::mt19937 gen(72);
  for (unsigned i = 0; i < 80; ++i)
  {
    const float target = 50 + static_cast<float>(gen() % 9951);
    const float threshold = target * .2f;
    const pl_cb1_hdr_mapping maps[] = {
        {target * .6f, target, threshold, {}, PL_CB1_BASE_HDR},
        {0, target, 0, {threshold, 1 + static_cast<float>(gen() % 16), static_cast<float>(gen() % 9)}, PL_CB1_BASE_HDR},
    };
    for (const auto& map : maps)
    {
      assert(pl_cb1_hdr_mapping_valid(map) && pl_cb1_hdr_mapping_active(map));
      float last = 0;
      for (int nits = 0; nits <= 10000; ++nits)
      {
        const float y = pl_cb1_hdr_mapping_sample(map, nits);
        assert(std::isfinite(y) && y >= last && y <= target);
        last = y;
      }
    }
  }
  mapping.autoPeak = true;
  assert(!ValidProfile(projector));
  mapping.autoPeak = false;
  mapping.compressor.threshold_nits = 2000;
  assert(!ValidProfile(projector));

  projector.route = Route::HdrToSdr;
  projector.targetNits = 100;
  mapping.baseCurve = BaseCurve::SdrReference;
  mapping.compressor = {};
  assert(ValidProfile(projector) && AdvancedSchema(projector) == 13);
  assert(ConversionOutputPeak(projector, 200) == 100);
  assert(detail::DecodeAdvanced(detail::EncodeAdvanced(mapping)) == projector.advanced);
  projector.targetNits = 101;
  assert(ValidProfile(projector) && ConversionOutputPeak(projector, 200) == 101);
  projector.targetNits = 501;
  assert(!ValidProfile(projector));
  projector.targetNits = 100;
  mapping.baseCurve = BaseCurve::ConversionIdentity;
  assert(ValidProfile(projector));
  assert(SourceFilterDomain(projector, projector.targetNits) == 10000);
  mapping.tonalRanges->push_back({RangeType::Offset, 0, 0, 0, RangeShape::Standard, true, {}, -100});
  assert(AdvancedTargetStatus(projector, 100, 0, 100, &q) == AdvancedResolution::Ready);
  const pl_cb1_hdr_mapping identity = {0, 100, 0, {}, PL_CB1_BASE_IDENTITY};
  assert(pl_cb1_hdr_mapping_valid(identity));
  assert(std::abs(pl_cb1_hdr_mapping_sample(identity, pl_cb1_source_tone_nits(&q, 170)) - 70) < .001f);
  assert(pl_cb1_hdr_mapping_sample(identity, 170) == 100);

  projector.route = Route::SdrToHdr10;
  projector.targetNits = 600;
  mapping.baseCurve = BaseCurve::SdrSoftExpansion;
  assert(ValidProfile(projector) && HasSdrExpansionBase(projector));
  assert(std::abs(pl_cb1_sdr_expansion_sample(100, 600, 203) - 294.78f) < .01f);
  assert(std::abs(pl_cb1_sdr_expansion_sample(100, 1000, 203) - 342.71f) < .01f);
  assert(pl_cb1_sdr_expansion_sample(PL_CB1_SDR_SUPERWHITE_NITS, 1000, 203) == 1000);

  Curve adaptive{};
  adaptive.route = Route::HdrToHdr10;
  adaptive.targetNits = 2000;
  adaptive.curveEnabled = false;
  adaptive.advanced.emplace();
  auto& dynamic = *adaptive.advanced;
  dynamic.tonalRanges.emplace();
  dynamic.conversionPreset = true;
  dynamic.baseCurve = BaseCurve::AdaptativeHdr;
  dynamic.previewDynamicSceneNits = 1000;
  dynamic.previewDynamicFallbackNits = 4000;
  dynamic.previewDynamicAverageNits = 80;
  assert(ValidProfile(adaptive) && AdvancedSchema(adaptive) == 16);
  assert(SupportsDynamicExpansion(CurveCircuit::Hdr10Native));
   assert(SupportsDynamicExpansion(CurveCircuit::DvToDvReference));
  assert(SupportsDynamicExpansion(CurveCircuit::DvToDvMaster));
  for (auto circuit : {CurveCircuit::DvToLldv, CurveCircuit::DvToHdr10Calibrated,
                       CurveCircuit::DvToHdr10, CurveCircuit::HlgNative})
    assert(SupportsDynamicExpansion(circuit));
  for (auto circuit : {CurveCircuit::Hdr10PlusNative, CurveCircuit::DvToHdr10Plus,
                       CurveCircuit::Hdr10PlusKodiDefault, CurveCircuit::DvKodiDefault})
  {
    assert(SupportsDynamicExpansion(circuit) && SupportsProfileBase(circuit, adaptive));
    assert(SupportsSt2094Base(circuit));
  }
  for (auto circuit : {CurveCircuit::HlgNative, CurveCircuit::HlgToDv,
                       CurveCircuit::Hdr10ToDv, CurveCircuit::Hdr10PlusToDv})
    assert(SupportsSt2094Base(circuit));
  assert(HdrBaseTarget(adaptive,CurveCircuit::DvToLldv,1000)==1000);
  assert(HdrBaseTarget(adaptive,CurveCircuit::DvToLldv,4000)==adaptive.targetNits);
  assert(HdrProfileOutputDomain(adaptive,CurveCircuit::DvToHdr10,4000)==4000);
  assert(HdrProfileOutputDomain(adaptive,CurveCircuit::DvToHdr10,1000)==adaptive.targetNits);
  assert(HdrProfileOutputDomain(adaptive,CurveCircuit::HlgNative,1000)==1000);
  const auto adaptiveBase = HdrBase(adaptive, 2000, 1000);
  assert(pl_cb1_hdr_mapping_valid(adaptiveBase) && pl_cb1_hdr_mapping_active(adaptiveBase));
  assert(pl_cb1_hdr_mapping_sample(adaptiveBase, 10) == 10);
  assert(pl_cb1_hdr_mapping_sample(adaptiveBase, 4000) == 4000);
  assert(pl_cb1_hdr_mapping_sample(adaptiveBase, 1000) == 2000);
  assert(pl_cb1_hdr_mapping_sample(adaptiveBase, 990) <
         pl_cb1_hdr_mapping_sample(adaptiveBase, 999));
  auto dimAdaptive = adaptiveBase;
  dimAdaptive.source_peak = 80;
  assert(pl_cb1_hdr_mapping_sample(dimAdaptive, 80) == 80);
  auto brightAdaptive = adaptiveBase;
  brightAdaptive.source_peak = 3000;
  brightAdaptive.dynamic.fallback_peak = 3000;
  assert(pl_cb1_hdr_mapping_sample(brightAdaptive, 3000) == 3000);

  dynamic.baseCurve = BaseCurve::DynamicExpansion;
  dynamic.dynamicExpansion = DynamicExpansionSettings{.05f, .5f, true};
  const auto encoded = detail::EncodeAdvanced(dynamic);
  assert(detail::DecodeAdvanced(encoded)->dynamicExpansion == dynamic.dynamicExpansion);
  auto oldExpansion = encoded;
  oldExpansion["dynamicExpansion"]["soft"] = true;
  const auto restoredExpansion = detail::DecodeAdvanced(oldExpansion);
  assert(restoredExpansion && detail::EncodeAdvanced(*restoredExpansion) == encoded);
  auto expansionBase = HdrBase(adaptive, 2000, 1000);
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 200) == 200);
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 210) > 210);
  const float firstMaster = pl_cb1_hdr_mapping_sample(expansionBase, 350);
  expansionBase.dynamic.fallback_peak = 8000;
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 350) == 350 && firstMaster > 350);
  expansionBase.dynamic.fallback_peak = 4000;
  const float before = pl_cb1_hdr_mapping_sample(expansionBase, 400);
  expansionBase.dynamic.scene_average = 300;
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 400) < before);
  expansionBase.source_peak = 80;
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 80) == 80);
  expansionBase.source_peak = 4000;
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 4000) == 2000);
  assert(pl_cb1_hdr_mapping_sample(expansionBase, 3000) <
         pl_cb1_hdr_mapping_sample(expansionBase, 3500));

  const auto initialExpansion = expansionBase;
  for (const float startRatio : {.30f, .70f})
  {
    auto progressive = initialExpansion;
    progressive.expansion_start = startRatio;
    progressive.dynamic.fallback_peak = 1000;
    progressive.dynamic.scene_average = 80;
    progressive.dynamic.strength = 1;
    const auto start = static_cast<int>(startRatio * progressive.dynamic.fallback_peak);
    float previousPeak = 0, previousHighlight = 0;
    const float probeHighlight = start + 50;
    for (int peak = start - 10; peak <= 2200; ++peak)
    {
      progressive.source_peak = static_cast<float>(peak);
      const float mappedPeak = pl_cb1_hdr_mapping_sample(progressive, progressive.source_peak);
      assert(mappedPeak + .001f >= previousPeak && mappedPeak <= 2000 + .001f);
      if (previousPeak > 0)
        assert(mappedPeak - previousPeak < 8);
      if (peak >= start && peak <= start + 10)
        assert(mappedPeak - peak < 1);
      previousPeak = mappedPeak;
      if (peak >= probeHighlight && peak <= 2000)
      {
        const float highlight = pl_cb1_hdr_mapping_sample(progressive, probeHighlight);
        assert(highlight + .001f >= previousHighlight);
        previousHighlight = highlight;
      }
    }
    progressive.source_peak = 2000;
    const float beforeLimit = pl_cb1_hdr_mapping_sample(progressive, 1400);
    progressive.source_peak = 2001;
    assert(std::abs(beforeLimit - pl_cb1_hdr_mapping_sample(progressive, 1400)) < 1);
    progressive.source_peak = 1000;
    assert(pl_cb1_hdr_mapping_sample(progressive, 1000) == 2000);
    assert(pl_cb1_hdr_mapping_sample(progressive, 950) <
           pl_cb1_hdr_mapping_sample(progressive, 990));
    progressive.dynamic.strength = .5f;
    const auto midStrength = pl_cb1_hdr_mapping_sample(progressive, 1000);
    assert(midStrength == 1500);
    progressive.dynamic.strength = 0;
    assert(pl_cb1_hdr_mapping_sample(progressive, 1000) == 1000);
  }
  auto aboveTarget = initialExpansion;
  aboveTarget.expansion_start = .7f;
  aboveTarget.dynamic.fallback_peak = 4000;
  aboveTarget.dynamic.strength = 1;
  aboveTarget.dynamic.limit_highlights = false;
  aboveTarget.source_peak = 3000;
  assert(pl_cb1_hdr_mapping_sample(aboveTarget, 1900) == 1900);
  assert(pl_cb1_hdr_mapping_sample(aboveTarget, 3000) == 3000);
  aboveTarget.dynamic.limit_highlights = true;
  assert(pl_cb1_hdr_mapping_sample(aboveTarget, 3000) == 2000);

  dynamic.dynamicExpansion->startRatio = 1.01f;
  assert(!ValidProfile(adaptive));

  // Relative-only settings do not acquire a creative peak restriction.
  profile.advanced=AdvancedSettings{};
  assert(profile.tweaks.Set(CB1::Processing::Tweak::Contrast,1.1f));
  assert(FitsProfileTarget(profile,Route::HdrToHdr10,600));
  assert(AdvancedTargetStatus(profile,600,edidBlack,203,&q)==AdvancedResolution::Ready);
  assert(q.domain_nits==0 && q.shadow_strength==0);
}
