#include "cores/VideoPlayer/CB1ToneCurveLibrary.h"
#include <cassert>
#include <fstream>
#include <limits>

using namespace CB1::ToneCurves;
using namespace CB1::Processing;

int main(int argc, char** argv)
{
  assert(argc == 2);
  const std::string path = argv[1];
  std::ofstream(path) << R"({"version":2,"curves":[{"id":7,"revision":3,"route":3,"name":"Legacy curve","targetNits":1000,"points":[[0,0],[10000,1000]]}],"assignments":{"hdr10-rendering":7},"lastId":7})";
  Library store(path);
  Snapshot state;
  assert(store.Read(state));
  assert(state.Find(7)->curveEnabled && state.Find(7)->tweaks.Neutral());
  assert(state.Assigned(CurveCircuit::Hdr10Native)->id == 7);

  Curve profile;
  profile.name = "Natural highlights";
  profile.route = Route::HdrToHdr10;
  profile.targetNits = 2000;
  profile.curveEnabled = false;
  assert(profile.tweaks.Set(Tweak::Exposure, 1.25f));
  assert(profile.tweaks.Set(Tweak::Saturation, 1.15f));
  assert(!profile.tweaks.Set(Tweak::Exposure, 99));
  assert(!profile.tweaks.Set(Tweak::Saturation, std::numeric_limits<float>::quiet_NaN()));
  assert(!profile.tweaks.Set("unknown-adjustment", 0));
  assert(store.SaveNew(profile)==Result::Ok && profile.id>7 && profile.revision==1);
  assert(store.AssignChecked(CurveCircuit::Hdr10Native, profile.id, profile.revision, 7)==Result::Ok);
  assert(store.AssignChecked(CurveCircuit::Hdr10Native, 7, 3, 7)==Result::Conflict);
  assert(store.AssignChecked(CurveCircuit::DvToHdr10Calibrated, profile.id, profile.revision, 0)==Result::Ok);
  assert(store.AssignChecked(CurveCircuit::SdrDefault, profile.id, profile.revision, 0)==Result::Invalid);
  assert(store.Read(state));
  const auto* reloaded=state.Find(profile.id);
  assert(reloaded && !reloaded->curveEnabled && reloaded->points.empty());
  assert(reloaded->tweaks.Get(Tweak::Exposure)==1.25f && reloaded->tweaks.Get(Tweak::Saturation)==1.15f);
  assert(state.Find(7)->revision==3 && state.Find(7)->curveEnabled);
  auto duplicate=*reloaded;duplicate.name=" natural HIGHLIGHTS ";
  assert(store.SaveNew(duplicate)==Result::DuplicateName);

  Curve dynamic = *reloaded;
  dynamic.advanced.emplace().tonalRanges.emplace();
  dynamic.advanced->baseCurve = BaseCurve::DynamicCompression;
  dynamic.advanced->conversionPreset = true;
  dynamic.advanced->dynamicStrength = .75f;
  dynamic.advanced->dynamicThresholdNits = 55;
  for (const auto route : {Route::HdrToHdr10, Route::HdrToSdr, Route::SdrToSdr, Route::SdrToHdr10})
  {
    dynamic.route = route;
    dynamic.targetNits = route == Route::HdrToHdr10 || route == Route::SdrToHdr10 ? 1000 : 100;
    if (route == Route::SdrToHdr10)
      assert(!ValidProfile(dynamic));
    else
    {
      assert(ValidProfile(dynamic) && AdvancedSchema(dynamic) == 14);
      const auto encoded = CB1::ToneCurves::detail::EncodeAdvanced(*dynamic.advanced);
      assert(CB1::ToneCurves::detail::DecodeAdvanced(encoded) == dynamic.advanced);

      Snapshot library;
      library.curves.push_back(dynamic);
      auto document = CB1::ToneCurves::detail::Encode(library);
      assert(!document.at("curves").at(0).contains("lookAhead"));
      assert(!document.at("curves").at(0).contains("adjustDvMetadata"));
      Snapshot defaultOn;
      assert(CB1::ToneCurves::detail::Decode(document, defaultOn));
      assert(defaultOn.curves.front().lookAhead);

      library.curves.front().lookAhead = false;
      document = CB1::ToneCurves::detail::Encode(library);
      document["curves"][0]["adjustDvMetadata"] = false;
      Snapshot explicitOff;
      assert(CB1::ToneCurves::detail::Decode(document, explicitOff));
      assert(!explicitOff.curves.front().lookAhead);
      assert(!CB1::ToneCurves::detail::Encode(explicitOff).at("curves").at(0).contains("adjustDvMetadata"));
      auto malformedDv = document;
      malformedDv["curves"][0]["adjustDvMetadata"] = 0;
      Snapshot malformedMetadata;
      assert(!CB1::ToneCurves::detail::Decode(malformedDv, malformedMetadata));
      document["curves"][0]["lookAhead"] = 0;
      Snapshot malformed;
      assert(!CB1::ToneCurves::detail::Decode(document, malformed));
    }

    auto spline = dynamic;
    spline.advanced->baseCurve = BaseCurve::LibplaceboCompression;
    spline.advanced->dynamicStrength = 0;
    spline.advanced->dynamicThresholdNits = 0;
    assert(ValidProfile(spline) == (route != Route::SdrToHdr10));
    assert(AdvancedSchema(spline) == 14);
    const auto encoded = CB1::ToneCurves::detail::EncodeAdvanced(*spline.advanced);
    assert(encoded.at("baseCurve") == "libplacebo-compression");
    assert(!encoded.contains("dynamicCompression"));
    assert(CB1::ToneCurves::detail::DecodeAdvanced(encoded) == spline.advanced);
  }

  Capabilities caps;
  auto off=ResolveProfile(state,CurveCircuit::Hdr10Native,false,caps);
  assert(off.status==ProfileStatus::Bypassed && off.rememberedId==profile.id && !off.active);
  auto denied=ResolveProfile(state,CurveCircuit::Hdr10Native,true,caps);
  assert(denied.status==ProfileStatus::Unsupported && !denied.active && denied.rememberedId==profile.id);
  caps.Allow(Tweak::Exposure);caps.Allow(Tweak::Saturation);
  auto active=ResolveProfile(state,CurveCircuit::Hdr10Native,true,caps);
  assert(active.status==ProfileStatus::Ready && active.active==reloaded);
  assert(ResolveProfile(state,CurveCircuit::SdrDefault,true,caps).status==ProfileStatus::None);
  assert(store.Delete(profile.id,profile.revision+1)==Result::Conflict);
  assert(store.Delete(profile.id,profile.revision)==Result::Ok);
  assert(store.Read(state) && !state.Assigned(CurveCircuit::Hdr10Native) && !state.Assigned(CurveCircuit::DvToHdr10Calibrated));
  assert(state.Find(7) && state.Find(7)->revision==3);
}
