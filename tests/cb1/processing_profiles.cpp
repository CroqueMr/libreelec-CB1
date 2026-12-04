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
